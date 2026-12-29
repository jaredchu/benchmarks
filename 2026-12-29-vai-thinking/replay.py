"""Recompute the article tables from sanitized label and usage records."""
import csv
import hashlib
import json
from collections import Counter
from math import ceil
from pathlib import Path
from statistics import median
from study import questions

DATA = Path(__file__).with_name('measurements.csv')
DIGEST = '3f46c988d8318eac4deb79575d5e7e2ab0901ddb94ab44c0674e38be2b949a4b'
RATES = {'V': (1800, 400, 3550), 'F': (7322, 78.45, 31380)}


def cost(row):
    regular, cached, output = RATES[row['provider']]
    n, h, out = (int(row[k]) for k in ('input', 'cached', 'output'))
    return ((n-h)*regular + h*cached + out*output) / 1_000_000


def load():
    if hashlib.sha256(DATA.read_bytes()).hexdigest() != DIGEST:
        raise ValueError('Unexpected measurements, check LF line endings')
    with DATA.open(encoding='utf-8', newline='') as f:
        rows = list(csv.DictReader(f))
    return score(rows)


def score(rows):
    gold = questions()
    for index, row in enumerate(rows):
        key = tuple(row[k] for k in ('case', 'variant', 'group'))
        expected = gold[key]['expected']['k']
        row['id'] = (row['pass'], *key)
        if (int(row['pair']) != index//2 + 1 or row['provider'] != 'VF'[index%2]
                or (index%2 and (row['id'], row['mode']) != (rows[index-1]['id'], rows[index-1]['mode']))):
            raise ValueError('Broken pair')
        row['source'] = row['status'] == 'ok' and row['source_ok'] == '1'
        row['wrong'] = row['source'] and row['decision'] != expected
        row['hit'] = row['source'] and not row['wrong'] and row['field_ok'] == '1'
    return rows


def latency(rows):
    return median(float(r['ms']) for r in rows if r['ms'])


def summarize(rows, excluded):
    pack = [r for r in rows if r['group'] == 'pack']
    absent = [r for r in rows if r['group'] == 'absent']
    complete = sorted(float(r['ms']) for r in rows if r['status'] == 'ok')
    hits = Counter(r['id'][:2] for r in pack if r['hit'])
    triples = {k for k, count in hits.items() if count == 3}
    metered = [r for r in rows if r['ms']]
    amount = sum(cost(r) for r in metered)
    count = sum(r['hit'] for r in rows)
    return dict(triplets=[sum(p == rep for p, _ in triples) for rep in '123'],
                always=sum(n == 3 for n in Counter(case for _, case in triples).values()),
                matched_70=len(triples - excluded), pack=sum(r['hit'] for r in pack),
                absent=sum(r['hit'] for r in absent), hits=count,
                strict=sum(r['hit'] and r['explanation_first'] != '0' for r in rows),
                pack_decisions=Counter(r['decision'] for r in pack if r['status'] == 'ok'),
                pack_source=sum(r['source'] for r in pack), pack_wrong=sum(r['wrong'] for r in pack),
                status=Counter(r['status'] for r in rows),
                reasoning_only_cuts=sum(r['status'] == 'cut' and r['thinking'] == '2048' for r in rows),
                metered=len(metered), estimated_vnd=round(amount, 4),
                vnd_per_hit=round(amount/count, 2) if len(metered) == 360 and count else None,
                median_ms=latency(rows), pack_median_ms=latency(pack),
                completed_median_ms=median(complete) if complete else None,
                completed_p95_ms=complete[ceil(.95*len(complete))-1] if complete else None)


def report():
    return summarize_run(load())


def summarize_run(rows):
    if len(rows) != 2880:
        raise ValueError("Need a complete run")
    excluded = {r['id'][:2] for r in rows if r['status'] == 'access'}
    result = {}
    for provider in 'VF':
        groups = {m: [r for r in rows if r['provider'] == provider and r['mode'] == m] for m in 'ABCD'}
        result[provider] = {m: summarize(group, excluded) for m, group in groups.items()}
        if not excluded:  # No historical 401 exclusions in a fresh complete run.
            for summary in result[provider].values():
                del summary['matched_70']
        a, b = [{r['id']: r for r in groups[m] if r['group'] == 'pack'} for m in 'AB']
        lost = [b[k] for k in a if a[k]['hit'] and not b[k]['hit']]
        follow = [b[k] for k in a if a[k]['wrong']]
        result[provider]['pack_AB'] = dict(gain=sum(not a[k]['hit'] and b[k]['hit'] for k in a),
            lost=len(lost), lost_cut=sum(r['status'] == 'cut' for r in lost),
            wrong_source_matched_then=Counter('hit' if r['hit'] else 'wrong_decision' if r['wrong']
                                             else r['status'] for r in follow))
    return result


if __name__ == '__main__':
    print(json.dumps(report(), indent=2, sort_keys=True))
