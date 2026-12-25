import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('agy_usage', Path(__file__).with_name('agy_usage.py'))
a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)


def bucket(id_, window, fraction):
    return {'id': id_, 'window': window, 'remaining_fraction': fraction, 'reset_time': '2026-11-02T00:00:00Z'}


SAMPLE = {'command': {'data': {'groups': [
    {'name': 'Gemini Models', 'buckets': [bucket('gemini-weekly', 'weekly', 0.9), bucket('gemini-5h', '5h', 1)]},
    {'name': 'Claude and GPT models', 'buckets': [bucket('3p-5h', '5h', 0.5)]},
    {'name': 'Gemini 4 Argon', 'buckets': [bucket('argon-weekly', 'weekly', 0.4)]},
]}}}


class AgyUsageTests(unittest.TestCase):
    def test_maps_5h_week_and_argon_in_order(self):
        out = a.parse(SAMPLE)
        self.assertEqual([w['label'] for w in out['windows']], ['Current session', 'Current week', 'Argon week'])
        self.assertEqual([w['used_percent'] for w in out['windows']], [0, 10, 60])

    def test_unreadable_quota_is_omitted_not_free(self):
        out = a.parse({'command': {'data': {'groups': [
            {'name': 'Gemini Models', 'buckets': [bucket('gemini-5h', '5h', None), bucket('gemini-weekly', 'weekly', 7)]}]}}})
        self.assertEqual(out['windows'], [])
        self.assertTrue(out['unavailable_reason'])


if __name__ == '__main__':
    unittest.main()
