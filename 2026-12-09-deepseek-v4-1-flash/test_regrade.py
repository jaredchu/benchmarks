import json
import unittest
from unittest.mock import Mock

from regrade import DATA, RESPONSES, load, regrade, verify


class TestAnswers(unittest.TestCase):
    def setUp(self):
        self.rows = list(map(json.loads, RESPONSES.read_bytes().splitlines()))
        self.measurements = load(DATA)

    def test_snapshot(self):
        self.assertEqual(verify(), (180, 180))
        self.assertEqual(regrade(reversed(self.rows), self.measurements), (180, 180))
        changed = Mock()
        changed.read_bytes.return_value = RESPONSES.read_bytes() + b'\n'
        with self.assertRaisesRegex(ValueError, 'snapshot'):
            verify(changed)

    def test_uses_answers_and_finish(self):
        self.rows[0]['answer'] = ''
        self.rows[1]['finish'] = 'length'
        self.assertEqual(regrade(self.rows, self.measurements), (178, 180))

    def test_exact_coverage(self):
        first, *rest = self.rows
        for rows in (rest, self.rows + [first], [dict(first, provider='fpt')] + rest,
                     [dict(first, extra='unexpected')] + rest, [dict(first, round=True)] + rest):
            with self.assertRaises(ValueError):
                regrade(rows, self.measurements)
