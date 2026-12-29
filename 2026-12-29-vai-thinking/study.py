"""Rebuild individual request bodies and classify visible answers. No transport."""
import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / '2026-12-29-vai-vs-deepseek-legal'
sys.path.insert(0, str(BASE))
try:
    from suite import cases, scoring
finally:
    sys.path.pop(0)

EXTRA = ('Thêm trường ly_do, là chuỗi nêu ngắn gọn căn cứ cho kết luận trong một câu. '
         'Viết ly_do trước k.')
MODELS = {'V': ('VAI-1.3', 'enable_thinking'), 'F': ('VN:DeepSeek-V4.1-Flash', 'thinking')}


def questions(lines=None):
    return {(j['item'], j['variant'], j['arm']): j for j in cases.schedule(lines)
            if j['arm'] in ('pack', 'absent')}


def request(job, provider, mode):
    if mode not in tuple('ABCD'):
        raise ValueError(mode)
    model, flag = MODELS[provider]
    messages = [m.copy() for m in job['messages']]
    if mode in 'CD':
        messages[0]['content'] = cases.SYSTEM.removesuffix('Không giải thích.') + EXTRA
    return dict(model=model, messages=messages, temperature=0, max_tokens=2048,
                stream=True, stream_options={'include_usage': True},
                chat_template_kwargs={flag: mode in 'BD'})


def classify(text, expected, mode):
    """Return the four CSV labels for an otherwise completed response."""
    first = ''
    if mode in 'CD':
        first = 0
        try:
            obj = json.loads(text, object_pairs_hook=scoring.unique) if len(text) <= 4096 else None
            if isinstance(obj, dict):
                keys = list(obj)
                reason = obj.pop('ly_do', None)
                first = int(bool(isinstance(reason, str) and reason.strip() and 'k' in keys
                                 and keys.index('ly_do') < keys.index('k')))
                text = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
        except (ValueError, RecursionError):
            pass
    return (*scoring.grade(text, expected), first)
