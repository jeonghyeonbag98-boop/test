"""Extract the numbered entries of the 핵심 요약 PDF into JSON.
usage: python3 -I sumextract.py <pdf> <out.json> <img_dir>
entry: {n, s(subject 1-3), t(title), b:[{k:'h'|'li'|'p'|'img', s|src}]}
"""
import json, os, re, sys
import pymupdf

PDF, OUT, IMG = sys.argv[1:4]
KEY = {'A': 'Alt', 'J': 'Enter', 'E': 'Esc', 'C': 'Ctrl', 'V': 'Shift', 'F': 'Tab',
       'u': 'PgUp', 'd': 'PgDn', '9': 'F9', '2': 'F2', 'b': '↓'}
GREEN = 0x0bb14b
FIGS = {14: 'sum_chart.webp', 15: 'sum_pivot.webp'}   # page -> figure worth keeping
doc = pymupdf.open(PDF)
os.makedirs(IMG, exist_ok=True)

def clean(t):
    t = t.replace('\x07', '').replace(' ', ' ').replace(' ', ' ').replace(' ', ' ').replace('\n', '')
    return t

items, cur = [], None
subject = 0
for pi, pg in enumerate(doc):
    W = pg.rect.width
    spans = []
    for b in pg.get_text('dict')['blocks']:
        if b['type']:
            x0, y0, x1, y1 = b['bbox']
            spans.append({'img': True, 'bbox': b['bbox'], 'x': x0, 'y': y0})
            continue
        for l in b['lines']:
            for s in l['spans']:
                if s['text'].strip() or s['text'] == ' ':
                    spans.append(dict(s, x=s['bbox'][0], y=s['bbox'][1]))
    # subject banners
    for s in spans:
        if not s.get('img') and s['font'].startswith('S-CoreDream-8Heavy') and s['y'] < 130:
            subject += 1
    col = lambda s: 0 if s['x'] < W / 2 - 10 else 1
    body = [s for s in spans if s['y'] > 70 and s['y'] < 795]
    # cluster into lines (key glyphs sit ~1pt off the text baseline), then order by x
    body.sort(key=lambda s: (col(s), s['y']))
    line_y, last = {}, None
    for s in body:
        if last is not None and col(last) == col(s) and s['y'] - line_y[id(last)] < 4:
            line_y[id(s)] = line_y[id(last)]
        else:
            line_y[id(s)] = s['y']
        last = s
    body.sort(key=lambda s: (col(s), line_y[id(s)], s['x']))
    heads = [s for s in body if not s.get('img') and s['font'].startswith('DIN-Bold') and abs(s['size'] - 20.1) < .6]
    for s in body:
        if s.get('img'):
            if pi + 1 in FIGS and (s['bbox'][2] - s['bbox'][0]) > 150 and cur:
                r = pymupdf.Rect(s['bbox'])
                pix = pg.get_pixmap(clip=pymupdf.Rect(r.x0 - 4, r.y0 - 22, r.x1 + 4, r.y1 + 4), dpi=170)
                pix.save(os.path.join(IMG, FIGS[pi + 1].replace('.webp', '.png')))
                cur['b'].append({'k': 'img', 'src': 'img/' + FIGS[pi + 1]})
            elif cur and (s['bbox'][2] - s['bbox'][0]) < 20:          # start-button icon inside text
                cur['_buf'].append(('⊞', False, s['x'], s['y']))
            continue
        if s in heads:
            title = [t for t in body if not t.get('img') and t['font'].startswith('S-CoreDream-7Extra')
                     and abs(t['y'] - s['y']) < 12 and 0 < t['x'] - s['x'] < 90]
            cur = {'n': s['text'].strip(), 's': subject, 't': re.sub(r'\s+', ' ', ' '.join(clean(x['text']) for x in title)).strip(),
                   'b': [], '_buf': []}
            items.append(cur)
            continue
        if cur is None: continue
        f = s['font']
        if f.startswith(('S-CoreDream-7Extra', 'DIN-Bold')) or (f.startswith('YDVYGOStd15') and s['size'] < 9) or s['size'] < 8:
            continue                                                   # titles, badges, page numbers
        txt = s['text']
        if f.startswith('DSKeybord'):
            txt = ''.join('[%s]' % KEY.get(c, c) for c in txt.strip())
        bold = f.startswith('YDVYGOStd') and not f.startswith('YDVYGOStd13') and re.search(r'[0-9A-Za-z가-힣]', txt)
        if s['text'].strip() == '•' and s['color'] == GREEN:
            cur['_buf'].append(('\0LI', False, s['x'], s['y'])); continue
        if f.startswith('YDVYGOStd13') and s['color'] == GREEN:
            cur['_buf'].append(('\0H' + clean(txt), False, s['x'], s['y'])); continue
        cur['_buf'].append((clean(txt), bold, s['x'], s['y']))

def finish(it):
    blocks, cur = [], None
    for txt, bold, x, y in it.pop('_buf'):
        if txt.startswith('\0H'):
            blocks.append({'k': 'h', 's': txt[2:].strip()}); cur = None; continue
        if txt == '\0LI':
            cur = {'k': 'li', 's': ''}; blocks.append(cur); continue
        if cur is None:
            cur = {'k': 'p', 's': ''}; blocks.append(cur)
        cur['s'] += ('**%s**' % txt.strip() + (' ' if txt.endswith(' ') else '')) if bold and txt.strip() else txt
    for b in blocks:
        if 's' in b:
            s = b['s'].replace('****', '')
            s = re.sub(r'\*\*\s*\*\*', ' ', s)
            s = re.sub(r'\s+', ' ', s).strip()
            s = re.sub(r'\*\*([^*]+?)\s+\*\*', r'**\1** ', s)
            b['s'] = s
    imgs = [b for b in it['b'] if b['k'] == 'img']
    it['b'] = [b for b in blocks if b.get('s')] + imgs
for it in items: finish(it)
json.dump(items, open(OUT, 'w'), ensure_ascii=False, indent=1)
print(len(items), 'entries;', sum(len(i['b']) for i in items), 'blocks; subjects', sorted({i['s'] for i in items}))
