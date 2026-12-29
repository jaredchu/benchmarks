import hashlib
import json
import unittest
from collections import Counter
from unittest.mock import patch

import replay
from suite import cases, client, exam
from suite.scoring import grade


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = replay.load()
        cls.summary = replay.summarize(cls.rows)

    def test_snapshot(self):
        expected = json.loads((replay.ROOT / 'results.json').read_text(encoding='utf-8'))
        self.assertEqual(self.summary, expected)
        source = (replay.ROOT / 'suite/cases.psv').read_bytes().replace(b'\r\n', b'\n')
        self.assertEqual(hashlib.sha256(source).hexdigest(), '04e4936cedc2b7cb3f3a7aa62ef9787013f2fb239917dd6679ee011ee78ad76f')

    def test_pair_integrity(self):
        self.assertEqual(Counter(j['first'] for j in replay.schedule()[4:]), {'F': 281, 'V': 281})
        data = self.rows
        for bad in (data[:-2], data + data[:2], data[:8] + data[9:10] + data[8:9] + data[10:],
                    data[:10] + data[8:10] + data[12:], [dict(data[0], cached='9999')] + data[1:]):
            with self.assertRaises(ValueError):
                replay.validate(bad)

    def test_legal(self):
        self.assertEqual(self.summary['paired_pack'], dict(both=0, V_only=0, F_only=3, neither=21))
        for p, correct, strict, ask, extra, missing in [('V', 31, 24, 4, 3, 0), ('F', 40, 40, 16, 13, 34)]:
            law = self.summary[p]['legal']
            t = law['pack']
            self.assertEqual((t['decisions'], t['strict'], t['asked_correctly'],
                              t['unnecessary_asks'], law['absent']['strict']),
                             (correct, strict, ask, extra, missing))
        for job in cases.schedule():
            key = job['expected']
            self.assertEqual(grade(json.dumps(key), key), (key['k'], 1, 1))

    def test_format(self):
        ref = dict(k='H', nguon=1, hoi='B')
        for invalid in ('{}', '[]', 'null', '{"k":"H","nguon":1,"hoi":"B","k":"H"}',
                        json.dumps(dict(ref, nguon=True)), json.dumps(dict(ref, extra=1))):
            self.assertEqual(grade(invalid, ref)[0], 'format')
        self.assertEqual(grade(json.dumps(dict(ref, hoi='C')), ref), ('H', 1, 0))
        self.assertEqual(grade(' 1\n', (1, 2))[0], 'ok')
        self.assertEqual(grade('2', (1, 2))[0], 'wrong')
        for s in ('1.', '１', '1 2', '3'):
            self.assertEqual(grade(s, (1, 2))[0], 'format')

    def test_exam(self):
        arms = {arm: {j['item'] for j in exam.schedule() if j['arm'] == arm}
                for arm in ('closed', 'open', 'rotate')}
        self.assertEqual(list(map(len, arms.values())), [178, 60, 60])
        self.assertEqual(len(arms['open'] & arms['rotate']), 22)
        for n in (2, 3, 4):
            for i in range(1, n+1):
                choices = list(range(n))
                shown, key = exam.options(42, dict(key=i, choices=choices), True)
                self.assertNotEqual(i, key)
                self.assertEqual(shown[key-1], choices[i-1])
        for p, closed, opened, rotated in [('V', 143, 56, 47), ('F', 155, 57, 55)]:
            report = self.summary[p]['driving']
            self.assertEqual([report[x]['results']['ok'] for x in ('closed','open','rotate','direct')],
                             [closed, opened, rotated, 53])

    def test_cost_and_missingness(self):
        v = self.summary['V']
        self.assertEqual(v['driving']['closed']['results']['empty'], 3)
        self.assertEqual(v['driving']['open']['results']['timeout'], 1)
        self.assertEqual(v['usage']['main']['metered'], 561)
        self.assertEqual(v['usage']['main_plus_pilots']['vnd_known'], '853.088')
        self.assertEqual(self.summary['F']['usage']['main_plus_pilots']['vnd_known'], '1435.7969208')

    def test_client_offline(self):
        with patch('socket.getaddrinfo', side_effect=AssertionError('network')):
            with self.assertRaises(PermissionError):
                client.measure({}, 'V', key='', interface='')
            for p, flag in [('V', 'enable_thinking'), ('F', 'thinking')]:
                body = json.loads(client.request_body(p, {'messages': []}))
                self.assertEqual(body['max_tokens'], 128)
                self.assertEqual(body['chat_template_kwargs'], {flag: False})
            frames = [b'data: {"model":"VAI-Legal-1.3.3","choices":[{"delta":{}}]}',
                      b'data: {"model":"hosted_vllm/VAI-Legal-1.3.3","choices":[{"finish_reason":"stop"}],'
                      b'"usage":{"prompt_tokens":100,"completion_tokens":41}}', b'data: [DONE]']
            x = client.consume(frames, lambda: 0, 'V')
            self.assertTrue(x['done'])
            self.assertEqual(grade(x['answer'], (1, 2))[0], 'empty')
            with self.assertRaises(ValueError):
                client.consume(frames, lambda: 0, 'F')
