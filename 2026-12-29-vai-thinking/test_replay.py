import unittest
import replay
import study


class StudyTest(unittest.TestCase):
    def test_design(self):
        rows = replay.load()
        ids = {(p, r, *k, m) for p in 'VF' for r in '123' for k in study.questions() for m in 'ABCD'}
        self.assertEqual(len(rows), 2880)
        self.assertEqual(ids, {(r['provider'], *r['id'], r['mode']) for r in rows})
        self.assertEqual([r['pair'] for r in rows if r['status'] == 'access'], ['173', '1031'])
        for r in rows:
            if r['status'] != 'access':
                self.assertEqual(int(r['thinking']) > 0, r['mode'] in 'BD')
                self.assertLessEqual(int(r['cached']), int(r['input']))
                self.assertLessEqual(int(r['thinking']), int(r['output']))
                if r['status'] == 'cut':
                    self.assertEqual(r['output'], '2048')

    def test_table(self):
        result = replay.report()
        for p, counts in [('V', [0, 19, 14, 15]), ('F', [15, 68, 25, 65])]:
            self.assertEqual([sum(result[p][m]['triplets']) for m in 'ABCD'], counts)
        for p, total in [('V', 7943.3592), ('F', 19874.5481)]:
            amount = sum(result[p][mode]['estimated_vnd'] for mode in 'ABCD')
            self.assertAlmostEqual(amount, total, delta=0.00021)
        self.assertEqual(result['V']['pack_AB']['wrong_source_matched_then'],
                         dict(hit=57, wrong_decision=18, cut=33))
        self.assertEqual(result['V']['D']['strict'], 145)
        self.assertEqual(result['V']['B']['pack_median_ms'], 8662.89)
        self.assertEqual(result['F']['B']['matched_70'], 66)
        self.assertEqual(result['V']['A']['metered'], 359)
        self.assertEqual(result['V']['B']['vnd_per_hit'], 14.42)

    def test_explanation(self):
        key = dict(k='D', nguon=8, hoi='')
        core = '"k":"D","nguon":8,"hoi":""'
        reason = '"ly_do":"ok"'
        for text, first in [(reason+','+core, 1), (core+','+reason, 0), (core, 0)]:
            self.assertEqual(study.classify('{'+text+'}', key, 'C'), ('D', 1, 1, first))
        self.assertEqual(study.classify('{'+core+','+core+'}', key, 'D')[0], 'format')

    def test_modes(self):
        job = {'messages': [dict(role='system', content=study.cases.SYSTEM), dict(role='user', content='case')]}
        for m in 'ABCD':
            for p, flag in [('V', 'enable_thinking'), ('F', 'thinking')]:
                req = study.request(job, p, m)
                self.assertEqual(req['chat_template_kwargs'], {flag: m in 'BD'})
                self.assertEqual('ly_do' in req['messages'][0]['content'], m in 'CD')
        self.assertEqual(job['messages'][0]['content'], study.cases.SYSTEM)
