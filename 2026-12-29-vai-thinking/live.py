"""Rebuild the measured order offline. Only --allow-paid enables new requests."""
import argparse
import csv
import hashlib
import http.client
import json
import math
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import replay
import study
from suite import client

sys.path.insert(0, str(study.BASE))
try:
    import rebuild
finally:
    sys.path.pop(0)

PLAN = '9a82a8cd609e6eaceb44170a31509c277cf7a3040ab502eb494133847361c646'
KEYS = {'V': 'VT_VAI13_KEY', 'F': 'FPT_DEEPSEEK_KEY'}
FIELDS = ('pair provider pass case variant group mode status decision source_ok field_ok '
          'explanation_first input cached output thinking ms').split()


def schedule(directory):
    lines = {}
    for name in ('020', '360', '361', '600'):
        pdf = (directory / (name + '.pdf')).resolve()
        if hashlib.sha256(pdf.read_bytes()).hexdigest() != rebuild.PDFS[name]:
            raise ValueError('Wrong source PDF: ' + name)
        env = {k: v for k, v in os.environ.items() if k not in KEYS.values()}
        cmd = ['/usr/bin/swift', study.BASE / 'suite/gazette.swift', pdf]
        lines[name] = subprocess.check_output(cmd, env=env).decode('utf-8').split('\n')
    jobs = study.questions(lines)
    pairs = []
    for row in replay.load()[::2]:
        job = jobs[row['id'][1:]]
        bodies = {p: study.request(job, p, row['mode']) for p in KEYS}
        labels = {k: row[k] for k in ('pair', 'pass', 'case', 'variant', 'group', 'mode')}
        pairs.append((labels, bodies, job['expected']))
    if len(pairs) != 1440 or any(rebuild.fingerprint([[b[p]['messages'], e] for _, b, e in pairs])
                                 != PLAN for p in KEYS):
        raise ValueError('Unexpected prompt or reference key; check PDF extraction')
    return pairs


def measure(provider, body, key, mode, expected):
    host, path, _, _ = client.APIS[provider]
    data = json.dumps(body, ensure_ascii=False).encode()
    headers = {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json',
               'Accept': 'text/event-stream', 'Connection': 'close'}
    start = time.monotonic()

    def elapsed():
        return round(1000 * (time.monotonic() - start), 2)

    with closing(http.client.HTTPSConnection(host, timeout=60)) as conn:
        conn.request('POST', path, body=data, headers=headers)
        with conn.getresponse() as response:
            if response.status != 200:
                raise RuntimeError(f'{provider}: HTTP {response.status}')
            if 'text/event-stream' not in response.getheader('Content-Type', ''):
                raise ValueError('Not SSE')
            result = client.consume(response, elapsed, provider)
    ms = elapsed()
    usage = result['usage']
    n, h, out, think = [usage.get(k) for k in ('input', 'cache', 'output', 'think')]
    if (not result['done'] or not result['model'] or result['finish'] not in ('stop', 'length')
            or any(type(v) is not int for v in (n, h, out, think))
            or not (0 <= h <= n and n > 0 and 0 <= think <= out and 0 < out <= 2048)
            or (think > 0) != (mode in 'BD') or (result['reasoning'] and not think)
            or re.search(r'</?think', result['answer'], re.I)):
        raise ValueError('Inconsistent stream or usage')
    status = 'cut' if result['finish'] == 'length' else 'ok'
    labels = ('',) * 4
    if status == 'ok':
        if not result['answer'].strip():
            raise ValueError('Empty completion')
        labels = study.classify(result['answer'], expected, mode)
    return dict(provider=provider, status=status, input=n, cached=h, output=out,
                thinking=think, ms=ms, **dict(zip(FIELDS[8:12], labels)))


def reserve(provider, body):
    # Estimate conservatively without assuming any cache hits.
    prompt = 1024 + sum(len(m['content'].encode()) for m in body['messages'])
    uncached, _, output = replay.RATES[provider]
    return math.ceil(1.25 * (prompt * uncached + 2048 * output) / 1e6) + 1


def run(pairs, destination, budget, *, allow_paid=False):
    if allow_paid is not True or type(budget) is not int or budget <= 0:
        raise PermissionError('Explicit billing consent and positive per-provider budget required')
    keys = {p: os.environ.get(name, '') for p, name in KEYS.items()}
    if len(set(keys.values())) != 2 or not all(re.fullmatch('[!-~]+', k) for k in keys.values()):
        raise ValueError('Set two distinct provider keys')
    dest = destination.resolve()
    if study.BASE.parent in dest.parents or not dest.parent.is_dir() or destination.is_symlink():
        raise ValueError('Use a new output file outside the repository')
    spent = dict.fromkeys(KEYS, 0.0)
    with open(dest, 'x', newline='', encoding='utf-8',
              opener=lambda path, flags: os.open(path, flags, 0o600)) as file, ThreadPoolExecutor(2) as pool:
        writer = csv.DictWriter(file, fieldnames=FIELDS, lineterminator='\n')
        writer.writeheader()
        for meta, bodies, expected in pairs:
            if any(spent[p] + reserve(p, bodies[p]) > budget for p in KEYS):
                raise RuntimeError('Insufficient estimated budget for next pair')
            futures = [pool.submit(measure, p, bodies[p], keys[p], meta['mode'], expected) for p in KEYS]
            rows = [dict(meta, **future.result()) for future in futures]
            writer.writerows(rows)
            file.flush()
            for row in rows:
                spent[row['provider']] += replay.cost(row)
            if any(value > budget for value in spent.values()):
                raise RuntimeError('Estimated budget exceeded')
    return spent


def diagnostic(error):
    # Only local messages and numeric HTTP status codes can be printed.
    if type(error) is FileExistsError:
        return 'Output exists; choose a new file'
    safe = {'Set two distinct provider keys', 'Use a new output file outside the repository',
            'Insufficient estimated budget for next pair', 'Estimated budget exceeded'}
    if type(error) in (RuntimeError, ValueError) and (str(error) in safe or
                                                     re.fullmatch(r'[VF]: HTTP [0-9]{3}', str(error))):
        return str(error)
    return type(error).__name__


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('pdfs', type=Path)
    parser.add_argument('--pairs', type=int)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--budget-vnd', type=int, help='estimated VND per provider')
    parser.add_argument('--allow-paid', action='store_true')
    args = parser.parse_args(argv)
    if args.pairs is not None and not 1 <= args.pairs <= 1440:
        parser.error('choose 1 to 1440 pairs')
    if args.allow_paid and not (args.output and args.pairs and (args.budget_vnd or 0) > 0):
        parser.error('paid runs require --output, --pairs and a positive --budget-vnd')
    pairs = schedule(args.pdfs)[:args.pairs]
    print(f'Verified schedule. Selected {len(pairs)} pairs ({2*len(pairs)} requests).')
    if not args.allow_paid:
        print('Dry run. No requests sent.')
        return
    try:
        spent = run(pairs, args.output, args.budget_vnd, allow_paid=True)
    except Exception as error:
        detail = diagnostic(error)
        raise SystemExit(f'Stopped ({detail}). Check output and provider usage before any rerun.') from None
    print('Estimated VND:', {p: round(v, 2) for p, v in spent.items()})
    if len(pairs) == 1440:
        with args.output.open(encoding='utf-8', newline='') as f:
            print(json.dumps(replay.summarize_run(replay.score(list(csv.DictReader(f)))), indent=2))


if __name__ == '__main__':
    main()
