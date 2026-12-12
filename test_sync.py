import unittest
from unittest.mock import Mock, MagicMock
from state import DeliveryState
from sync import upload
from qrzru import Transport

Q = {"CALL":"R6LMP","STATION_CALLSIGN":"R6LRO","QSO_DATE":"20261209","TIME_ON":"152500","BAND":"2m","MODE":"FM"}

class SyncTests(unittest.TestCase):
    def setUp(self):
        self.state = DeliveryState(":memory:")
        self.api = Mock()
    def tearDown(self):
        self.state.close()
    def test_partial(self):
        other = dict(Q, CALL="R6ABC")
        self.api.insert.return_value = [{"status":"inserted","logid":1},{"status":"rejected","error":"retry"}]
        self.assertEqual(upload([Q,other],1,"a",self.state,self.api),{"sent":1,"rejected":1})
        self.api.insert.return_value = [{"status":"duplicate","logid":2}]
        self.assertEqual(upload([Q,other],1,"a",self.state,self.api)["sent"],1)
        self.assertEqual(self.api.insert.call_args.args[1],1)
    def test_replay(self):
        self.api.insert.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            upload([Q],1,"a",self.state,self.api)
        original = self.api.insert.call_args.args
        self.api.insert.side_effect = None
        self.api.insert.return_value = [{"status":"duplicate","logid":1}]
        upload([Q],1,"a",self.state,self.api)
        self.assertEqual(original,self.api.insert.call_args.args)
        self.assertIn("APP_QRZRU_CLIENTID",original[0])
        self.assertEqual(upload([Q],1,"a",self.state,self.api)["sent"],0)
    def test_response_validation(self):
        api = Transport("qlb_test")
        api.call = Mock(return_value={"result":"ok","count":1,"items":[{"index":0,"status":"duplicate","logid":123}]})
        self.assertEqual(api.insert("adif",1)[0]["logid"],123)
        api.call.return_value["items"][0]["index"] = 1
        with self.assertRaises(RuntimeError):
            api.insert("adif",1)
