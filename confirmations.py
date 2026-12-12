"""QRZ.RU confirmation cache; never modifies Wavelog QSL flags."""
import json
from datetime import datetime, timedelta, timezone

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
        previous = after
        for item in items:
            if not isinstance(item,dict) or type(item.get("logid")) is not int or item["logid"]<=previous or item.get("status") not in ("N","C"):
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
