import unittest
import sqlite3
import json
from datetime import datetime, timezone
from unittest.mock import Mock
from confirmations import pull, normalize_item

def item(logid, status):
    return {"APP_QRZRU_LOGID": str(logid), "APP_QRZRU_STATUS": status,
            "CALL": "EXAMPLE", "BAND": "2M", "MODE": "FM"}

class ConfirmationTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.api = Mock()
        self.clock = lambda: datetime(2026,12,12,8,0,tzinfo=timezone.utc)
    def tearDown(self):
        self.db.close()
    def test_pagination_and_revocation(self):
        self.api.call.side_effect = [
            {"count":500,"items":[item(i,"C") for i in range(1,501)]},
            {"count":1,"items":[item(501,"N")]},
            {"count":1,"items":[item(1,"N")]}]
        self.assertEqual(pull(self.api,self.db,"a",self.clock),501)
        self.assertEqual(self.api.call.call_args.args[1]["after_logid"],500)
        self.assertEqual(pull(self.api,self.db,"a",self.clock),1)
        self.assertEqual(self.api.call.call_args.args[1]["modsince"],"2026-12-12 07:55:00")
        self.assertEqual(json.loads(self.db.execute("SELECT data FROM qrzru_cache WHERE logid=1").fetchone()[0])["status"],"N")
    def test_invalid_page_no_cursor(self):
        self.api.call.return_value = {"count":1,"items":[item(1,"unknown")]}
        with self.assertRaises(RuntimeError):
            pull(self.api,self.db,"a",self.clock)
        self.assertIsNone(self.db.execute("SELECT since FROM qrzru_cursor").fetchone())

    def test_real_json_shape_preserved_in_cache(self):
        record = {**item(42, "N"), "APP_QRZRU_LASTMOD": "2026-12-12 06:00:00",
                  "APP_QRZRU_MATCH": "0", "APP_QRZRU_CLIENTID": "test-client-id"}
        self.api.call.return_value = {"result": "ok", "count": 1, "items": [record]}
        self.assertEqual(pull(self.api, self.db, "a", self.clock), 1)
        logid, raw = self.db.execute("SELECT logid, data FROM qrzru_cache").fetchone()
        self.assertEqual(logid, 42)
        self.assertEqual(json.loads(raw), {**record, "logid": 42, "status": "N"})

    def test_invalid_metadata_keeps_existing_cursor_and_cache(self):
        self.api.call.return_value = {"count": 1, "items": [item(1, "C")]}
        pull(self.api, self.db, "a", self.clock)
        cursor = self.db.execute("SELECT since FROM qrzru_cursor").fetchone()
        invalid = [None, [], {}, {"logid": 2, "status": "N"}]
        invalid += [{**item(2, "N"), "APP_QRZRU_LOGID": value}
                    for value in ("0", "-1", "1.5", "bad", True, 2.5, None, str(2**63))]
        invalid += [item(2, "unknown"), item(2, None)]
        for record in invalid:
            with self.subTest(record=record):
                self.api.call.return_value = {"count": 2, "items": [item(1, "N"), record]}
                with self.assertRaises(RuntimeError):
                    pull(self.api, self.db, "a", self.clock)
                self.assertEqual(self.db.execute("SELECT since FROM qrzru_cursor").fetchone(), cursor)
                raw = self.db.execute("SELECT data FROM qrzru_cache WHERE logid=1").fetchone()[0]
                self.assertEqual(json.loads(raw)["status"], "C")

    def test_unordered_or_repeated_ids_rejected(self):
        for ids in ((2, 1), (1, 1)):
            with self.subTest(ids=ids):
                self.api.call.return_value = {"count": 2, "items": [item(i, "N") for i in ids]}
                with self.assertRaises(RuntimeError):
                    pull(self.api, self.db, "a", self.clock)
                self.assertIsNone(self.db.execute("SELECT since FROM qrzru_cursor").fetchone())

    def test_numeric_id_is_also_supported(self):
        self.assertEqual(normalize_item({"APP_QRZRU_LOGID": 42, "APP_QRZRU_STATUS": "C"})["logid"], 42)
