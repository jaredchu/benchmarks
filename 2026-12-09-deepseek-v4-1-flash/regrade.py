"""Regrade both providers’ December 9 visible answers offline."""
import hashlib
import json
from pathlib import Path

from benchmark import CASES, grade
from replay import DATA, load

RESPONSES = Path(__file__).with_name('responses.jsonl')
DIGEST = '88a12ef2206b0e7b0ae35e0effa1180d53ff81c0623cac6430ac16b5eb22698e'
FIELDS = {'environment', 'round', 'case', 'provider', 'finish', 'answer'}


def regrade(rows, measurements):
    cases = {case.name: case for case in CASES}
    pending = set(measurements)
    results = {'deepseek': [0, 0], 'fpt': [0, 0]}
    for n, row in enumerate(rows, 1):
        if (not isinstance(row, dict) or row.keys() != FIELDS or type(row['round']) is not int
                or not all(isinstance(row[k], str) for k in FIELDS - {'round'})):
            raise ValueError(f'Unexpected fields at line {n}')
        key = (row['environment'], row['round'], row['case'], row['provider'])
        if key not in pending:
            raise ValueError(f'Unexpected or duplicate measurement at line {n}')
        pending.remove(key)
        counts = results[row['provider']]
        counts[1] += 1
        if row['finish'] == 'stop' and grade(cases[row['case']], row['answer']):
            counts[0] += 1
    if pending:
        raise ValueError('Missing answers')
    return {api: tuple(counts) for api, counts in results.items()}


def verify(path=RESPONSES):
    # Normalize checkout line endings, not escaped characters in JSON strings.
    data = path.read_bytes().replace(b'\r\n', b'\n')
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError('Unexpected response snapshot')
    return regrade(map(json.loads, data.splitlines()), load(DATA))


if __name__ == '__main__':
    results = verify()
    for api, name in [('deepseek', 'DeepSeek API'), ('fpt', 'FPT AI Factory (VN:DeepSeek-V4.1-Flash)')]:
        passed, total = results[api]
        print(f'{name}: {passed}/{total} passed')
    if results != {'deepseek': (180, 180), 'fpt': (180, 180)}:
        raise SystemExit('Does not match the article')
