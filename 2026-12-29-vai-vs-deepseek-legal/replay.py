"""Replay sanitized paired labels, not the original response text. Python 3.9+."""
import csv
import hashlib
import json
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from suite import cases, exam

ROOT = Path(__file__).resolve().parent
CSV = 'def47108993ef16fbf35a54e7823c11e3ac0ee61f690e6a20fce332e9b132f67'
FIELDS = 'pair arm item variant provider result source_ok field_ok input cached output'.split()
# Hundredths of a dong per million tokens: regular input, cached input, output.
PRICES = {'V': (180000, 40000, 355000), 'F': (732200, 7845, 3138000)}


def schedule():
    pilots = [dict(arm='pilot', item=f'P{i}', variant='', first=first)
              for i, first in enumerate('VFFV', 1)]
    return pilots + cases.schedule() + exam.schedule()


def validate(rows):
    jobs = schedule()
    if len(rows) != 2 * len(jobs) or len(jobs) != 566:
        raise ValueError('Missing or extra observations')
    for j, job in enumerate(jobs):
        order = 'VF' if job['first'] == 'V' else 'FV'
        for offset, provider in enumerate(order):
            r = rows[2*j + offset]
            if (r['provider'] != provider or r['pair'] != str(max(0, j-3))
                    or any(r[k] != job[k] for k in ('arm', 'item', 'variant'))):
                raise ValueError(f'Unexpected pair or order at CSV record {2*j + offset + 1}')
            label = r['result']
            flags = (r['source_ok'], r['field_ok'])
            if job['variant'] and label in list('DSHX'):
                if any(x not in ('0', '1') for x in flags):
                    raise ValueError('Missing match flag')
            else:
                allowed = ('pilot',) if j < 4 else ('format', 'empty', 'timeout')
                if j >= 4 and not job['variant']:
                    allowed += ('ok', 'wrong')
                if flags != ('', '') or label not in allowed:
                    raise ValueError('Invalid result')
            usage = [r[k] for k in ('input', 'cached', 'output')]
            if label == 'timeout':
                if usage != ['', '', '']:
                    raise ValueError('Unexpected usage on timeout')
            else:
                inp, cached, out = map(int, usage)
                if not (0 <= cached <= inp and inp > 0 and 0 < out <= 128):
                    raise ValueError('Invalid token counts')


def load():
    raw = (ROOT / 'measurements.csv').read_bytes().replace(b'\r\n', b'\n')
    if hashlib.sha256(raw).hexdigest() != CSV:
        raise ValueError('CSV snapshot mismatch')
    reader = csv.DictReader(raw.decode('ascii').splitlines())
    if reader.fieldnames != FIELDS:
        raise ValueError('Unexpected header')
    rows = list(reader)
    validate(rows)
    return rows


def legal(rows, arm):
    matrix = defaultdict(Counter)
    sets = defaultdict(list)
    for r in rows:
        if r['arm'] != arm:
            continue
        gold = 'X' if arm == 'absent' else r['variant']
        actual = r['result']
        matrix[gold][actual] += 1
        sets[r['item']].append((actual, gold == actual, r['field_ok'] == '1', r['source_ok'] == '1'))
    all_rows = [v for group in sets.values() for v in group]
    complete = [name for name, group in sets.items() if all(d and h and s for _, d, h, s in group)]
    return dict(n=len(all_rows), matrix=dict(matrix), families=len(sets), full=len(complete),
                full_ids=sorted(complete), decisions=sum(d for _, d, _, _ in all_rows),
                strict=sum(d and h and s for _, d, h, s in all_rows),
                decision_sets=sum(all(d for _, d, _, _ in group) for group in sets.values()),
                all_D=sum(all(label == 'D' for label, *_ in group) for group in sets.values()),
                asked_correctly=sum(label == 'H' and d and h for label, d, h, _ in all_rows),
                unnecessary_asks=sum(matrix.get(k, {}).get('H', 0) for k in 'DS'))


def driving(rows):
    grades = {(r['arm'], int(r['item'])): r['result'] for r in rows if r['item'].isdigit()}
    report = {}
    for arm in ('closed', 'open', 'rotate'):
        ids = {i for a, i in grades if a == arm}
        groups = {arm: ids, arm + '_critical': ids & exam.CRITICAL}
        if arm == 'open':
            groups['direct'] = ids - exam.PARTIAL
        for group, items in groups.items():
            current = {i for i in items if grades[arm, i] == 'ok'}
            baseline = {i for i in items if grades['closed', i] == 'ok'}
            report[group] = dict(n=len(items), results=Counter(grades[arm, i] for i in items),
                                 closed_ok=len(baseline), gained=len(current-baseline),
                                 lost=len(baseline-current))
    return report


def usage(rows, provider):
    a, c, b = PRICES[provider]
    known = [r for r in rows if r['input']]
    inp, hits, out = (sum(int(r[k]) for r in known) for k in ('input', 'cached', 'output'))
    undiscounted = inp*a + out*b
    return dict(n=len(rows), metered=len(known), input=inp, cached=hits, output=out,
                cache_pct_known=round(100*hits/inp, 2) if inp else None,
                vnd_known=str(Decimal(undiscounted - hits*(a-c))/100000000),
                vnd_regular_known=str(Decimal(undiscounted)/100000000))


def summarize(rows):
    report = {}
    for provider in 'VF':
        all_rows = [r for r in rows if r['provider'] == provider]
        main = [r for r in all_rows if r['arm'] != 'pilot']
        groups = {'main': main, 'main_plus_pilots': all_rows}
        for name in ('pilot', 'pack', 'open'):
            groups[name] = [r for r in all_rows if r['arm'] == name]
        report[provider] = dict(
            legal={arm: legal(main, arm) for arm in ('pack', 'focus', 'reverse', 'absent')},
            driving=driving(main),
            usage={name: usage(group, provider) for name, group in groups.items()})
    v, f = (set(report[p]['legal']['pack']['full_ids']) for p in 'VF')
    report['paired_pack'] = dict(both=len(v & f), V_only=len(v-f), F_only=len(f-v),
                                 neither=24-len(v | f))
    pairs = defaultdict(Counter)
    for left, right in zip(rows[::2], rows[1::2]):
        if not left['item'].isdigit():
            continue
        correct = [r['provider'] for r in (left, right) if r['result'] == 'ok']
        tag = {0: 'neither', 2: 'both'}.get(len(correct)) or correct[0] + '_only'
        pairs[left['arm']][tag] += 1
    report['paired_driving'] = dict(pairs)
    return report


if __name__ == '__main__':
    print(json.dumps(summarize(load()), sort_keys=True, indent=2))
