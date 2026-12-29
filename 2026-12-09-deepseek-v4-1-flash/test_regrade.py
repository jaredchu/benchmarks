import json
import unittest
from unittest.mock import Mock

from regrade import DATA, RESPONSES, load, regrade, verify


class TestAnswers(unittest.TestCase):
    def setUp(self):
        self.rows = list(map(json.loads, RESPONSES.read_bytes().splitlines()))
        self.measurements = load(DATA)

    def test_snapshot(self):
        expected = {'deepseek': (180, 180), 'fpt': (180, 180)}
        self.assertEqual(verify(), expected)
        self.assertEqual(regrade(reversed(self.rows), self.measurements), expected)
        changed = Mock()
        changed.read_bytes.return_value = RESPONSES.read_bytes() + b'\n'
        with self.assertRaisesRegex(ValueError, 'snapshot'):
            verify(changed)

    def test_uses_answers_and_finish(self):
        by_api = {k: [r for r in self.rows if r['provider'] == k] for k in ('deepseek', 'fpt')}
        by_api['deepseek'][0]['answer'] = ''
        by_api['fpt'][0]['finish'] = 'length'
        by_api['fpt'][1]['answer'] = ''
        self.assertEqual(regrade(self.rows, self.measurements),
                         {'deepseek': (179, 180), 'fpt': (178, 180)})

    def test_cannot_drop_or_duplicate_one_side(self):
        for api in ('deepseek', 'fpt'):
            half = [r for r in self.rows if r['provider'] == api]
            for rows in (half, half + half):
                with self.assertRaises(ValueError):
                    regrade(rows, self.measurements)

    def test_exact_coverage(self):
        first, *rest = self.rows
        for rows in (rest, self.rows + [first], [dict(first, provider='other')] + rest,
                     [dict(first, extra='unexpected')] + rest, [dict(first, round=True)] + rest):
            with self.assertRaises(ValueError):
                regrade(rows, self.measurements)
