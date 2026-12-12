"""Read-only Wavelog ADIF staging. No QRZ.RU network writes."""
import os
import re
import json
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

TAG = re.compile(r"<([A-Za-z0-9_]+)(?::(\d+)(?::[A-Za-z])?)?>")

def records(adif):
    pos = 0
    fields = {}
    output = []
    while (m := TAG.search(adif, pos)):
        name, length = m.group(1).upper(), m.group(2)
        pos = m.end()
        if length is not None:
            end = pos + int(length)
            if end > len(adif):
                raise ValueError("Truncated ADIF field")
            fields[name] = adif[pos:end]
            pos = end
        elif name == "EOH":
            fields = {}
        elif name == "EOR":
            if not all(fields.get(k) for k in ("CALL", "QSO_DATE", "TIME_ON", "BAND", "MODE")):
                raise ValueError("Missing required QSO field")
            output.append(fields)
            fields = {}
        else:
            raise ValueError("Unexpected ADIF tag")
    if fields:
        raise ValueError("Missing EOR")
    return output

# Explicit allowlist avoids exporting private notes or unrelated QSL flags.
FIELDS = ("CALL", "QSO_DATE", "TIME_ON", "TIME_OFF", "QSO_DATE_OFF",
          "BAND", "MODE", "SUBMODE", "FREQ", "RST_SENT", "RST_RCVD",
          "STATION_CALLSIGN", "MY_GRIDSQUARE", "MY_STATE", "MY_CNTY",
          "MY_CQ_ZONE", "MY_ITU_ZONE", "PROP_MODE", "SAT_NAME", "SAT_MODE",
          "BAND_RX", "FREQ_RX", "APP_QRZRU_CLIENTID")

def batches(items):
    header = "<ADIF_VER:5>3.1.4<EOH>\n"
    buf = []
    size = len(header)
    for item in items:
        line = "".join(f"<{k}:{len(item[k])}>{item[k]}" for k in FIELDS if item.get(k)) + "<EOR>\n"
        n = len(line.encode("utf-8"))
        if n + len(header) > 4_000_000:
            raise ValueError("Oversized QSO")
        if buf and (len(buf) == 100 or size + n > 4_000_000):
            yield header + "".join(buf)
            buf, size = [], len(header)
        buf.append(line)
        size += n
    if buf:
        yield header + "".join(buf)

def fetch():
    base = os.environ["WAVELOG_URL"].rstrip("/")
    parsed = urlsplit(base)
    if parsed.scheme != "https" and not (parsed.scheme == "http" and os.getenv("ALLOW_HTTP") == "1"):
        raise ValueError("HTTPS required unless ALLOW_HTTP=1 for trusted LAN")
    payload = json.dumps({"key": os.environ["WAVELOG_API_KEY"],
                          "station_id": int(os.environ["WAVELOG_STATION_ID"]),
                          "fetchfromid": 0}).encode()
    req = urllib.request.Request(base + "/index.php/api/get_contacts_adif",
                                 data=payload, headers={"Content-Type": "application/json"})
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=30) as resp:
        data = json.load(resp)
    if data.get("message") != "Export successful":
        raise RuntimeError("Wavelog export not successful")
    items = records(data["adif"])
    if len(items) != int(data["exported_qsos"]):
        raise ValueError("QSO count mismatch")
    return items

def main():
    items = fetch()
    target = Path(os.getenv("OUTPUT_DIR", "out"))
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    import tempfile
    with tempfile.TemporaryDirectory(prefix="stage-", dir=target) as tmp:
        for i, batch in enumerate(batches(items), 1):
            Path(tmp, f"batch-{i:04}.adi").write_text(batch, encoding="utf-8")
        # A separate snapshot prevents stale batches from previous runs.
        import uuid
        dest = target / ("snapshot-" + uuid.uuid4().hex)
        Path(tmp).rename(dest)
    print(f"Prepared {len(items)} QSOs in {dest}; no remote upload performed.")

if __name__ == "__main__":
    main()
