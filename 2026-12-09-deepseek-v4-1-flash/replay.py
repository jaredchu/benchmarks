"""Recompute the December 2026 article tables. Local CSV only."""
import csv
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from itertools import product
from math import ceil
from pathlib import Path
from statistics import median

from benchmark import CASES, RATES

DATA = Path(__file__).with_name('measurements.csv')
FIELDS = 'environment round case provider first_ms complete_ms input_tokens cached_input_tokens output_tokens'.split()
ENVIRONMENTS = ('vn-fpt', 'sg-vpn', 'sin-worker')
PRICES = {'deepseek': 'deepseek_off_peak', 'fpt': 'VN:DeepSeek-V4.1-Flash'}


def load(path):
    records = {}
    with path.open(encoding='utf-8', newline='') as src:
        reader = csv.reader(src)
        if next(reader, None) != FIELDS:
            raise ValueError('Unexpected header')
        for env, rnd, case, api, first, end, inputs, cached, outputs in reader:
            key = (env, int(rnd), case, api)
            if key in records:
                raise ValueError(f'Duplicate attempt: {key}')
            a, b = Decimal(first), Decimal(end)
            i, h, o = int(inputs), int(cached), int(outputs)
            if not (a.is_finite() and b.is_finite() and 0 < a <= b and 0 <= h <= i and 0 <= o <= 128):
                raise ValueError(f'Bad timing or token count: {key}')
            records[key] = (a, b, i, h, o)
    expected = set(product(ENVIRONMENTS, range(1, 11), [c.name for c in CASES], PRICES))
    if records.keys() != expected:
        raise ValueError('Expected each of 360 scheduled measurements exactly once')
    return records


def timing(values):
    ordered = sorted(values)
    stats = median(ordered), ordered[ceil(.95 * len(ordered)) - 1]
    return tuple(int(x.quantize(Decimal('1'), rounding=ROUND_HALF_UP)) for x in stats)


def compute(records):
    table, wins, costs = {}, {}, Counter()
    for env in ENVIRONMENTS:
        ids = [(env, rnd, case.name) for rnd in range(1, 11) for case in CASES]
        for api, snapshot in PRICES.items():
            samples = [records[key + (api,)] for key in ids]
            table[env, api] = timing(x[0] for x in samples) + timing(x[1] for x in samples)
            miss, hit, out = map(lambda n: Decimal(str(n)), RATES[snapshot])
            for _, _, i, h, o in samples:
                costs[api] += ((i - h) * miss + h * hit + o * out) / 1_000_000
        wins[env] = tuple(sum(records[k + ('fpt',)][j] < records[k + ('deepseek',)][j]
                              for k in ids) for j in (0, 1))
    return table, wins, costs


if __name__ == '__main__':
    table, wins, costs = compute(load(DATA))
    print('Environment | API | first p50 / p95 (ms) | complete p50 / p95 (ms)')
    for (env, api), (a, b, c, d) in table.items():
        print(f'{env} | {api} | {a} / {b} | {c} / {d}')
    for env, (a, b) in wins.items():
        print(f'FPT earlier in {env}: first {a}/60, complete {b}/60')
    for api, cost in costs.items():
        print(f'{api} estimated USD for 180 calls: {cost:.7f}')
