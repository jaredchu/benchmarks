import csv
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import live
import replay


def pair(mode='B'):
    meta = dict(pair='1', case='G2', variant='S', group='pack', mode=mode)
    meta['pass'] = '1'
    job = {'messages': [dict(role='system', content='test'), dict(role='user', content='job')]}
    bodies = {p: live.study.request(job, p, mode) for p in 'VF'}
    return meta, bodies, dict(k='S', nguon=42, hoi='')


class Response(io.BytesIO):
    status = 200

    def getheader(self, *args):
        return 'text/event-stream'


def response(provider='F', finish='stop', think=10):
    event = dict(model=sorted(live.client.MODELS[provider])[0],
                 choices=[dict(delta=dict(content='{"k":"S","nguon":42,"hoi":""}',
                                          reasoning_content='private' if think else ''),
                               finish_reason=finish)],
                 usage=dict(prompt_tokens=50, completion_tokens=2048 if finish == 'length' else 30,
                            prompt_tokens_details=dict(cached_tokens=2),
                            completion_tokens_details=dict(reasoning_tokens=think)))
    return Response(b'data: ' + json.dumps(event).encode() + b'\n\ndata: [DONE]\n')


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name) / 'new.csv'
        for mock in [patch.dict(os.environ, {v: 'fake-' + k for k, v in live.KEYS.items()}),
                     patch('live.http.client.HTTPSConnection')]:
            self.http = mock.start()
            self.addCleanup(mock.stop)

    def test_diagnostics(self):
        for msg in ['Set two distinct provider keys', 'Estimated budget exceeded', 'F: HTTP 401']:
            self.assertEqual(live.diagnostic(RuntimeError(msg)), msg)
        self.assertEqual(live.diagnostic(ValueError('private response')), 'ValueError')
        self.assertNotIn('private', live.diagnostic(FileExistsError('private filename')))

    def test_dry(self):
        with patch('live.schedule', return_value=[pair()]), redirect_stdout(io.StringIO()):
            live.main(['folder'])
        self.http.assert_not_called()

    def test_guards(self):
        with self.assertRaises(PermissionError):
            live.run([pair()], self.out, 1000)
        with self.assertRaises(ValueError):
            live.run([pair()], live.replay.DATA, 1000, allow_paid=True)
        with self.assertRaises(RuntimeError):
            live.run([pair()], self.out, 1, allow_paid=True)
        with self.assertRaises(FileExistsError):
            live.run([pair()], self.out, 1000, allow_paid=True)
        self.http.assert_not_called()

    def test_paired_labels(self):
        def connect(host, timeout):
            from unittest.mock import Mock
            p = 'V' if host == live.client.APIS['V'][0] else 'F'
            conn = Mock()
            conn.getresponse.return_value = response(p, 'length' if p == 'V' else 'stop')
            return conn
        self.http.side_effect = connect
        spent = live.run([pair()], self.out, 1000, allow_paid=True)
        self.assertEqual(self.http.call_count, 2)
        self.assertGreater(min(spent.values()), 0)
        text = self.out.read_text()
        self.assertNotIn('private', text)
        self.assertNotIn('fake-', text)
        a, b = csv.DictReader(io.StringIO(text))
        self.assertEqual((a['status'], a['decision']), ('cut', ''))
        self.assertEqual((b['decision'], b['source_ok'], b['field_ok']), ('S', '1', '1'))

    def test_bad_streams(self):
        _, bodies, expected = pair()
        for stream in [response('V'), response(think=0), Response(b'data: [DONE]\n')]:
            self.http.return_value.getresponse.return_value = stream
            with self.assertRaises(ValueError):
                live.measure('F', bodies['F'], 'fake', 'B', expected)

    def test_stop_no_retry(self):
        def denied():
            r = Response()
            r.status = 401
            return r
        self.http.return_value.getresponse.side_effect = denied
        with self.assertRaisesRegex(RuntimeError, '401'):
            live.run([pair(), pair()], self.out, 1000, allow_paid=True)
        self.assertEqual(self.http.call_count, 2)
        self.assertEqual(len(self.out.read_text().splitlines()), 1)

    def test_all_cuts(self):
        rows = replay.load()
        for r in rows:
            r.update(decision='', source_ok='', field_ok='', status='cut', ms='100', input='50',
                     cached='0', output='2048', thinking='2048')
        data = replay.summarize_run(replay.score(rows))
        self.assertNotIn('matched_70', data['V']['B'])
        self.assertIsNone(data['V']['B']['completed_p95_ms'])
