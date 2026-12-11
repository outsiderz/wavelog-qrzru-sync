import unittest
from bridge import records, batches

QSO = "<CALL:5>R6LMP<QSO_DATE:8>20261209<TIME_ON:6>152500<BAND:2>2m<MODE:2>FM<EOR>"

class TestBridge(unittest.TestCase):
    def test_roundtrip(self):
        items = records("<ADIF_VER:5>3.1.4<EOH>" + QSO)
        self.assertEqual(records(next(batches(items))), items)
    def test_batch_limit(self):
        result = list(batches(records(QSO * 101)))
        self.assertEqual([len(records(x)) for x in result], [100, 1])
    def test_truncated(self):
        with self.assertRaises(ValueError):
            records("<CALL:999>R6LMP")
    def test_private_note(self):
        item = records(QSO.replace("<EOR>", "<COMMENT:6>secret<EOR>"))
        self.assertNotIn("secret", next(batches(item)))
if __name__ == "__main__":
    unittest.main()
