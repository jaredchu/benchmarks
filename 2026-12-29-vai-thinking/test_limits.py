import csv
import io
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import limits as x


def fake(p, body, expected, key, interface):
    out = body['max_tokens']
    return x.validate(p, body, dict(model=sorted(x.client.MODELS[p])[0], done=True,
                      usage=dict(input=128, cache=0, output=out, think=out),
                      finish='length', answer=''), expected, 112)


class Tests(unittest.TestCase):
    def test_selection(self):
        self.assertEqual(Counter(q[-1] for q in x.selection()), {'pack': 7, 'absent': 10})
        plan = x.schedule()
        self.assertEqual(len(plan), 153)
        self.assertEqual(plan[0]['limit'], 8192)
        for rep in (1, 2, 3):
            for cap in x.LIMITS:
                self.assertEqual(sorted((m['case'], m['variant'], m['group']) for m in plan
                                        if m['pass']==rep and m['limit']==cap), x.selection())

    def test_rejects_clamp_or_missing_usage(self):
        body = dict(messages=[], max_tokens=8192)
        r = dict(model='VAI-Legal-1.3.3', done=True, answer='', finish='length',
                 usage=dict(input=128, cache=0, output=2048, think=2048))
        with self.assertRaises(ValueError):
            x.validate('V', body, r, {}, 12)
        r.update(finish='stop', answer='{"k":"S","nguon":1,"hoi":""}')
        gold = dict(k='S', nguon=1, hoi='')
        self.assertEqual(x.validate('V', body, r, gold, 12)['source_ok'], 1)
        r['usage']['think'] = None
        with self.assertRaises(ValueError):
            x.validate('V', body, r, gold, 12)

    @patch.dict(x.os.environ, {'VT_VAI13_KEY':'dummy1','FPT_DEEPSEEK_KEY':'dummy2'})
    def test_simulation(self):
        jobs = [(m, {p:dict(messages=[], max_tokens=m['limit']) for p in 'VF'}, {})
                for m in x.schedule()]
        with tempfile.TemporaryDirectory() as d, patch.object(x, 'measure', side_effect=fake) as call, \
                redirect_stdout(io.StringIO()):
            dest = Path(d)/'test.csv'
            args = jobs, dest, 'en0', dict(V=50000, F=50000)
            with self.assertRaises(PermissionError):
                x.run(*args)
            with self.assertRaises(RuntimeError):
                x.run(jobs, Path(d)/'small.csv', 'en0', dict(V=1,F=1), allow_paid=True)
            call.assert_not_called()
            x.run(*args, allow_paid=True)
            x.report(dest)
            with self.assertRaises(FileExistsError):
                x.run(*args, allow_paid=True)
            self.assertEqual(call.call_count, 306)
            with dest.open() as f:
                self.assertEqual(sum(r['status']=='cut' for r in csv.DictReader(f)), 306)
            call.side_effect = RuntimeError('service')
            with self.assertRaises(RuntimeError):
                x.run(jobs, Path(d)/'fail.csv', 'en0', args[-1], allow_paid=True)
            self.assertEqual(call.call_count, 308)
