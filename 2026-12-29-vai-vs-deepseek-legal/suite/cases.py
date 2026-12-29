"""Recreate the 264 legal variants and their order, with or without PDFs."""
import random
from pathlib import Path

SYSTEM = 'Đánh giá mệnh đề ở câu cuối hồ sơ, chỉ theo các đoạn trích đã cho, không tự thêm dữ kiện hay dùng nguồn khác. D = đúng, S = sai, H = cần hỏi rõ thêm một trường để phân biệt (kể cả trường đã có thông tin một phần), X = thiếu quy tắc trong tài liệu. Ô ? là chưa biết, không đồng nghĩa với không có. Bỏ qua ô trống không ảnh hưởng. Chỉ trả một đối tượng JSON: k là một trong các chuỗi D,S,H,X; nguon là số nguyên mã đoạn trực tiếp quyết định (H cũng phải ghi mã đoạn cho thấy vì sao cần hỏi trường đó; X ghi 0); hoi là chuỗi A,B hoặc C chỉ trường cần hỏi khi H, còn lại là chuỗi rỗng. Không giải thích.'
LAWS = {'G': '36/2024/QH15', 'T': '36/2024/QH15', 'H': '60/2014/QH13', 'K': '02/2011/QH13'}
REPLACEMENTS = {'G0': ('361:1029-1033', '57.5'), 'T0': ('360:555-559', '19'),
                'H0': ('600:220-222', '13'), 'K0': ('020:191-193', '10 (đoạn cuối)')}


def excerpt(lines, location, ref):
    file, ranges = location.split(':')
    quotes = []
    for bounds in ranges.split(','):
        start, stop = map(int, bounds.split('-'))
        quotes.append(' '.join(x for x in lines[file][start-1:stop] if not x.startswith('Page ')))
    return 'Điều/khoản/điểm ' + ref + ': ' + ' […] '.join(quotes)


def schedule(lines=None):
    rng = random.Random(28122026)
    data = Path(__file__).with_name('cases.psv').read_text(encoding='utf-8')
    rows = dict(line.split('|', 1) for line in data.splitlines() if not line.startswith('#'))
    labels = dict(zip(rows, rng.sample(range(11, 98), len(rows))))
    docs = {}
    for name, (location, ref) in REPLACEMENTS.items():
        labels[name] = rng.choice(sorted(set(range(11, 98)) - set(labels.values())))
        if lines:
            docs[name] = excerpt(lines, location, ref)
    blocks = []
    for group, law in LAWS.items():
        families = [f for f in rows if f.startswith(group)]
        rng.shuffle(families)
        targets = list('ABCABC')
        rng.shuffle(targets)
        variants = {}
        for f, target in zip(families, targets):
            location, ref, claim, field, yes, no, extras, _, partial = rows[f].split('|')
            if lines:
                docs[f] = excerpt(lines, location, ref)
            date = '20/09/2025' if group in 'GT' else '20/06/2019'
            if f == 'K6':
                date = '05/07/2012'
            for variant, value in zip('DSH', (yes, no, partial)):
                other = iter(extras.split(';'))
                fields = [f'{key}. ' + (f'{field}: {value}' if key == target else next(other))
                          for key in 'ABC']
                header = f'Ngày xét: {date}. Việt Nam, dân sự, trong nước, không yếu tố nước ngoài.'
                variants[f, variant] = '\n'.join([header, *fields, claim])
        for arm in ('pack', 'focus', 'reverse', 'absent'):
            block = []
            for f, target in zip(families, targets):
                ids = {'pack': families, 'reverse': families[::-1], 'focus': [f],
                       'absent': [group+'0' if g == f else g for g in families]}[arm]
                if lines:
                    passages = '\n'.join(f'[{labels[g]}] {docs[g]}' for g in ids)
                    head = (f'Luật số {law} (bản ban hành, trích phục vụ bài đọc; […] ngăn các phần rời).\n'
                            + passages + '\n--- HẾT TÀI LIỆU ---\n')
                for v in ('DS' if arm == 'absent' else 'DSH'):
                    expected = dict(k='X' if arm == 'absent' else v,
                                    nguon=0 if arm == 'absent' else labels[f],
                                    hoi=target if v == 'H' else '')
                    job = dict(arm=arm, item=f, variant=v, expected=expected)
                    if lines:
                        job['messages'] = [dict(role='system', content=SYSTEM),
                                           dict(role='user', content=head + variants[f, v])]
                    block.append(job)
            rng.shuffle(block)
            blocks.append(block)
    rng.shuffle(blocks)
    return [dict(job, first='VF'[(b+i) % 2]) for b, block in enumerate(blocks)
            for i, job in enumerate(block)]
