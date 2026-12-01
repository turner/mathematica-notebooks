"""Make the site's figures, thumbnails, pages and data from the converter's output.
   Reads $NOTEBOOKS/_recovered (default ~/MathematicNotebooks/_recovered) and never writes there.
   python3 tools/extract.py"""
import os, re, html, json, subprocess, io, shutil
from collections import OrderedDict
from urllib.parse import unquote
import numpy as np
from PIL import Image, ImageChops
R = os.path.join(os.environ.get('NOTEBOOKS', os.path.expanduser('~/MathematicNotebooks')), '_recovered'); P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EXCLUDE = re.compile('(?:' + '|'.join(l.strip() for l in open(f'{P}/exclude.txt') if l.strip() and l[0] != '#') + ')$')
plain = lambda s: html.unescape(re.sub('<[^>]+>', '', s))
one = lambda s: re.sub(r'\s+', ' ', s).strip()
pages = []; used = set()
for d, ds, fs in os.walk(R):
    ds[:] = sorted(x for x in ds if x not in ('_converter', 'thumbs', 'figures'))
    for f in sorted(fs):
        if f.endswith('.html') and not (d == R and f in ('index.html', 'report.html')):
            rel = os.path.relpath(os.path.join(d, f), R)[:-5]
            if not EXCLUDE.search(rel): pages.append(rel)
def slug(rel):
    b = re.sub(r'[^a-z0-9]+', '-', re.sub(r'\.(nb|m|new\.nb)$', '', os.path.basename(rel)).lower()).strip('-') or 'x'; s = b; n = 2
    while s in used: s = f'{b}-{n}'; n += 1
    used.add(s); return s
def code_for(body_before):
    pres = [one(plain(x)) for x in re.findall(r'<pre class="in">(.*?)</pre>', body_before, re.S)]
    if not pres: return ''
    raw = plain(re.findall(r'<pre class="in">(.*?)</pre>', body_before, re.S)[-1])
    st = [one(x) for x in re.split(r';\s*\n', raw) if re.search(r'Plot|Show\[|Graphics', x)]
    c = st[-1] if st else one(raw)
    def trim(c):
        c = re.sub(r',?\s*DisplayFunction\s*(->|:>)\s*\$?\w+', '', c).rstrip('; '); c = re.sub(r'^\w+\s*=\s*(?=\w*Plot)', '', c)
        m = re.search(r',\s*\w+\s*(?:->|→|:>)', c)                     # drop plot options; keep the mathematics
        return c[:m.start()].rstrip() + ']' if m and 'Plot' in c.split('[')[0] else c
    def define(n):
        for p in reversed(pres):
            k = re.search(r'(?<!\w)' + n + r'\s*=\s*(\w*(?:Plot|Graphics|Show)\w*\[[^;]*)', p)
            if k: return k[1]
    def expand(c, depth=0):                                           # Show[a, b, c] -> the plots a, b and c
        m = re.match(r'(?:\w+\s*=\s*)?Show\[(.*)', c)
        if not m or depth > 2: return [trim(c)]
        parts = []
        for n in re.findall(r'(?<![\w$.])[A-Za-z]\w*', re.split(r'\w+\s*(?:->|→|:>)', m[1])[0]):
            d = define(n)
            if d and not d.startswith('Graphics3D'): parts += expand(d, depth + 1)
        return list(OrderedDict.fromkeys(parts)) or [trim(c)]
    cs = expand(c); cs = [x for x in cs if x.startswith(('Plot', 'ListPlot', 'Parametric', 'Polar', 'Implicit', 'Scatter', 'Spherical'))] or cs
    c = '\n'.join(cs)
    since = body_before.split('</figure>')[-1]                         # numbers set since the previous figure
    nums = OrderedDict()
    for x in re.findall(r'<pre class="in">(.*?)</pre>', since, re.S):
        for a in re.split(r';|\n', plain(x)):
            k = re.match(r'^\s*(\w+)\s*=\s*(-?[\d.]+(?:\s*\*?\s*(?:Pi|Degree|π))?|Pi|π)\s*$', a)
            if k and not re.match(r'm\d\d', k[1]): nums[k[1]] = None if k[1] in nums else one(k[2])    # set twice: no single value to show
    pre = ', '.join(f'{k} = {v}' for k, v in [x for x in nums.items() if x[1]][-6:])
    return f'{pre}\n{c}' if pre else c
for x in ('figures', 'thumbs', 'pages'):
    shutil.rmtree(os.path.join(P, 'public', x), ignore_errors=True); os.makedirs(os.path.join(P, 'public', x))     # generated only; an excluded file must not linger
figs, books = [], OrderedDict()
for rel in pages:
    s = open(os.path.join(R, rel + '.html'), errors='replace').read(); sl = slug(rel); d = os.path.dirname(rel)
    main = s[s.index('<main>') + 6:s.index('</main>')]; body = re.sub(r'^.*?<p class="meta">.*?</p>\s*', '', main, count=1, flags=re.S)
    body = re.sub(r'^<ul class="rel">.*?</ul>\s*', '', body, flags=re.S); body = re.sub(r'<details class="iss">.*?</details>', '', body, flags=re.S)
    title = os.path.basename(rel).replace(':', '/'); n = 0
    def rep(m):
        global n
        n += 1; src = os.path.join(R, d, unquote(html.unescape(m[1]))); ext = src.rsplit('.', 1)[1]; fid = f'{sl}-{n:02d}'
        dst = f'{P}/public/figures/{fid}.{ext}'
        if ext == 'svg': shutil.copyfile(src, dst)
        else: bare = Image.open(src).convert('RGB'); bare.info.clear(); bare.save(dst, optimize=True)      # drop Photoshop's embedded data
        b = subprocess.run(['rsvg-convert', '-w', '720', '-b', 'white', src], capture_output=True).stdout if ext == 'svg' else open(src, 'rb').read()
        im = Image.open(io.BytesIO(b)).convert('RGB'); v = np.asarray(im.resize((64, 64), Image.BOX)).astype(float)
        if v.std() >= 1:
            t = im.crop(ImageChops.difference(im, Image.new('RGB', im.size, 'white')).point(lambda q: 255 if q > 12 else 0).getbbox()); t.thumbnail((320, 320), Image.LANCZOS); t.save(f'{P}/public/thumbs/{fid}.png', optimize=True)
            figs.append(dict(id=fid, book=sl, src=f'{fid}.{ext}', w=im.width, h=im.height, code=code_for(body[:m.start()]), v=v, im=im))
        return f'<figure id="f{n:02d}"><img src="../figures/{fid}.{ext}" alt="Figure {n}"></figure>'
    new = re.sub(r'<figure><img loading="lazy" src="([^"]+)"[^>]*>.*?</figure>', rep, body, flags=re.S)
    books[sl] = dict(title=title, text=one(plain(body)).lower()[:20000] + ' ' + title.lower(), figs=n)
    open(f'{P}/public/pages/{sl}.html', 'w').write(f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{html.escape(title)}</title><link rel="icon" href="data:,"><link rel="stylesheet" href="../page.css"></head><body><main>\n<p class="name">{html.escape(title)}</p>\n{new}\n</main><script>addEventListener("keydown",e=>{{if(e.key==="Escape")history.length>1?history.back():location.href="../"}})</script></body></html>')
# identical copies: compare 180px renderings on the non-white area so thin lines count
def sig(f): return np.asarray(f['im'].convert('L').resize((180, 180), Image.BOX)).astype(float)
DISTINCT = {('blinn-mdf-plot-06', 'gaussian-mdf-plot-06')}             # look alike, different formulas
SAME = {'gaussianfun-2-01': 'gaussianfun-01', 'loop-plots-01': 'loop-basis-plots-02', 'disk-3-01': 'disk-01', 'disk-3-02': 'disk-02'}
SAME |= {f'gaussian-mdf-plot-2-{i:02d}': f'gaussian-mdf-plot-{i:02d}' for i in range(1, 7)}    # same plot, stored at another size
reps = []
for f in figs:
    f['s'] = sig(f)
    for g in reps:
        if SAME.get(f['id']) == g['id']: g.setdefault('copies', []).append(f['id']); break
        if (g['id'], f['id']) in DISTINCT: continue
        if abs(f['w']/f['h']/(g['w']/g['h']) - 1) > .02: continue
        ink = max((f['s'] < 245).sum(), (g['s'] < 245).sum(), 1)
        if np.abs(f['s'] - g['s']).sum() / ink < 2.0: g.setdefault('copies', []).append(f['id']); break
    else: reps.append(f)

out = [{k: f[k] for k in ('id', 'book', 'src', 'w', 'h', 'code')} | {'copies': f.get('copies', [])} for f in reps]
shown = {f['book'] for f in out}
for k, b in books.items():
    s = open(f'{P}/public/pages/{k}.html').read()
    also = list(OrderedDict.fromkeys(c.rsplit('-', 1)[0] for f in out if f['book'] == k for c in f['copies'] if c.rsplit('-', 1)[0] != k))
    if also:
        s = s.replace('</main>', '<p class="also">The same figures appear in ' + ', '.join(f'<a href="{c}.html">{html.escape(books[c]["title"])}</a>' for c in also) + '.</p></main>')
        open(f'{P}/public/pages/{k}.html', 'w').write(s)
    if k not in shown:
        m = re.search(r'<pre class="in">(?:<code>)?(.*?)</pre>', s, re.S); b['first'] = next((one(plain(x)) for x in re.findall(r'<pre class="in">(.*?)</pre>', s, re.S) if not re.match(r'\s*(<<|Off\[)', plain(x))), b['title'])[:160]
json.dump(dict(figs=out, books=books), open(f'{P}/src/data.json', 'w'), indent=0)
print(len(pages), 'pages', len(figs), 'non-blank figures', len(reps), 'distinct', len(books) - len(shown), 'search only')
