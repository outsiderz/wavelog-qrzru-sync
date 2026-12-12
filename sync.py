"""Explicit opt-in upload; Wavelog is read-only. No remote deletion or replacement."""
import os
import time
import sys
from confirmations import pull
import hashlib
from pathlib import Path
from bridge import fetch, batches
from qrzru import Transport, with_client_id, RateLimited
from state import DeliveryState, fingerprint

def upload(items, station_id, destination, state, api):
    pending = {}
    for qso in items:
        item = with_client_id(station_id, qso)
        key = fingerprint(station_id, item)
        state.register(destination, key)
        if state.status(destination, key) != "sent":
            pending[key] = item
    totals = {"sent": 0, "rejected": 0}
    keys = list(pending)
    # Small chunks keep encoded request bodies well below the server limit.
    for offset in range(0, len(keys), 100):
        group = keys[offset:offset+100]
        prepared = list(batches(pending[k] for k in group))
        if len(prepared) != 1:
            raise ValueError("Unexpected oversized batch; no upload performed for this batch")
        for key in group:
            if state.status(destination, key) == "pending":
                state.begin(destination, key)
        # Replaying uncertain records uses the identical client UUID.
        # API section 5.3 guarantees duplicate detection for the same key.
        results = api.insert(prepared[0], len(group))
        for key, result in zip(group, results):
            if result["status"] in ("inserted", "duplicate"):
                state.confirm(destination, key, str(result["logid"]))
                totals["sent"] += 1
            else:
                totals["rejected"] += 1
                # A rejected record is not sent. Retry on a subsequent explicit run.
                state.retry_after_verified_absence(destination, key)
    return totals

def main():
    if os.getenv("QRZRU_UPLOAD") != "1":
        raise SystemExit("Set QRZRU_UPLOAD=1 to explicitly enable remote upload")
    station = int(os.environ["WAVELOG_STATION_ID"])
    key = os.environ["QRZRU_API_KEY"]
    # Separate local delivery tracking for each source and credential.
    destination = hashlib.sha256((os.environ["WAVELOG_URL"].rstrip("/") + "\n" + key).encode()).hexdigest()
    api = Transport(key)
    state = DeliveryState(Path(os.getenv("OUTPUT_DIR", "out")) / "delivery.sqlite3")
    try:
        loop = "--loop" in sys.argv
        interval = int(os.getenv("SYNC_INTERVAL", "900"))
        if interval < 60:
            raise ValueError("SYNC_INTERVAL must be at least 60")
        while True:
            delay = interval
            try:
                result = upload(fetch(), station, destination, state, api)
                print(f"Accepted or duplicate: {result['sent']}; rejected: {result['rejected']}", flush=True)
                count = pull(api, state.db, destination)
                print(f"QRZ.RU cache refreshed: {count} records", flush=True)
                if result["rejected"] and not loop:
                    raise SystemExit(2)
            except RateLimited as exc:
                if not loop:
                    raise
                delay = max(interval, exc.delay)
                print("QRZ.RU temporarily unavailable; retry scheduled", flush=True)
            except Exception:
                if not loop:
                    raise
                print("Sync cycle failed; retry scheduled; no secrets logged", flush=True)
            if not loop:
                break
            time.sleep(delay)
    finally:
        state.close()

if __name__ == "__main__":
    try:
        main()
    except RateLimited as exc:
        raise SystemExit(f"Retry after {exc.delay:.0f} seconds") from None
    except Exception:
        raise SystemExit("Sync failed; check configuration and API status. No secrets logged.") from None
