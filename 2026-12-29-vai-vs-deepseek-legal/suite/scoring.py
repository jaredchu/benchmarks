"""Grade visible completions. Transport errors are recorded separately."""
import json


def unique(items):
    if len(dict(items)) != len(items):
        raise ValueError('duplicate JSON key')
    return dict(items)


def grade(answer, expected):
    """Return a categorical label and optional source/field match flags."""
    if not answer.strip():
        return 'empty', '', ''
    if isinstance(expected, tuple):
        key, count = expected
        digit = answer.strip()
        if len(digit) != 1 or digit not in '1234'[:count]:
            return 'format', '', ''
        return ('ok' if int(digit) == key else 'wrong'), '', ''
    try:
        obj = json.loads(answer, object_pairs_hook=unique) if len(answer) <= 4096 else None
    except (ValueError, RecursionError):
        obj = None
    if (not isinstance(obj, dict) or obj.keys() != expected.keys()
            or type(obj['nguon']) is not int or obj['k'] not in list('DSHX')
            or obj['hoi'] not in ('', 'A', 'B', 'C')):
        return 'format', '', ''
    return (obj['k'], int(obj['nguon'] == expected['nguon']),
            int(obj['hoi'] == expected['hoi']))
