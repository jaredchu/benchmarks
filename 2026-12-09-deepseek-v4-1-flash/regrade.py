"""Check the archived DeepSeek API answers offline, not the FPT answers."""
import hashlib
import json
from pathlib import Path

from benchmark import CASES, grade
from replay import DATA, load

RESPONSES = Path(__file__).with_name('responses.jsonl')
DIGEST = '118eaa7efe22fc300a508db1f71bf8916e65d198ee9f16b2f3cb5902ed5b12f2'
FIELDS = {'environment', 'round', 'case', 'provider', 'finish', 'answer'}


def regrade(rows, measurements):
    cases = {case.name: case for case in CASES}
    pending = {key for key in measurements if key[3] == 'deepseek'}
    passed = total = 0
    for n, row in enumerate(rows, 1):
        if (not isinstance(row, dict) or row.keys() != FIELDS or type(row['round']) is not int
                or not all(isinstance(row[k], str) for k in FIELDS - {'round'})):
            raise ValueError(f'Unexpected fields at line {n}')
        key = (row['environment'], row['round'], row['case'], row['provider'])
        if key not in pending:
            raise ValueError(f'Unexpected or duplicate measurement at line {n}')
        pending.remove(key)
        total += 1
        if row['finish'] == 'stop' and grade(cases[row['case']], row['answer']):
            passed += 1
    if pending:
        raise ValueError('Missing DeepSeek API answers')
    return passed, total


def verify(path=RESPONSES):
    # Normalize checkout line endings, not escaped characters in JSON strings.
    data = path.read_bytes().replace(b'\r\n', b'\n')
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError('Unexpected response snapshot')
    return regrade(map(json.loads, data.splitlines()), load(DATA))


if __name__ == '__main__':
    passed, total = verify()
    print(f'DeepSeek API: {passed}/{total} passed. FPT answers not included.')
    if (passed, total) != (180, 180):
        raise SystemExit('Does not match the article')
