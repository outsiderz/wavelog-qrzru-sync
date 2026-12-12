import unittest
from unittest.mock import Mock, MagicMock
from urllib.parse import parse_qs
from urllib.error import HTTPError
from email.message import Message
from qrzru import Transport, with_client_id, RateLimited, retry_delay

class ProtocolTests(unittest.TestCase):
    def test_stable_uuid(self):
        q = {"CALL":"R6LMP","STATION_CALLSIGN":"R6LRO","TIME_ON":"152500"}
        a = with_client_id(1,q)["APP_QRZRU_CLIENTID"]
        self.assertEqual(a, with_client_id(1,dict(q,COMMENT="changed"))["APP_QRZRU_CLIENTID"])
        self.assertNotEqual(a, with_client_id(2,q)["APP_QRZRU_CLIENTID"])
        self.assertNotIn("APP_QRZRU_CLIENTID",q)
    def test_callsign_required(self):
        with self.assertRaises(ValueError):
            with_client_id(1,{"CALL":"R6LMP"})
    def test_transport(self):
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value.read.return_value = b"example"
        sleep = Mock()
        api = Transport("qlb_test", opener=opener, clock=lambda: 10, sleep=sleep)
        self.assertEqual(api.request("fetch",{"modsince":"123"}),b"example")
        req = opener.open.call_args.args[0]
        self.assertEqual(req.full_url,"https://api.qrz.ru/logbook/fetch")
        self.assertEqual(req.get_method(),"POST")
        self.assertEqual(parse_qs(req.data.decode())["apikey"],["qlb_test"])
        api.request("status")
        sleep.assert_called_once_with(2.0)
        with self.assertRaises(ValueError):
            api.request("insert")
        with self.assertRaises(ValueError):
            api.request("fetch",{"apikey":"override"})
    def test_429(self):
        opener = MagicMock()
        headers = Message()
        headers["Retry-After"] = "15"
        opener.open.side_effect = HTTPError("https://api.qrz.ru/logbook/fetch",429,"limit",headers,None)
        sleep = Mock()
        api = Transport("qlb_test",opener=opener,clock=lambda:10,sleep=sleep)
        with self.assertRaises(RateLimited) as ctx:
            api.request("fetch")
        self.assertEqual(ctx.exception.delay,15)
        with self.assertRaises(RateLimited):
            api.request("fetch")
        sleep.assert_called_once_with(15.0)
        self.assertEqual(retry_delay("invalid"),2)
