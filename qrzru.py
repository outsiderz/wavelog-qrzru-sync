"""QRZ.RU Logbook API transport, specification 2026-12-11."""
import time
import json
import uuid
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from state import fingerprint

BASE = "https://api.qrz.ru/logbook/"
AGENT = "Wavelog-QRZRU-Sync/0.1"
MAX_BODY = 4_000_000

def with_client_id(station_id, qso):
    item = dict(qso)
    if not item.get("STATION_CALLSIGN", "").strip():
        raise ValueError("STATION_CALLSIGN required")
    item["APP_QRZRU_CLIENTID"] = str(uuid.uuid5(uuid.NAMESPACE_URL,
        "https://github.com/outsiderz/wavelog-qrzru-sync/qso/" + fingerprint(station_id, item)))
    return item

def retry_delay(value, now=None):
    if not value:
        return 2.0
    try:
        return max(2.0, float(int(value)))
    except ValueError:
        try:
            date = parsedate_to_datetime(value)
            if date.tzinfo is None:
                date = date.replace(tzinfo=timezone.utc)
            return max(2.0, (date - (now or datetime.now(timezone.utc))).total_seconds())
        except (ValueError, TypeError, OverflowError):
            return 2.0

class RateLimited(RuntimeError):
    def __init__(self, delay):
        super().__init__("QRZ.RU rate limit reached")
        self.delay = delay

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

class Transport:
    """Serial HTTPS form transport; no redirects."""
    def __init__(self, key, *, opener=None, clock=time.monotonic, sleep=time.sleep):
        if not key.startswith("qlb_") or len(key) <= 4 or any(c.isspace() for c in key):
            raise ValueError("Invalid Logbook key")
        self._key = key
        self._opener = opener or build_opener(NoRedirect())
        self._clock, self._sleep = clock, sleep
        self._next = 0.0

    def request(self, action, params=None):
        if action not in ("status", "fetch", "insert"):
            raise ValueError("Unsupported action")
        params = dict(params or {})
        if {"apikey", "agent"} & params.keys():
            raise ValueError("Reserved parameter")
        body = urlencode({**params, "apikey": self._key, "agent": AGENT}).encode("ascii")
        if len(body) > MAX_BODY:
            raise ValueError("Encoded request exceeds 4 MB")
        delay = self._next - self._clock()
        if delay > 0:
            self._sleep(delay)
        self._next = self._clock() + 2.0
        request = Request(BASE + action, data=body,
                          headers={"Content-Type": "application/x-www-form-urlencoded"},
                          method="POST")
        try:
            with self._opener.open(request, timeout=30) as response:
                raw = response.read(32_000_001)
                if len(raw) > 32_000_000:
                    raise RuntimeError("Oversized API response")
                return raw
        except HTTPError as exc:
            if exc.code in (429, 503):
                delay = retry_delay(exc.headers.get("Retry-After"))
                self._next = max(self._next, self._clock() + delay)
                raise RateLimited(delay) from None
            raise RuntimeError(f"QRZ.RU HTTP {exc.code}") from None
        except (URLError, TimeoutError, OSError):
            raise RuntimeError("QRZ.RU connection failed") from None

    def call(self, action, params=None):
        try:
            result = json.loads(self.request(action, params))
        except (ValueError, UnicodeError):
            raise RuntimeError("Invalid QRZ.RU JSON response") from None
        if not isinstance(result, dict) or result.get("result") != "ok" or "reason" in result:
            raise RuntimeError("QRZ.RU rejected request; inspect account and API permissions")
        return result

    def insert(self, adif, count):
        if not 1 <= count <= 100:
            raise ValueError("Invalid insert record count")
        response = self.call("insert", {"adif": adif})
        items = response.get("items")
        if not isinstance(items, list) or response.get("count") != count or len(items) != count:
            raise RuntimeError("Incomplete insert response")
        for i, item in enumerate(items):
            if not isinstance(item, dict) or item.get("index") != i:
                raise RuntimeError("Invalid insert index")
            if item.get("status") in ("inserted", "duplicate"):
                if type(item.get("logid")) is not int or item["logid"] <= 0:
                    raise RuntimeError("Missing remote ID")
            elif item.get("status") != "rejected" or not isinstance(item.get("error"), str):
                raise RuntimeError("Unknown insert result")
        return items
