"""QRZ.RU confirmation cache; never modifies Wavelog QSL flags."""
import json
from datetime import datetime, timedelta, timezone

def normalize_item(item):
    """QRZ.RU JSON fetch returns ADIF fields, including string metadata."""
    if not isinstance(item, dict):
        raise RuntimeError("Unexpected fetch item; cursor unchanged")
    raw_id = item.get("APP_QRZRU_LOGID")
    if isinstance(raw_id, str) and raw_id.isascii() and raw_id.isdecimal():
        logid = int(raw_id)
    elif type(raw_id) is int:
        logid = raw_id
    else:
        raise RuntimeError("Invalid fetch logid; cursor unchanged")
    status = item.get("APP_QRZRU_STATUS")
    if not 0 < logid <= 2**63 - 1 or status not in ("N", "C"):
        raise RuntimeError("Invalid fetch metadata; cursor unchanged")
    # Keep every original ADIF field and stable normalized keys in the cache.
    return {**item, "logid": logid, "status": status}

def pull(api, db, destination, clock=lambda: datetime.now(timezone.utc)):
    db.execute("CREATE TABLE IF NOT EXISTS qrzru_cache (destination TEXT, logid INTEGER, data TEXT NOT NULL, PRIMARY KEY(destination,logid))")
    db.execute("CREATE TABLE IF NOT EXISTS qrzru_cursor (destination TEXT PRIMARY KEY, since TEXT NOT NULL)")
    db.commit()
    row = db.execute("SELECT since FROM qrzru_cursor WHERE destination=?", (destination,)).fetchone()
    # Overlap covers second-resolution timestamps and concurrent modifications.
    start = clock() - timedelta(minutes=5)
    params = {"format":"json","limit":500,"status":"all"}
    if row:
        params["modsince"] = row[0]
    after = 0
    count = 0
    while True:
        response = api.call("fetch", {**params,"after_logid":after})
        items = response.get("items")
        if not isinstance(items,list) or response.get("count") != len(items) or len(items)>500:
            raise RuntimeError("Unexpected fetch response; cursor unchanged")
        items = [normalize_item(item) for item in items]
        previous = after
        for item in items:
            if item["logid"]<=previous:
                raise RuntimeError("Unexpected fetch item; cursor unchanged")
            previous = item["logid"]
        with db:
            for item in items:
                db.execute("INSERT INTO qrzru_cache VALUES (?,?,?) ON CONFLICT(destination,logid) DO UPDATE SET data=excluded.data",
                    (destination,item["logid"],json.dumps(item,ensure_ascii=False)))
        count += len(items)
        if len(items)<500:
            break
        after = previous
    # Reconcile remote deletions with a separate full scan in a later milestone.
    # No include_deleted until the tombstone response schema has been verified.
    with db:
        db.execute("INSERT INTO qrzru_cursor VALUES (?,?) ON CONFLICT(destination) DO UPDATE SET since=excluded.since",
            (destination,start.strftime("%Y-%m-%d %H:%M:%S")))
    return count
