"""Offline regression fixtures only; no real API calls or QSO submissions."""
import unittest
from integration_one_qso import compare_fields


class ComparisonTests(unittest.TestCase):
    def test_server_normalization_is_not_a_data_change(self):
        source = {"BAND": "2m", "BAND_RX": "2m", "FREQ": "145.5", "TIME_ON": "1234"}
        remote = {"BAND": "2M", "BAND_RX": "2M", "FREQ": "145.500000", "TIME_ON": "123400"}
        result = compare_fields(source, remote)
        self.assertEqual(result['mismatched_fields'], [])
        self.assertEqual(result['missing_fields'], [])
        self.assertEqual(len(result['matched_fields']), 4)

    def test_actual_changes_are_reported(self):
        source = {"BAND": "2m", "FREQ": "145.5", "APP_QRZRU_CLIENTID": "original"}
        remote = {"BAND": "20M", "FREQ": "14.5", "APP_QRZRU_CLIENTID": "different"}
        self.assertEqual(set(compare_fields(source, remote)['mismatched_fields']), set(source))

    def test_omitted_fields_are_not_claimed_to_match(self):
        result = compare_fields({"TIME_OFF": "123500", "QSO_DATE_OFF": "20261201"}, {})
        self.assertEqual(result['matched_fields'], [])
        self.assertEqual(result['missing_fields'], ["TIME_OFF", "QSO_DATE_OFF"])
