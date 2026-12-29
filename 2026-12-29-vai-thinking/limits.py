"""Supplementary experiment: variable completion budgets on mode B only."""
import argparse
import csv
import json
import math
import os
import random
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from statistics import median

import live
import replay
import study
from suite import client

LIMITS = (2048, 4096, 8192)
FIELDS = live.FIELDS + ['limit']


def selection():
    cuts = Counter((r['provider'], r['id'][1:]) for r in replay.load()
                   if r['mode'] == 'B' and r['status'] == 'cut')
    sets = [{q for (p, q), n in cuts.items() if p == provider and n == 3} for provider in 'VF']
    if [len(s) for s in sets] != [16, 4] or len(set.intersection(*sets)) != 3:
        raise ValueError('Unexpected source sample')
    return sorted(set.union(*sets))


def schedule():
    questions = selection()
    seed = random.Random(20261229)
    plan = []
    for rep in range(1, 4):
        block = [(q, limit) for q in questions for limit in LIMITS]
        seed.shuffle(block)
        if rep == 1:  # check acceptance of the largest setting within the scored run
            block.insert(0, block.pop(next(i for i, (_, n) in enumerate(block) if n == max(LIMITS))))
        for (case, variant, group), limit in block:
            values = len(plan)+1, rep, case, variant, group, limit
            plan.append(dict(zip(('pair', 'pass', 'case', 'variant', 'group', 'limit'), values), mode='B'))
    return plan


def build(pdfs):
    original = {tuple(m[k] for k in ('pass', 'case', 'variant', 'group')): (b, e)
                for m, b, e in live.schedule(pdfs) if m['mode'] == 'B'}
    for meta in schedule():
        key = tuple(str(meta[k]) for k in ('pass', 'case', 'variant', 'group'))
        bodies, expected = original[key]
        yield meta, {p: dict(bodies[p], max_tokens=meta['limit']) for p in 'VF'}, expected


def bound(body):
    return 1024 + sum(len(m['content'].encode()) for m in body['messages'])


def charge(p, n, out):
    a, _, b = replay.RATES[p]
    return math.ceil(1.25 * (n*a + out*b) / 1e6) + 1


def validate(p, body, result, expected, ms):
    n, h, out, think = [result['usage'].get(k) for k in ('input', 'cache', 'output', 'think')]
    limit = body['max_tokens']
    if (not result['done'] or result['model'] not in client.MODELS[p]
            or result['finish'] not in ('stop', 'length')
            or not all(type(x) is int for x in (n, h, out, think))
            or not (0 <= h <= n <= bound(body) and n > 0 and 0 < think <= out <= limit)
            or (result['finish'] == 'length' and out != limit)
            or re.search(r'</?think', result['answer'], re.I)):
        raise ValueError('Invalid measurement')
    cut = result['finish'] == 'length'
    labels = ('',)*4 if cut else study.classify(result['answer'], expected, 'B')
    return dict(provider=p, status='cut' if cut else 'ok', input=n, cached=h, output=out,
                thinking=think, ms=ms, **dict(zip(FIELDS[8:12], labels)))


def measure(p, body, expected, key, interface):
    host, path, _, _ = client.APIS[p]
    data = json.dumps(body, ensure_ascii=False).encode()
    headers = {'Authorization': 'Bearer '+key, 'Content-Type': 'application/json',
               'Accept': 'text/event-stream', 'Connection': 'close'}
    start = time.monotonic()

    def elapsed():
        return round(1000 * (time.monotonic() - start), 2)

    with closing(client.IPv4(host, interface)) as conn:
        conn.request('POST', path, body=data, headers=headers)
        with conn.getresponse() as response:
            if response.status != 200:
                raise RuntimeError(f'{p}: HTTP {response.status}')
            if 'text/event-stream' not in response.getheader('Content-Type', ''):
                raise ValueError('Not SSE')
            result = client.consume(response, elapsed, p)
    return validate(p, body, result, expected, elapsed())


def run(jobs, dest, interface, budgets, *, allow_paid=False):
    if (allow_paid is not True or not re.fullmatch('[a-z0-9]+', interface)
            or any(type(budgets[p]) is not int or budgets[p] <= 0 for p in 'VF')
            or [m for m, _, _ in jobs] != schedule()):
        raise PermissionError('Check consent, schedule and budget')
    keys = {p: os.environ.get(k, '') for p, k in live.KEYS.items()}
    if len(set(keys.values())) != 2 or not all(re.fullmatch('[!-~]+', k) for k in keys.values()):
        raise ValueError('Set two distinct provider keys')
    if study.BASE.parent in dest.resolve().parents or dest.is_symlink():
        raise ValueError('Use a new output file outside the repository')
    spent = dict.fromkeys('VF', 0)
    with open(dest, 'x', newline='', encoding='utf-8',
              opener=lambda name, flags: os.open(name, flags, 0o600)) as f, ThreadPoolExecutor(2) as pool:
        writer = csv.DictWriter(f, FIELDS, lineterminator='\n')
        writer.writeheader()
        for meta, bodies, expected in jobs:
            hold = {p: charge(p, bound(bodies[p]), meta['limit']) for p in 'VF'}
            if any(spent[p] + hold[p] > budgets[p] for p in 'VF'):
                raise RuntimeError('Insufficient estimated budget for next pair')
            print('submit', meta['pair'], meta['limit'], spent, hold, flush=True)
            tasks = {p: pool.submit(measure, p, bodies[p], expected, keys[p], interface) for p in 'VF'}
            rows = [dict(meta, **tasks[p].result()) for p in 'VF']
            writer.writerows(rows)
            f.flush()
            os.fsync(f.fileno())
            for row in rows:
                spent[row['provider']] += charge(row['provider'], row['input'], row['output'])
            print('done', meta['pair'], [(r['status'], r['output']) for r in rows], flush=True)
    return spent


def report(path):
    with path.open(encoding='utf-8', newline='') as f:
        rows = list(csv.DictReader(f))
    plan = schedule()
    if len(rows) != 2*len(plan) or any(any(row[k] != str(v) for k, v in plan[i//2].items())
                                        for i, row in enumerate(rows)):
        raise ValueError('Wrong schedule or incomplete run')
    replay.score(rows)
    for p in 'VF':
        for cap in LIMITS:
            group = [r for r in rows if r['provider'] == p and int(r['limit']) == cap]
            print(p, cap, dict(cut=sum(r['status']=='cut' for r in group),
                               hits=sum(r['hit'] for r in group),
                               hits_pack=sum(r['hit'] for r in group if r['group']=='pack'),
                               thinking=median(int(r['thinking']) for r in group),
                               ms=replay.latency(group), vnd=round(sum(map(replay.cost, group)), 2)))


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--pdfs', type=Path)
    source.add_argument('--report', type=Path)
    parser.add_argument('--allow-paid', action='store_true')
    parser.add_argument('--interface')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--budget-vnd', type=int)
    args = parser.parse_args()
    if args.report:
        report(args.report)
        return
    jobs = list(build(args.pdfs))
    print(len(jobs), 'pairs; no-cache full-length buffered estimates (VND):',
          {p: sum(charge(p, bound(b[p]), m['limit']) for m, b, _ in jobs) for p in 'VF'})
    if not args.allow_paid:
        return
    if not (args.interface and args.output and args.budget_vnd):
        parser.error('need interface, new output path, and per-provider budget')
    try:
        run(jobs, args.output, args.interface, dict.fromkeys('VF', args.budget_vnd), allow_paid=True)
    except Exception as error:
        raise SystemExit('Stopped; check provider usage before any rerun: '+live.diagnostic(error)) from None
    report(args.output)


if __name__ == '__main__':
    main()
