"""Verify archived VAI comparisons offline. No API, network or credentials."""
import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
VI = '2026-12-22-vai-vs-deepseek'
LAW = '2026-12-29-vai-vs-deepseek-legal'
THINK = '2026-12-29-vai-thinking'
KITS = {
    VI: (624, 'benchmark-vai-1-3-vs-deepseek-v4-1-flash'),
    LAW: (562, 'cho-vai-1-3-thi-dung-mon-so-truong'),
    THINK: (1440, 'bat-thinking-vai-1-3-co-lam-bai-tot-hon-khong'),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify_files():
    for line in (ROOT / 'answers.sha256').read_text('utf8').splitlines():
        digest, file = line.split('  ', 1)
        require(hashlib.sha256((ROOT / file).read_bytes()).hexdigest() == digest, file)


def records(name):
    kit = ROOT / name

    def table(file):
        with (kit / file).open(encoding='utf8', newline='') as f:
            return list(csv.DictReader(f))

    ms = [m for m in table('measurements.csv') if m['pair'] != '0']
    rows = (kit / 'responses.jsonl').read_text('utf8').splitlines()
    require(len(ms) == len(rows) == 2 * KITS[name][0], name)
    votes = table('votes.csv') if name == VI else []
    ballots = {int(x['pair']): x for x in votes}
    if name == VI:
        require(len(votes) == len(ballots) == 24, 'votes')
    for j in range(1, KITS[name][0] + 1):
        pair = {}
        for i in (2*j-2, 2*j-1):
            m, r = ms[i], json.loads(rows[i])
            p = r['provider']
            require(set(r) == {'pair', 'provider', 'answer', 'finish'}
                    and type(r['answer']) is str and type(r['pair']) is int
                    and r['pair'] == j and m['pair'] == str(j)
                    and p in ('V', 'F') and p not in pair and m['provider'] == p,
                    f'{name} line {i+1}')
            pair[p] = m, r['answer'], r['finish']
        yield j, pair, ballots.get(j)


def grade(name, pdf_dir):
    # Separate processes keep the suites' same-named modules isolated.
    sys.path.insert(0, str(ROOT / name))
    if name == VI:
        from suite.cases import C, grade as vietnamese
    elif name == THINK:
        from study import questions, classify
        gold = questions()
    else:
        from suite import cases, scoring, exam
        from rebuild import rebuild
        jobs = rebuild(pdf_dir) if pdf_dir else cases.schedule() + exam.schedule()

    count = Counter()
    for j, pair, vote in records(name):
        if vote:
            left = vote['A']
            right = {'V': 'F', 'F': 'V'}[left]
            identical = pair[left][1].strip() == pair[right][1].strip()
            require(int(vote['identical']) == identical, j)
        for p, (m, a, finish) in pair.items():
            where = f'{name} pair {j} {p}'
            if name == VI:
                case = C[m['task']]
                require((case['kind'] == 'blind') == bool(vote), where)
                if vote:
                    require(finish == 'stop' and a.strip() and m['result'] == 'unscored', where)
                    count['writing (structure only)'] += 1
                    continue
                require(finish in ('stop', 'length'), where)
                label = ('cap' if finish == 'length' else 'empty' if not a.strip()
                         else vietnamese(case, a))
                require(label == m['result'], where)
            elif name == THINK:
                status = {'stop': 'ok', 'length': 'cut', 'access': 'access'}[finish]
                key = gold[m['case'], m['variant'], m['group']]['expected']
                g = classify(a, key, m['mode']) if status == 'ok' else ('',)*4
                fields = ('status', 'decision', 'source_ok', 'field_ok', 'explanation_first')
                require((status, *map(str, g)) == tuple(m[k] for k in fields), where)
            else:
                job = jobs[j-1]
                require(all(job[k] == m[k] for k in ('arm', 'item', 'variant')), where)
                require(finish in ('timeout', 'stop'), where)
                if 'expected' not in job:
                    require(not pdf_dir, where)
                    count['driving (IDs only, supply PDFs to grade)'] += 1
                    continue
                g = ('timeout', '', '') if finish == 'timeout' else scoring.grade(a, job['expected'])
                require(tuple(map(str, g)) == (m['result'], m['source_ok'], m['field_ok']), where)
            count['matched label or status'] += 1
    print(name, dict(count), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdfs', type=Path, help='directory of five original PDFs for driving')
    parser.add_argument('--view', action='store_true', help='also generate answers.html')
    parser.add_argument('--kit', choices=KITS, help=argparse.SUPPRESS)
    args = parser.parse_args()
    verify_files()
    if args.kit:
        grade(args.kit, args.pdfs)
        return
    for name in KITS:
        cmd = [sys.executable, '-B', str(Path(__file__).resolve()), '--kit', name]
        if args.pdfs and name == LAW:
            cmd.extend(['--pdfs', str(args.pdfs)])
        subprocess.run(cmd, check=True)
    if args.view:
        from render_answers import render
        render(ROOT, KITS, records)


if __name__ == '__main__':
    main()
