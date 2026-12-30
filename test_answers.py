"""Offline integrity and grader regression tests, run from the repository root."""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import answers


class Checks(unittest.TestCase):
    def test_archive(self):
        answers.verify_files()
        for name, (size, _) in answers.KITS.items():
            rows = list(answers.records(name))
            self.assertEqual(len(rows), size)
            self.assertTrue(all(set(pair) == {'V', 'F'} for _, pair, _ in rows))
            self.assertEqual(sum(bool(b) for _, _, b in rows), 24 if name == answers.VI else 0)

    def test_example(self):
        _, pair, vote = list(answers.records(answers.VI))[443]
        self.assertEqual(pair['V'][0]['task'], 'blind08')
        self.assertEqual((vote['A'], vote['opus'], vote['neon']), ('F', 'B', 'B'))

    def test_changed_inputs(self):
        source = answers.ROOT / answers.VI
        lines = (source / 'responses.jsonl').read_text('utf8').splitlines()
        with tempfile.TemporaryDirectory() as home:
            root = pathlib.Path(home)
            kit = root / answers.VI
            kit.mkdir()
            for name in ('measurements.csv', 'votes.csv'):
                (kit / name).write_bytes((source / name).read_bytes())
            with patch.object(answers, 'ROOT', root):
                for update in [dict(pair=2), dict(provider='unknown'), dict(answer=None), dict(extra=1)]:
                    row = dict(json.loads(lines[0]), **update)
                    (kit / 'responses.jsonl').write_text('\n'.join([json.dumps(row)] + lines[1:]), 'utf8')
                    with self.assertRaises(ValueError):
                        next(answers.records(answers.VI))

    def test_repeated_view(self):
        import shutil
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            for name in ('answers.py', 'render_answers.py', 'viewer.template', 'answers.sha256'):
                shutil.copy(answers.ROOT / name, root)
            for name in answers.KITS:
                shutil.copytree(answers.ROOT / name, root / name)
            cmd = [sys.executable, '-B', str(root / 'answers.py'), '--view']
            subprocess.run(cmd, capture_output=True, check=True)
            out = subprocess.run(cmd, capture_output=True, check=True)
            self.assertIn(b'Existing answers.html matches', out.stdout)
            path = root / 'answers.html'
            path.write_bytes(b'do not overwrite')
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            self.assertEqual(path.read_bytes(), b'do not overwrite')

    def test_regrade(self):
        proc = subprocess.run([sys.executable, '-B', str(answers.ROOT / 'answers.py')],
                              capture_output=True, text=True, check=True)
        for count in (1200, 48, 528, 596, 2880):
            self.assertIn(': ' + str(count), proc.stdout)


if __name__ == '__main__':
    unittest.main()
