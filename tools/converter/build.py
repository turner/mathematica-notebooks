#!/usr/bin/env python3
"""Convert every Mathematica notebook in the collection to a static web page.

    python3 build.py            (reads ../.. , writes .. ; originals are only read)
"""
import os, re, sys, html, json, shutil, hashlib, collections, time
from urllib.parse import quote
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.setrecursionlimit(20000)
import wl, boxes, graphics as G
from wl import E, S, Y, head, text
OUT = os.path.dirname(HERE); ROOT = os.path.dirname(OUT)
esc = lambda s: html.escape(s, quote=True)
show = lambda s: s.replace(':', '/')            # the Finder shows ':' in old names as '/'
url = lambda s: quote(s, safe='/')
report = []; pages = []

def highlight(code):
    out, i = '', 0
    for m in re.finditer(r'\(\*.*?\*\)|"(?:[^"\\]|\\.)*"', code, re.S):
        out += esc(code[i:m.start()]) + f'<span class="{"com" if m[0][0] == "(" else "str"}">{esc(m[0])}</span>'; i = m.end()
    return out + esc(code[i:])
def png(src, dst, w):
    G.run(['rsvg-convert', '-w', str(w), '--keep-aspect-ratio', '-b', 'white', src, '-o', dst])

class Page:
    def __init__(self, rel, kind):
        self.rel, self.kind = rel, kind; self.dir = os.path.dirname(rel); self.name = os.path.basename(rel)
        self.body, self.figs, self.issues, self.search = [], [], [], []; self.title = None; self.ncell = 0
        self.out = os.path.join(OUT, rel + '.html'); os.makedirs(os.path.dirname(self.out), exist_ok=True)
        self.up = '../' * (self.dir.count('/') + 1 if self.dir else 0)
    def add(self, s): self.body.append(s)
    def fig(self, draw, note=''):
        n = len(self.figs) + 1; base = f'{self.name}-{n:02d}.svg'; d = os.path.join(OUT, self.dir, 'figures'); os.makedirs(d, exist_ok=True)
        path = os.path.join(d, base)
        try: how = draw(path)
        except Exception as e:
            if os.path.exists(path): os.remove(path)
            msg = str(e) if isinstance(e, G.Unsupported) else f'{type(e).__name__}: {e}'
            self.issues.append(f'figure not drawn: {msg}'); self.add(f'<p class="lost">Figure not recovered: {esc(msg)}</p>'); return False
        self.figs.append((path, how))
        self.add(f'<figure><img loading="lazy" src="figures/{url(base)}" alt="Figure {n}"><figcaption>Figure {n}{" · " + esc(how) if how != "PostScript" else ""}</figcaption></figure>')
        return True
    def image(self, conv, how):
        n = len(self.figs) + 1; base = f'{self.name}-{n:02d}.png'; d = os.path.join(OUT, self.dir, 'figures'); os.makedirs(d, exist_ok=True)
        path = os.path.join(d, base); conv(path); self.figs.append((path, how))
        self.add(f'<figure><img loading="lazy" src="figures/{url(base)}" alt="Figure {n}"><figcaption>Figure {n} · {esc(how)}</figcaption></figure>')

def find_graphics(x):
    if isinstance(x, E):
        if x.head in ('GraphicsBox', 'Graphics3DBox'): yield x; return
        for a in x.args: yield from find_graphics(a)
def bitmap_fig(p, gd, why):
    from PIL import Image
    img = G.bitmap(gd); p.image(lambda f: Image.fromarray(img).save(f), why)

HEAD = {'title': 'h2 class="title"', 'subtitle': 'p class="subtitle"', 'subsubtitle': 'p class="subtitle"', 'section': 'h2', 'subsection': 'h3', 'subsubsection': 'h4'}
def clean_message(t):
    while True:                                    # innermost \!\(...\) first
        n = re.sub(r'\\!\\\(\\\*\s*(?:Style|Button|Tag)?Box\[\s*\\*"((?:(?!\\*").)*)\\*".*?\]\\\)|\\!\\\(((?:(?!\\!?\(|\\\)).)*)\\\)|\\\(((?:(?!\\!?\(|\\\)).)*)\\\)', lambda m: m[1] or m[2] or m[3] or '', t, flags=re.S)
        if n == t: break
        t = n
    t = re.sub(r'\\\*\w*Box\[\s*\\*"([^"\\]*)\\*"[^\]]*\]', r'\1', t)
    return re.sub(r'(?:StyleBox|ButtonBox)\[\s*\\*"?([^",\]]*?)\\*"?,[^\]]*\]', r'\1', t).replace('\\[NoBreak]', '')
def emit_text(p, style, htm):
    if style.lower() == 'message': htm = esc(clean_message(html.unescape(re.sub('<[^>]+>', '', htm))))
    if style.lower() == 'message': htm = re.sub(r'^(\w+::)&quot;([^&]*)&quot;:\s*&quot;(.*)&quot;\s*$', r'\1\2: \3', htm.strip(), flags=re.S)
    if not htm.strip(): return
    k = style.lower(); plain = html.unescape(re.sub('<[^>]+>', '', htm)).strip(); p.search.append(plain)
    tag = HEAD.get(k)
    if tag:
        if k == 'title' and not p.title: p.title = ' '.join(plain.split())
        p.add(f'<{tag}>{htm.strip().replace(chr(10), "<br>")}</{tag.split()[0]}>')
    elif k in ('message', 'print'): p.add(f'<pre class="message">{htm.strip(chr(10))}</pre>')
    else: p.add(f'<p class="text">{htm.strip().replace(chr(10), "<br>")}</p>')
def emit_code(p, s):
    s = s.strip('\n')
    if s.strip(): p.search.append(s); p.add(f'<pre class="in"><code>{highlight(s)}</code></pre>')
def emit_out(p, h, pre=False):
    if h.strip(): p.search.append(html.unescape(re.sub('<[^>]+>', ' ', h))); p.add(f'<{"pre" if pre else "div"} class="out">{h}</{"pre" if pre else "div"}>')

def cell_v3(p, c):
    x, st = c.content, c.style
    if c.error:
        p.issues.append(f'{st} cell shown as source: {c.error[:80]}'); p.add(f'<details class="lost"><summary>{esc(st)} cell could not be read; source</summary><pre>{esc(c.raw)}</pre></details>'); return
    if head(x) == 'GraphicsData':
        kind = text(x.args[0])
        if kind != 'PostScript': p.issues.append('figure kind ' + kind); return
        size = c.opts.opt('ImageSize'); w = G.num(size.args[0]) if head(size) == 'List' else None
        ps = text(x.args[1]); ps = ps[ps.index('%!'):]
        ok = p.fig(lambda f: G.ps_to_svg(ps, abs(w) if w else 288, f))
        ic = c.opts.opt('ImageCache')
        if re.search(r'% Start of Graphics(?:(?!\n(?:s|F|f|Mfstroke|Mistroke|Mdot)\b).)*% End of Graphics', ps, re.S) and len(ps) < 1500:
            p.issues.append('the stored graphic is empty'); p.add('<p class="lost">The notebook saved this figure empty.</p>')
        if not ok and ic is not None:
            try: bitmap_fig(p, ic, 'cached screen picture')
            except G.Unsupported: pass
        return
    gs = list(find_graphics(x))
    if gs:
        for g in gs:
            ok = p.fig(lambda f: (G.draw2d if g.head == 'GraphicsBox' else G.draw3d)(g, f))
            ic = c.opts.opt('ImageCache') or g.opt('ImageCache')
            if not ok and ic is not None:
                try: bitmap_fig(p, ic, 'cached screen picture')
                except Exception as e: p.issues.append(f'cached picture: {e}')
        rest = re.sub(r'\W', '', boxes.code(x)) if False else ''
        return
    if st in ('Input', 'Code'):
        if isinstance(x, S): emit_code(p, text(x))
        else: emit_code(p, boxes.code(x)) if head(x) != 'TextData' else emit_code(p, html.unescape(re.sub('<[^>]+>', '', boxes.inline(x))))
        return
    if head(x) == 'OutputFormData': emit_out(p, esc(text(x.args[1]).strip('\n')), True); return
    if st in ('Output', 'Print', 'Message'):
        if st == 'Message': 
            emit_text(p, 'message', esc(text(x)) if isinstance(x, S) else boxes.inline(x) if head(x) == 'TextData' else boxes.typeset(x)); return
        if isinstance(x, S): emit_out(p, esc(text(x)), True)
        elif head(x) == 'TextData': emit_out(p, boxes.inline(x), True)
        else: emit_out(p, boxes.typeset(x))
        return
    emit_text(p, st, boxes.inline(x))

def cell_v2(p, c):
    s, st = c.content, c.style
    if st == 'postscript':
        flags = ';'.join(c.opts); m = re.search(r'pictureWidth = (\d+)', flags); w = int(m[1]) if m else 288
        i = s.find('%!')
        if i < 0: p.issues.append('empty picture cell'); return
        p.fig(lambda f: G.ps_to_svg(s[i:], w, f)); return
    if st == 'input':
        s = re.sub(r'^\*\)\n?', '', s); s = re.sub(r'\n?\(\*\s*$', '', s); s = re.split(r'\n;\[s\]', s)[0]; emit_code(p, s); return
    a = re.split(r'(?:^|\n);\[(\w)\]\n?', s)
    disp = a[0]
    for k in range(1, len(a) - 1, 2):
        if a[k] == 'o' and a[k+1].strip() and "Can't format cell" not in a[k+1]: disp = a[k+1]
    disp = re.sub(r'\n?\(\*\s*$', '', re.sub(r'^\*\)\n', '', disp))
    if st == 'output': emit_out(p, esc(disp.strip('\n')), True)
    else: emit_text(p, st, esc(disp))

CSS = open(os.path.join(HERE, 'style.css')).read()
def write(p, size, related):
    t = show(p.name); crumbs = ' / '.join(esc(show(x)) for x in p.dir.split('/')) if p.dir else 'Top folder'
    kinds = {'v3': 'Mathematica 3 or later', 'v2': 'Mathematica 2', 'psd': 'Photoshop image', 'gif': 'GIF image', 'ps': 'PostScript print file', 'data': 'Data file', 'source': 'Source file'}
    rel = ''.join(f'<li>{esc(k)}: <a href="{p.up}{url(r)}.html">{esc(show(r))}</a></li>' for k, r in related)
    iss = ''.join(f'<li>{esc(i)}</li>' for i in dict.fromkeys(p.issues))
    src = p.up + '../' + url(p.rel)
    doc = f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{esc(t)}</title><link rel="stylesheet" href="{p.up}style.css"></head><body><main>
<nav><a href="{p.up}index.html">All notebooks</a> <span>{crumbs}</span></nav>
<h1>{esc(t)}</h1><p class="meta">{kinds[p.kind]} · {size:,} bytes · {time.strftime("%d %b %Y", time.localtime(os.path.getmtime(os.path.join(ROOT, p.rel))))} · <a href="{src}">original file</a></p>
{f'<ul class="rel">{rel}</ul>' if rel else ''}{f'<details class="iss"><summary>Recovery notes ({len(dict.fromkeys(p.issues))})</summary><ul>{iss}</ul></details>' if iss else ''}
{chr(10).join(p.body)}
</main></body></html>'''
    open(p.out, 'w').write(doc)

def main():
    for d, ds, fs in os.walk(OUT, topdown=True):        # clear only what an earlier build generated
        if d == OUT: ds[:] = [x for x in ds if x != '_converter']
    man = os.path.join(HERE, 'manifest.json')
    if os.path.exists(man):
        for f in json.load(open(man)):
            f = os.path.join(OUT, f)
            if os.path.isfile(f): os.remove(f)
    print('drawing routines from', G.load_prologue(ROOT))
    files = []
    for d, ds, fs in os.walk(ROOT):
        ds[:] = sorted(x for x in ds if not x.startswith(('_', '.')))
        for f in sorted(fs):
            if not f.startswith('.') and not f.startswith('Icon\r'): files.append(os.path.relpath(os.path.join(d, f), ROOT))
    md5 = {f: hashlib.md5(wl.load(os.path.join(ROOT, f))).hexdigest() for f in files}
    stem = lambda f: re.sub(r'(\.new)?(\.nb|\.m)?$', '', f)
    from PIL import Image
    for rel in files:
        path = os.path.join(ROOT, rel); b = wl.load(path); kind = wl.sniff(b); p = Page(rel, kind)
        if kind in ('v3', 'v2'):
            s = wl.decode(b, kind); cells, probs = (wl.read_v3 if kind == 'v3' else wl.read_v2)(s); p.issues += probs; p.ncell = len(cells)
            for c in cells:
                before = dict(boxes.unhandled)
                try: (cell_v3 if kind == 'v3' else cell_v2)(p, c)
                except Exception as e:
                    p.issues.append(f'{c.style} cell shown as source: {type(e).__name__}: {e}'); p.add(f'<details class="lost" open><summary>{esc(c.style)} cell, shown as source</summary><pre>{esc(c.raw)}</pre></details>')
                for k in boxes.unhandled:
                    if boxes.unhandled[k] != before.get(k): p.issues.append(f'notation not understood: {k}')
            if not cells: p.issues.append('the notebook itself is empty'); p.add('<p class="lost">This notebook was saved with no content.</p>')
        elif kind == 'psd':
            def conv(f): 
                r = G.run(['magick', 'psd:' + path + '[0]', f])
                if not os.path.exists(f): raise RuntimeError(r.stderr.decode()[:100])
            try: p.image(conv, 'converted from Photoshop')
            except Exception as e: p.issues.append(str(e))
        elif kind == 'gif': p.image(lambda f: Image.open(path).convert('RGB').save(f), 'converted from GIF')
        elif kind == 'ps': p.fig(lambda f: (G.page_to_svg(path, f), 'printed page')[1])
        else: p.search.append(wl.decode(b, 'data')); p.add(f'<pre class="in">{esc(wl.decode(b, "data"))}</pre>')
        related = [('Identical copy', f) for f in files if f != rel and md5[f] == md5[rel]]
        related += [('Other version', f) for f in files if f != rel and md5[f] != md5[rel] and stem(f) == stem(rel)]
        write(p, len(b), related); pages.append(p)
        print(f'{rel}: {p.ncell} cells, {len(p.figs)} figures' + (f', {len(p.issues)} notes' if p.issues else ''), flush=True)
    index(); rep()
    made = ['index.html', 'report.html', 'style.css'] + [os.path.relpath(p.out, OUT) for p in pages] + [os.path.relpath(f, OUT) for p in pages for f, _ in p.figs]
    td = os.path.join(OUT, 'thumbs'); made += ['thumbs/' + f for f in os.listdir(td)]
    json.dump(made, open(man, 'w')); open(os.path.join(OUT, 'style.css'), 'w').write(CSS)
    print(len(pages), 'pages', sum(len(p.figs) for p in pages), 'figures', 'unknown characters', wl.unknown_chars, 'unhandled', boxes.unhandled)

def index():
    td = os.path.join(OUT, 'thumbs'); os.makedirs(td, exist_ok=True)
    groups = collections.OrderedDict()
    for p in sorted(pages, key=lambda p: (p.dir.lower(), p.name.lower())): groups.setdefault(p.dir, []).append(p)
    h, data = [], []
    for d, ps in groups.items():
        h.append(f'<section><h2>{esc(show(d).replace("/", " / ")) if d else "Top folder"}</h2><div class="grid">')
        for p in ps:
            th = ''
            for k, (f, _) in enumerate(p.figs[:4]):
                t = 'th%s.png' % hashlib.md5(f'{p.rel}{k}'.encode()).hexdigest()[:12]; dst = os.path.join(td, t)
                if f.endswith('.svg'): png(f, dst, 240)
                else:
                    from PIL import Image
                    im = Image.open(f).convert('RGB'); im.thumbnail((240, 240)); im.save(dst)
                if os.path.exists(dst): th += f'<img loading="lazy" src="thumbs/{t}" alt="">'
            snippet = next((s for s in p.search if s.strip()), '')
            if not th: th = f'<pre>{esc(snippet[:220])}</pre>'
            h.append(f'<a class="card" data-i="{len(data)}" href="{url(p.rel)}.html"><div class="th n{min(4,len(p.figs))}">{th}</div><b>{esc(show(p.name))}</b><small>{f"{p.ncell} cells" if p.ncell else {"psd":"Photoshop image","gif":"GIF image","ps":"Print file","data":"Data","source":"Source code"}.get(p.kind,"")}{f" · {len(p.figs)} figure" + ("s" if len(p.figs) != 1 else "") if p.figs else ""}</small></a>')
            data.append((show(p.rel) + ' ' + ' '.join(p.search)).lower()[:20000])
        h.append('</div></section>')
    nb = [p for p in pages if p.kind in ('v2', 'v3')]
    js = json.dumps(data).replace('</', '<\\/')
    open(os.path.join(OUT, 'index.html'), 'w').write(f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Mathematica notebooks</title><link rel="stylesheet" href="style.css"></head><body><main class="wide">
<h1>Mathematica notebooks</h1><p class="meta">{len(nb)} notebooks and {len(pages)-len(nb)} related files · {sum(len(p.figs) for p in pages)} figures · <a href="report.html">recovery report</a></p>
<input id="q" type="search" placeholder="Search names, notes and code" aria-label="Search"><p id="none" hidden>Nothing matches.</p>
{"".join(h)}</main><script>const D={js};const q=document.getElementById('q');q.oninput=()=>{{const w=q.value.toLowerCase().split(/\\s+/).filter(Boolean);let any=0;document.querySelectorAll('.card').forEach(c=>{{const ok=w.every(x=>D[c.dataset.i].includes(x));c.hidden=!ok;any+=ok}});document.querySelectorAll('section').forEach(s=>s.hidden=![...s.querySelectorAll('.card')].some(c=>!c.hidden));document.getElementById('none').hidden=any>0}}</script></body></html>''')
def rep():
    rows = ''.join(f'<tr><td><a href="{url(p.rel)}.html">{esc(show(p.rel))}</a></td><td>{p.kind}</td><td>{p.ncell or ""}</td><td>{len(p.figs) or ""}</td><td>{"<br>".join(esc(i) for i in dict.fromkeys(p.issues))}</td></tr>' for p in sorted(pages, key=lambda p: (not p.issues, p.rel.lower())))
    open(os.path.join(OUT, 'report.html'), 'w').write(f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Recovery report</title><link rel="stylesheet" href="style.css"></head><body><main class="wide"><nav><a href="index.html">All notebooks</a></nav><h1>Recovery report</h1><p>Files with something to note come first. Unknown characters: {esc(str(wl.unknown_chars) if wl.unknown_chars else "none")}.</p><table><tr><th>File</th><th>Kind</th><th>Cells</th><th>Figures</th><th>Notes</th></tr>{rows}</table></main></body></html>')
if __name__ == '__main__': main()
