"""Generate a local, self-contained Vietnamese viewer after verification."""
import json
import runpy


def label(m):
    text = m.get('result', m.get('decision'))
    if m.get('source_ok'):
        for key, title in [('source_ok', 'nguồn'), ('field_ok', 'trường hỏi')]:
            text += f' · {title} ' + ('khớp' if m[key] == '1' else 'không khớp')
    return text


def render(root, kits, records):
    vi, law, thinking = kits
    cases = runpy.run_path(str(root / vi / 'suite/cases.py'))['C']
    schedule = runpy.run_path(str(root / law / 'suite/cases.py'))['schedule']
    # Empty passage lists: show only the synthetic case, never the documents.
    jobs = schedule({x: [] for x in ('020', '360', '361', '600')})
    legal = {(z['item'], z['variant'], z['arm']): z for z in jobs}
    keys = {vi: ('task', 'rep'), law: ('item', 'variant', 'arm'),
            thinking: ('case', 'variant', 'group', 'mode', 'pass')}
    data = []
    for name, (_, slug) in kits.items():
        rows = []
        titles = ['Đề', 'lần'] if name == vi else ['Mã', 'biến thể', 'nhóm', 'chế độ', 'lượt']
        for _, pair, vote in records(name):
            m = pair['V'][0]
            meta = ' · '.join(t + ' ' + m[k] for t, k in zip(titles, keys[name]) if m[k])
            row = dict(meta=meta, flags=[])
            for p, (measurement, answer, finish) in pair.items():
                row[p] = dict(answer=answer, finish=finish, label=label(measurement))
                row['flags'].append(finish)
                if not answer:
                    row['flags'].append('blank')
            if name == vi:
                row['prompt' if vote else 'task'] = '\n'.join(cases[m['task']]['turns'])
                if vote:
                    row['vote'] = vote
                    row['flags'].append('blind')
            elif m['variant']:
                job = legal[tuple(m[k] for k in keys[name][:3])]
                row['task'] = job['messages'][1]['content'].split('--- HẾT TÀI LIỆU ---\n')[1]
                row['key'] = job['expected']['k']
            rows.append(row)
        data.append(dict(dir=name, slug=slug, rows=rows))
    body = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
    template = (root / 'viewer.template').read_text('utf8')
    path = root / 'answers.html'
    html = template.replace('DATA_HERE', body).encode('utf8')
    try:
        with path.open('xb') as f:
            f.write(html)
    except FileExistsError:
        if path.is_symlink() or not path.is_file() or path.read_bytes() != html:
            raise SystemExit('answers.html already exists and differs. Move it aside to regenerate.')
        print('Existing answers.html matches all three datasets.')
    print('Open', path)
