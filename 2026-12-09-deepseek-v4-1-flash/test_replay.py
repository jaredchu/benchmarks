import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from replay import DATA, compute, load


class ArticleTest(unittest.TestCase):
    @patch('socket.getaddrinfo', side_effect=AssertionError('DNS not allowed'))
    @patch('socket.socket', side_effect=AssertionError('Network not allowed'))
    def test_published_numbers(self, *_):
        table, wins, costs = compute(load(DATA))
        self.assertEqual(table, {
            ('vn-fpt', 'deepseek'): (628, 974, 773, 1128),
            ('vn-fpt', 'fpt'): (498, 967, 598, 1472),
            ('sg-vpn', 'deepseek'): (638, 951, 786, 1112),
            ('sg-vpn', 'fpt'): (478, 1012, 569, 1551),
            ('sin-worker', 'deepseek'): (303, 598, 390, 819),
            ('sin-worker', 'fpt'): (155, 340, 251, 801),
        })
        self.assertEqual(wins, {'vn-fpt': (47, 47), 'sg-vpn': (51, 46), 'sin-worker': (55, 54)})
        self.assertEqual(costs['deepseek'], Decimal('0.0051243'))
        self.assertEqual(costs['fpt'], Decimal('0.0050562'))

    def test_corrupt_input(self):
        lines = DATA.read_text().splitlines()
        broken = lines[1].split(',')
        broken[5] = '0'
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'bad.csv'
            for bad in [lines[:-1], lines + [lines[1]], [lines[0], ','.join(broken), *lines[2:]]]:
                path.write_text('\n'.join(bad))
                with self.assertRaises(ValueError):
                    load(path)
