import hashlib
import json
import unittest
from collections import Counter
from unittest.mock import patch

import replay as r
from suite import client
from suite.cases import C, grade


class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = r.read_csv(r.ROOT / 'measurements.csv', r.FIELDS)
        cls.ballots = r.read_csv(r.ROOT / 'votes.csv', r.VOTE_FIELDS)
        cls.data = r.calls(cls.rows)

    def test_frozen_inputs(self):
        r.verify_design()
        for path, expected in {
            'measurements.csv': 'fe625868a40f3afa48f44ca7501bd1dfcf46256092225a7add562cd06aff884c',
            'votes.csv': '00e0d22f27d9e085a7c0545c3dd05b484916cd30a630b8cf38d639bbaa860577',
            'anchor.json': '66e12d1a5a9e6324193c53bcb7e60dc348f57bccfdc7e8a4e52e5bd222e97eeb',
        }.items():
            text = (r.ROOT / path).read_text(encoding='utf-8')
            self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), expected)

    def test_summary(self):
        for p, deadlines, groups, lat, fees, policy, counts, chunks in [
            ('V', (245,252,254,255,255), [48,46,17,71,32,41], (451,817.76,1022.3),
             (173,542,773), ((24,28),(47,52)), (120,54,120), (127,125)),
            ('F', (179,204,229,274,294), [54,52,34,54,40,60], (480,672.11,11015.49),
             (245,422,979), ((6,28),(48,52)), (120,66,120), (89,115)),
        ]:
            s = r.summary(self.data, p)
            self.assertEqual(s['deadlines (1/2/5/10/60s) of 480'], deadlines)
            self.assertEqual(s['within 2s by block of 240'], chunks)
            self.assertEqual(s['groups (correct, total)'], dict(zip(r.GROUPS, [(n,80) for n in groups])))
            self.assertEqual(s['scored latency (n, median, p95 ms)'], lat)
            self.assertEqual(s['policy (THIEU vs other)'], policy)
            self.assertEqual(s['JSON (parseable, correct, total)'], counts)
            self.assertEqual(tuple(map(round, s['VND (first, all scored, scored repriced without cache)'])), fees)
        v, f = [r.summary(self.data, p) for p in 'VF']
        self.assertEqual(v['empty by group'], {'long':20, 'calc':4})
        self.assertEqual(v['reported output tokens on empty streams'], 1453)
        self.assertEqual(v['capped by group'], {'long':5})
        self.assertEqual(f['late successes / first visible after 2s'], (90,89))
        self.assertEqual(f['cached long'], 153216)
        self.assertEqual(f['input, cached first pass, cached all'], (255392,0,153216))
        self.assertEqual([round(s['anchor latency (n, median, p95 ms)'][1]) for s in (v,f)], [825,912])
        self.assertEqual([s['policy within 2s'] for s in (v,f)], [71,32])

    def test_bootstrap(self):
        for options, expected in [({}, (-8.125,-16.0417,-0.2083)),
                                  ({'deadline':2000}, (10,2.5,17.5)),
                                  ({'omit':'calc06'}, (-7.563,-15.7563,0.4202))]:
            self.assertEqual(tuple(round(x,4) for x in r.bootstrap(self.data, **options)), expected)

    def test_votes(self):
        votes = r.ballot(self.ballots)
        self.assertEqual(Counter(x['opus'] for x in votes), Counter(F=15,V=7,H=2))
        self.assertEqual(Counter(x['neon'] for x in votes), Counter(F=14,V=8,H=2))
        self.assertEqual([n for n,v in enumerate(votes,1) if v['opus'] != v['neon']], [24])
        self.assertEqual(sum(v['A']=='F' for v in votes), 14)
        self.assertEqual(sum(v['identical'] for v in votes), 2)

    def test_reject_bad_data(self):
        for rows in [self.rows[:-1], [self.rows[1]] + self.rows[1:]]:
            with self.assertRaises(ValueError):
                r.calls(rows)
        for field, value in [('ms','nan'), ('ttft_ms','999999'), ('cached','999999'), ('result','unscored')]:
            with self.assertRaises(ValueError):
                r.calls([dict(self.rows[0], **{field:value})] + self.rows[1:])
        for bad in [dict(self.ballots[0], opus='?'), dict(self.ballots[0],pair=self.ballots[1]['pair'])]:
            with self.assertRaises(ValueError):
                r.ballot([bad] + self.ballots[1:])

    def test_grading(self):
        self.assertEqual(grade(C['calc13'], '57\n'), 'ok')
        self.assertEqual(grade(C['calc13'], '57 items'), 'mismatch')
        self.assertEqual(grade(C['extract05'], '{"ids":["04","4","07"]}'), 'ok')
        self.assertEqual(grade(C['extract05'], '{"ids":["04","4","7"]}'), 'value_or_schema')
        self.assertEqual(grade(C['extract14'], '{"gram":2750,"gram":2750}'), 'invalid_json')
        self.assertEqual(grade(C['extract14'], '{"gram":2750.0}'), 'value_or_schema')

    def test_reference_without_network(self):
        with patch.object(client, 'IPv4') as mock:
            with self.assertRaises(PermissionError):
                client.measure(1, 'V', key='', interface='')
            mock.assert_not_called()
        for p, flag in [('V','enable_thinking'), ('F','thinking')]:
            body = json.loads(client.request_body(p, r.JOBS[0]))
            self.assertEqual(body['chat_template_kwargs'], {flag:False})
            self.assertEqual(body['max_tokens'], 256)
        result = client.consume([b'data: {"choices":[{"delta":{"content":" "}}]}',
                                 b'data: {"choices":[{"delta":{"content":"57"},"finish_reason":"stop"}]}',
                                 b'data: [DONE]'], lambda: 42)
        self.assertEqual((result['ttft'],result['answer'],result['done']), (42,' 57',True))
        empty = client.consume([b'data: {"choices":[{"finish_reason":"stop"}]}',b'data: [DONE]'], lambda: 1)
        self.assertEqual((empty['ttft'],empty['answer'],empty['done']), (None,'',True))
