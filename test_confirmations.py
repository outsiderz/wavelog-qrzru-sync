import unittest
import sqlite3
import json
from datetime import datetime, timezone
from unittest.mock import Mock
from confirmations import pull

class ConfirmationTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.api = Mock()
        self.clock = lambda: datetime(2026,12,12,8,0,tzinfo=timezone.utc)
    def tearDown(self):
        self.db.close()
    def test_pagination_and_revocation(self):
        self.api.call.side_effect = [
            {"count":500,"items":[{"logid":i,"status":"C"} for i in range(1,501)]},
            {"count":1,"items":[{"logid":501,"status":"N"}]},
            {"count":1,"items":[{"logid":1,"status":"N"}]}]
        self.assertEqual(pull(self.api,self.db,"a",self.clock),501)
        self.assertEqual(self.api.call.call_args.args[1]["after_logid"],500)
        self.assertEqual(pull(self.api,self.db,"a",self.clock),1)
        self.assertEqual(self.api.call.call_args.args[1]["modsince"],"2026-12-12 07:55:00")
        self.assertEqual(json.loads(self.db.execute("SELECT data FROM qrzru_cache WHERE logid=1").fetchone()[0])["status"],"N")
    def test_invalid_page_no_cursor(self):
        self.api.call.return_value = {"count":1,"items":[{"logid":1,"status":"unknown"}]}
        with self.assertRaises(RuntimeError):
            pull(self.api,self.db,"a",self.clock)
        self.assertIsNone(self.db.execute("SELECT since FROM qrzru_cursor").fetchone())
