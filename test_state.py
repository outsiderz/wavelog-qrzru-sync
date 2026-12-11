import unittest
import tempfile
from pathlib import Path
from state import DeliveryState, fingerprint

class StateTests(unittest.TestCase):
    def test_persistence_and_duplicate_protection(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.db"
            state = DeliveryState(path)
            state.register("qrzru", "key")
            self.assertTrue(state.begin("qrzru", "key"))
            state.close()
            state = DeliveryState(path)
            self.assertEqual(state.status("qrzru", "key"), "uncertain")
            self.assertFalse(state.begin("qrzru", "key"))
            state.confirm("qrzru", "key", "remote-id")
            state.register("qrzru", "key")
            self.assertEqual(state.status("qrzru", "key"), "sent")
            self.assertFalse(state.begin("qrzru", "key"))
            state.close()

    def test_verified_retry(self):
        state = DeliveryState(":memory:")
        state.register("qrzru", "key")
        state.begin("qrzru", "key")
        state.retry_after_verified_absence("qrzru", "key")
        self.assertTrue(state.begin("qrzru", "key"))
        state.close()

    def test_destination_isolation(self):
        state = DeliveryState(":memory:")
        state.register("account-a", "key")
        state.register("account-b", "key")
        state.begin("account-a", "key")
        self.assertEqual(state.status("account-b", "key"), "pending")
        state.close()

    def test_fingerprint(self):
        qso = {"CALL":"r6lmp","TIME_ON":"1525","MODE":"FM"}
        same = dict(qso, CALL="R6LMP", TIME_ON="152500", COMMENT="ignored")
        self.assertEqual(fingerprint(1,qso), fingerprint(1,same))
        self.assertNotEqual(fingerprint(1,qso), fingerprint(2,qso))
        self.assertNotEqual(fingerprint(1,qso), fingerprint(1,dict(qso, MODE="SSB")))
