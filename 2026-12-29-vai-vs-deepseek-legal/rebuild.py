"""Optional local reconstruction from user-supplied PDFs. No API requests."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from suite import cases, exam

ROOT = Path(__file__).resolve().parent
PDFS = {
    '020': '46e0249293e4ef5970697c53940db862a068443fe63800aa8a553c1c73f40c9b',
    '360': 'e83b092fd1e93a63d3082424bd63e7ad99afcf39ba3729f6d82ce19fe8b33690',
    '361': '55ba152f3abe925d9a75418c3e61bc0122824db41a0d2352053dbff2c6264f8c',
    '600': '0fcaae3feaa15b873847ed7d5c25879e453cb95d4ccd8e077bc4aad0f478a359',
    'cantho': '6a6dab8543eb334b36ac9de6abcd938e864f2e0e915be27c3a2157ee6e518575',
}
EXPECTED = '04474372e923a947f7367482caae4596679fe86315b3d6e85b22b8576145c8bc'
MESSAGES = 'd2de168d98f3836cd2e5859e26674811a6a0c226edae20c8bb20f17358117f5f'


def fingerprint(objects):
    return hashlib.sha256(json.dumps(objects, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':')).encode()).hexdigest()


def rebuild(directory):
    files = {key: directory / (key + '.pdf') for key in PDFS}
    for key, path in files.items():
        if hashlib.sha256(path.read_bytes()).hexdigest() != PDFS[key]:
            raise ValueError(f'Unexpected PDF: {key}')
    text = {}
    for key in ('020', '360', '361', '600'):
        command = ['/usr/bin/swift', ROOT / 'suite/gazette.swift', files[key].resolve()]
        text[key] = subprocess.check_output(command).decode('utf-8').split('\n')
    questions = exam.extract(files['cantho'].read_bytes())
    jobs = cases.schedule(text) + exam.schedule(text, questions)
    if fingerprint([j['messages'] for j in jobs]) != MESSAGES:
        raise ValueError('Prompt mismatch: check PDF extraction versions')
    if fingerprint([j['expected'] for j in jobs]) != EXPECTED:
        raise ValueError('Reference key mismatch')
    return jobs


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    print(len(rebuild(parser.parse_args().directory)), 'prompt pairs verified')
