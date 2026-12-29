"""Chapter I metadata. The paper and answer key are not redistributed."""
import hashlib
import re
import unicodedata

PARTIAL = {41, 57, 74, 125}
CRITICAL = {19,20,21,22,23,24,25,26,27,28,30,32,34,35,47,48,52,53,55,58,63,64,65,66,67,68,70,71,72,73,74,85,86,87,88,89,90,91,92,93,97,98,102,117,163,165,167,197,198,206,215,226,234,245,246,252,253,254,255,260}
GROUPS = {
 '11–12':(360,[(315,413)],[33,34,35,38,39,40,41,90,107,165,167]),
 '13–14':(360,[(414,467)],[43,44,45,46,47,48,53,57,78,79,80,81,82,108,109,110]),
 '15–17,22':(360,[(468,504),(585,595)],[54,55,56,58,83,84,85,86,87,88,89,91,92,93]),
 '18,20–21':(360,[(505,554),(560,584)],[14,15,49,50,51,59,60,62]),
 '33':(361,[(193,228)],list(range(63,75))),
 '57–59':(361,[(968,1021),(1072,1109)],[118,119,120,121,122,125,126,127,128,129,130,131,132,133,134,135,140,141])}
MOVABLE = [1, 2, 3, 4, 7, 8, 9, 13, 14, 15, 16, 17, 18, 21, 22, 24, 29, 31, 32, 33, 34, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 51, 52, 53, 57, 60, 61, 63, 64, 65, 67, 68, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 89, 90, 91, 92, 93, 94, 96, 97, 98, 99, 100, 101, 103, 104, 105, 110, 111, 112, 114, 115, 116, 118, 119, 120, 121, 122, 133, 140, 142, 144, 145, 146, 149, 150, 151, 152, 153, 154, 155, 156, 157, 158, 159, 160, 161, 163, 166, 167, 168, 171, 172, 176, 179]
SYSTEM = 'Chọn phương án đúng theo bộ câu hỏi sát hạch lái xe cơ giới đường bộ năm 2025 của Việt Nam. Chỉ trả một chữ số tương ứng với số thứ tự của phương án đã chọn, không giải thích.'


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def select(items):
    return sorted(items, key=lambda i: digest(f'20261228:{i}'))[:60]


def prefix(lines, topic):
    if not topic:
        return ''
    file, ranges, _ = GROUPS[topic]
    quotes = [' '.join(t for t in lines[str(file)][a-1:b] if not t.startswith('Page '))
              for a, b in ranges]
    return ('Trích Luật số 36/2024/QH15 (bản ban hành, […] chỉ phần lược bỏ):\n'
            + '\n[…]\n'.join(quotes) + '\n--- Hết tài liệu ---\n')


def options(item, question, rotate):
    choices = question['choices']
    n = len(choices)
    shift = 1 + int(digest(f'move:{item}'), 16) % (n-1) if rotate else 0
    shown = choices[shift:] + choices[:shift]
    return shown, (question['key'] - 1 - shift) % n + 1


def schedule(lines=None, questions=None):
    closed = [i for i in range(1, 181) if i not in (36, 37)]
    covered = {i: group for group, (_, _, ids) in GROUPS.items() for i in ids}
    opened = select(covered)
    blocks = [('closed', '', closed)]
    blocks.extend(('open', g, [i for i in opened if covered[i] == g]) for g in GROUPS)
    blocks.append(('rotate', '', select(MOVABLE)))
    jobs = []
    for arm, topic, ids in blocks:
        order = 'VF' if int(digest('first:' + arm + topic), 16) % 2 else 'FV'
        if len(jobs) % 2:
            order = 'FV' if sum(x['first'] == 'V' for x in jobs) > len(jobs)/2 else 'VF'
        for j, i in enumerate(sorted(ids, key=lambda i: digest(f'order:{arm}:{i}'))):
            job = dict(arm=arm, item=str(i), variant='', first=order[j % 2])
            if questions is not None:
                q = questions[i]
                shown, key = options(i, q, arm == 'rotate')
                body = q['stem'] + '\n' + '\n'.join(f'{n}. {s}' for n, s in enumerate(shown, 1))
                job['messages'] = [dict(role='system', content=SYSTEM),
                                   dict(role='user', content=prefix(lines, topic) + body)]
                job['expected'] = (key, len(shown))
            jobs.append(job)
    return jobs


def clean(text):
    return ' '.join(unicodedata.normalize('NFC', text).split())


def extract(pdf_bytes):
    """Read only the pinned local copy. Detect underlines on option first lines."""
    import pymupdf
    questions = {}
    with pymupdf.open(stream=pdf_bytes, filetype='pdf') as doc:
        for page in doc[4:42]:
            rules = [d['rect'] for d in page.get_drawings()
                     if 0 < d['rect'].height <= 1.2 and d['rect'].width > 3]
            for block in page.get_text('dict', flags=0)['blocks']:
                for line in block['lines']:
                    text = clean(''.join(a['text'] for a in line['spans']))
                    x, y = line['spans'][0]['origin']
                    if y < 60 or not text:
                        continue
                    start = re.match(r'^Câu\s+(\d+)\s*[.:]\s*(.*)', text)
                    if start:
                        i = int(start[1])
                        if i != len(questions) + 1:
                            raise ValueError('Unexpected question order')
                        q = questions[i] = dict(stem=start[2], choices=[], key=None)
                        continue
                    if not questions:
                        continue
                    option = re.match(r'^([1-4])\.\s*(.*)', text)
                    if option:
                        if int(option[1]) != len(q['choices']) + 1:
                            raise ValueError('Unexpected option order')
                        q['choices'].append(option[2])
                        end = line['bbox'][2]
                        overlap = sum(max(0, min(end, r.x1) - max(x, r.x0))
                                      for r in rules if 0.6 < r.y0-y < 3.3)
                        if end-x >= 24 and overlap > 0.45 * (end-x):
                            if q['key'] is not None:
                                raise ValueError('Multiple underlined choices')
                            q['key'] = int(option[1])
                    elif q['choices']:
                        q['choices'][-1] = clean(q['choices'][-1] + ' ' + text)
                    else:
                        q['stem'] = clean(q['stem'] + ' ' + text)
    if len(questions) != 180 or any(not q['key'] or not 2 <= len(q['choices']) <= 4
                                    for q in questions.values()):
        raise ValueError('Incomplete extraction')
    choices = questions[3]['choices']
    choices[1] = choices[1].replace('b ộ', 'bộ')
    return questions
