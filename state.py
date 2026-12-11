"""Persistent delivery state. Uncertain deliveries require reconciliation."""
import hashlib
import json
import sqlite3

def fingerprint(station_id, qso):
    fields = ("STATION_CALLSIGN", "CALL", "QSO_DATE", "TIME_ON", "BAND", "MODE", "SUBMODE", "PROP_MODE", "SAT_NAME")
    values = [str(station_id)]
    for key in fields:
        value = qso.get(key, "").strip().upper()
        if key == "TIME_ON" and len(value) == 4:
            value += "00"
        values.append(value)
    return hashlib.sha256(json.dumps(values, separators=(",", ":")).encode()).hexdigest()

class DeliveryState:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("""CREATE TABLE IF NOT EXISTS deliveries (
            destination TEXT NOT NULL, fingerprint TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('pending','uncertain','sent')),
            remote_id TEXT, updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(destination, fingerprint))""")
        self.db.commit()

    def close(self):
        self.db.close()

    def register(self, destination, key):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO deliveries(destination,fingerprint,status) VALUES (?,?,'pending')", (destination,key))

    def status(self, destination, key):
        row = self.db.execute("SELECT status FROM deliveries WHERE destination=? AND fingerprint=?", (destination,key)).fetchone()
        return row[0] if row else None

    def begin(self, destination, key):
        # Persist uncertain state BEFORE network I/O; no blind retry after crash.
        with self.db:
            cur = self.db.execute("UPDATE deliveries SET status='uncertain',updated_at=CURRENT_TIMESTAMP WHERE destination=? AND fingerprint=? AND status='pending'", (destination,key))
        return cur.rowcount == 1

    def confirm(self, destination, key, remote_id=None):
        with self.db:
            cur = self.db.execute("UPDATE deliveries SET status='sent',remote_id=?,updated_at=CURRENT_TIMESTAMP WHERE destination=? AND fingerprint=? AND status='uncertain'", (remote_id,destination,key))
            if cur.rowcount != 1:
                raise ValueError("No outstanding delivery")

    def retry_after_verified_absence(self, destination, key):
        # Caller MUST establish that remote record is absent.
        with self.db:
            cur = self.db.execute("UPDATE deliveries SET status='pending',updated_at=CURRENT_TIMESTAMP WHERE destination=? AND fingerprint=? AND status='uncertain'", (destination,key))
            if cur.rowcount != 1:
                raise ValueError("No uncertain delivery")
