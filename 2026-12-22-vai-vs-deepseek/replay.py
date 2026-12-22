"""Recompute the December 22 tables offline. No clients, credentials or raw answers."""
import csv
import hashlib
import math
import random
import statistics
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from suite.cases import C, canon, schedule

ROOT = Path(__file__).resolve().parent
GROUPS = ('chat', 'extract', 'calc', 'policy', 'long', 'dev')
JOBS = schedule()
JUDGES = ('opus', 'neon')
STYLES = ('support', 'technical', 'editing', 'summary')
# Hundredths of VND per million input (uncached, cached), output tokens.
RATES = {'V': (180000, 40000, 355000), 'F': (367640, 3939, 1575600)}
FIELDS = 'pair,task,rep,provider,ms,ttft_ms,result,input,cached,output'
VOTE_FIELDS = 'ballot,pair,A,identical,opus,neon'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def verify_design():
    for obj, expected in [
        (C, '0e5fc384182e5d5d2f303c19f7fe54df89638d6e04fbc1d31ef8d21e3fa94fc2'),
        (JOBS, 'ed744e0fd470d67f87d32fb21c84ef6135c4a90895ed34058c24a0f80b52596c'),
    ]:
        require(hashlib.sha256(canon(obj).encode()).hexdigest() == expected,
                'Cases or schedule changed; try the original CPython 3.9 generator')


def read_csv(path, fields):
    with path.open(encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        require(reader.fieldnames == fields.split(','), f'Unexpected header in {path.name}')
        rows = list(reader)
        require(all(None not in r and None not in r.values() for r in rows), 'Ragged CSV')
        return rows


@dataclass(frozen=True)
class Call:
    task: str
    group: str
    block: int
    rep: int
    provider: str
    ms: float
    first: Optional[float]
    result: str
    tokens_in: int
    cached: int
    tokens_out: int

    def passed(self, deadline=60000):
        return self.result == 'ok' and self.ms <= deadline

    def charge(self, use_cache=True):
        normal, discounted, output = RATES[self.provider]
        hits = self.cached if use_cache else 0
        return (self.tokens_in - hits) * normal + hits * discounted + self.tokens_out * output


def calls(rows):
    require(len(rows) == 2 * len(JOBS) == 1248, 'Expected 624 ordered pairs')
    data = []
    for index, row in enumerate(rows):
        pair, side = divmod(index, 2)
        job = JOBS[pair]
        task = job['key']
        case = C[task]
        error = f'Invalid measurement at pair {pair + 1}, position {side + 1}'
        require((int(row['pair']), row['task'], int(row['rep']), row['provider']) ==
                (pair + 1, task, job['rep'], job['order'][side]), error)
        item = Call(task, case['g'], job['window'], job['rep'], row['provider'],
                    float(row['ms']), float(row['ttft_ms']) if row['ttft_ms'] else None,
                    row['result'], int(row['input']), int(row['cached']), int(row['output']))
        require(0 <= item.ms <= 60000 and 0 <= item.cached <= item.tokens_in
                and 0 <= item.tokens_out <= job['limit'], error)
        require((item.first is None) == (item.result == 'empty'), error)
        require(item.first is None or 0 <= item.first <= item.ms, error)
        if item.group == 'blind':
            allowed = {'unscored'}
        elif item.group == 'anchor':
            allowed = {'ok', 'mismatch', 'invalid_json', 'value_or_schema'}
        else:
            allowed = {'ok', 'cap', 'empty'}
            allowed.update({'invalid_json', 'value_or_schema'} if case['kind'] == 'json'
                           else {'mismatch'})
        require(item.result in allowed, error)
        require(item.result != 'cap' or item.tokens_out == job['limit'], error)
        data.append(item)
    return data


def ballot(rows):
    pending = {i for i, job in enumerate(JOBS, 1) if C[job['key']]['g'] == 'blind'}
    require(len(rows) == len(pending) == 24, 'Expected 24 votes per judge')
    votes = []
    for n, row in enumerate(rows, 1):
        pair = int(row['pair'])
        require(int(row['ballot']) == n and pair in pending, f'Invalid pair at ballot {n}')
        pending.remove(pair)
        a = row['A']
        require(a in ('V', 'F') and row['identical'] in ('0', '1'), 'Invalid ballot metadata')
        lookup = {'A': a, 'B': 'F' if a == 'V' else 'V', 'H': 'H', 'X': 'X'}
        require(all(row[j] in lookup for j in JUDGES), 'Invalid vote')
        task = JOBS[pair - 1]['key']
        style = STYLES[(int(task[-2:]) - 1) // 3]
        votes.append(dict(style=style, identical=int(row['identical']), A=a,
                          **{j: lookup[row[j]] for j in JUDGES}))
    return votes


def bootstrap(data, deadline=60000, omit=None):
    """V minus F, percentage points. Sample whole paired tasks within group."""
    groups = {}
    for r in data:
        if r.group in GROUPS and r.task != omit:
            tasks = groups.setdefault(r.group, Counter())
            tasks[r.task] += (1 if r.provider == 'V' else -1) * r.passed(deadline)
    buckets = [list(tasks.values()) for tasks in groups.values()]
    total = 4 * sum(map(len, buckets))
    rng = random.Random(20261222)
    values = sorted(sum(sum(rng.choices(b, k=len(b))) for b in buckets)
                    for _ in range(10000))
    return tuple(v * 100 / total for v in (sum(map(sum, buckets)), values[249], values[9749]))


def latency(data):
    times = sorted(r.ms for r in data if r.result not in ('cap', 'empty'))
    return len(times), statistics.median(times), times[math.ceil(.95 * len(times)) - 1]


def summary(data, provider):
    selected = [r for r in data if r.provider == provider]
    scored = [r for r in selected if r.group in GROUPS]
    anchors = [r for r in selected if r.group == 'anchor']
    first = [r for r in scored if r.rep == 1]
    empty = [r for r in scored if r.result == 'empty']
    late = [r for r in scored if r.passed() and r.ms > 2000]
    structured = [r for r in scored if C[r.task]['kind'] == 'json']
    def price(rows, cache=True):
        return sum(r.charge(cache) for r in rows) / 1e8
    def score(rows):
        return sum(r.passed() for r in rows), len(rows)
    return {
        'deadlines (1/2/5/10/60s) of 480': tuple(sum(r.passed(s * 1000) for r in scored)
                                                  for s in (1, 2, 5, 10, 60)),
        'within 2s by block of 240': tuple(sum(r.passed(2000) for r in scored if r.block == b)
                                           for b in (1, 2)),
        'late successes / first visible after 2s': (len(late), sum(r.first > 2000 for r in late)),
        'scored latency (n, median, p95 ms)': latency(scored),
        'anchor latency (n, median, p95 ms)': latency(anchors),
        'groups (correct, total)': {g: score([r for r in scored if r.group == g]) for g in GROUPS},
        'policy (THIEU vs other)': tuple(score([r for r in scored if r.group == 'policy'
                                               and (C[r.task]['want'] == 'THIEU') == missing])
                                          for missing in (True, False)),
        'policy within 2s': sum(r.passed(2000) for r in scored if r.group == 'policy'),
        'JSON (parseable, correct, total)': (sum(r.result in ('ok', 'value_or_schema') for r in structured),
                                             *score(structured)),
        'empty by group': dict(Counter(r.group for r in empty)),
        'reported output tokens on empty streams': sum(r.tokens_out for r in empty),
        'capped by group': dict(Counter(r.group for r in scored if r.result == 'cap')),
        'input, cached first pass, cached all': (sum(r.tokens_in for r in scored),
                                                sum(r.cached for r in first), sum(r.cached for r in scored)),
        'cached long': sum(r.cached for r in scored if r.group == 'long'),
        'VND (first, all scored, scored repriced without cache)':
            (price(first), price(scored), price(scored, False)),
    }


def main():
    verify_design()
    data = calls(read_csv(ROOT / 'measurements.csv', FIELDS))
    votes = ballot(read_csv(ROOT / 'votes.csv', VOTE_FIELDS))
    print('624 pairs: V = VAI-1.3, F = DeepSeek on FPT. Costs are estimates.')
    for p in 'VF':
        print('\n' + p)
        for key, value in summary(data, p).items():
            print(key, value)
    print('\nPaired V minus F (points; estimate, 95% bootstrap endpoints)')
    for name, options in [('overall', {}), ('within 2s', {'deadline': 2000}),
                          ('excluding calc06', {'omit': 'calc06'})]:
        print(name, *(f'{x:.4f}' for x in bootstrap(data, **options)))
    print('\nBlind choices (V, F, tie, neither); names in column A:', dict(Counter(r['A'] for r in votes)))
    for style in ('all', *STYLES):
        subset = [r for r in votes if style == 'all' or r['style'] == style]
        for judge in JUDGES:
            counts = Counter(r[judge] for r in subset)
            print(style, judge, tuple(counts[p] for p in 'VFHX'))
    print('Agreement:', sum(r['opus'] == r['neon'] for r in votes), '/', len(votes))
    print('Identical pairs:', sum(r['identical'] for r in votes))


if __name__ == '__main__':
    main()
