"""Figures: stored PostScript, vector boxes (2-D and 3-D) and cached bitmaps."""
import re, os, math, struct, zlib, base64, subprocess, html, tempfile, colorsys
import numpy as np
from wl import E, S, Y, head, text
import boxes
notes = {}
class Unsupported(Exception): pass

# ------------------------------------------------------------ PostScript
PROLOGUE = None
def load_prologue(root):
    """Mathematica's own drawing routines, taken from a print file in the collection."""
    global PROLOGUE
    for d, ds, fs in os.walk(root):
        ds[:] = [x for x in ds if not x.startswith('_')]
        for f in sorted(fs):
            if not f.endswith('.ps'): continue
            t = open(os.path.join(d, f), 'rb').read().decode('latin1').replace('\r\n', '\n').replace('\r', '\n')
            i, j = t.find('150 dict begin\n/Mfixwid'), t.find('%!\n%%Creator: Mathematica')
            if 0 < i < j:
                p = t[i:j]; PROLOGUE = p[:re.search(r'\n[-\d.]+ [-\d.]+ scale\n', p).start()] + '\n'
                return os.path.join(d, f)
    raise SystemExit('No print file with the Mathematica prologue was found')
# Mathematica's Math1Mono / Math2Mono fonts are not available; Courier with the brackets they encode
FONTS = r'''
/mkfont { % name pairs
 /prs exch def /nm exch def
 /Courier findfont dup length dict begin
 { 1 index /FID ne { def } { pop pop } ifelse } forall
 /Encoding Encoding 256 array copy def
 0 2 prs length 2 sub { /ii exch def Encoding prs ii get prs ii 1 add get put } for
 currentdict end nm exch definefont pop } def
/Math2Mono [72 /parenleft 76 /parenright 64 /bracketleft 68 /bracketright 56 /braceleft 60 /braceright] mkfont
/Math1Mono [45 /minus] mkfont
'''
def run(cmd, **k): return subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=120, **k)
def aspect(ps):
    m = re.search(r'%%AspectRatio:\s*([\d.]+)', ps); return float(m[1]) if m else 0.618
def ps_to_svg(ps, width, out, height=None):
    ps = re.sub(r'\n:\[.*', '', ps, flags=re.S)
    h = width * aspect(ps); M = 6
    doc = f'%!PS\n{FONTS}\n{M} {M} translate\n{PROLOGUE}\n/Mleft 0 def /Mbottom 0 def /Mwidth {width} def /Mheight {h} def 0 setgray 0 setlinewidth\n' \
          f'/Courier findfont 10 scalefont setfont /Mfontsize 10 def /Plain /Courier findfont def /Mabswid {{dup .5 lt {{pop .5}} if Mabsproc setlinewidth}} bind def\n{ps}\nshowpage\n'
    with tempfile.TemporaryDirectory() as t:
        p = t + '/a.ps'; open(p, 'w', encoding='latin1', errors='replace').write(doc)
        r = run(['gs', '-q', '-dSAFER', '-dBATCH', '-dNOPAUSE', '-sDEVICE=pdfwrite', f'-dDEVICEWIDTHPOINTS={width + 2*M:g}', f'-dDEVICEHEIGHTPOINTS={h + 2*M:g}', '-dFIXEDMEDIA', '-dAutoRotatePages=/None', f'-sOutputFile={t}/a.pdf', p])
        log = (r.stdout + r.stderr).decode('latin1')
        if 'Error' in log or r.returncode: raise Unsupported('PostScript: ' + log.strip()[:120])
        r = run(['pdftocairo', '-svg', t + '/a.pdf', out])
        if r.returncode: raise Unsupported(r.stderr.decode()[:120])
    return 'PostScript'
def page_to_svg(path, out):
    with tempfile.TemporaryDirectory() as t:
        b = run(['gs', '-q', '-dSAFER', '-dBATCH', '-dNOPAUSE', '-sDEVICE=pdfwrite', f'-sOutputFile={t}/a.pdf', path])
        r = run(['pdftocairo', '-svg', t + '/a.pdf', out])
        if r.returncode: raise Unsupported((b.stderr + r.stderr).decode()[:200])
# ------------------------------------------------------------ cached bitmaps
def bitmap(gd):
    """GraphicsData['Bitmap'|'CompressedBitmap', ...] -> RGB array"""
    kind, raw = text(gd.args[0]), gd.args[1]
    t = re.sub(r'\s', '', text(raw))
    if kind == 'CompressedBitmap': b = zlib.decompress(base64.b64decode(t + '=' * (-len(t) % 4)))
    else:
        v = np.frombuffer(t.encode('latin1', 'replace'), np.uint8).astype(int) - 48
        v = v[: len(v) // 4 * 4].reshape(-1, 4) & 63
        n = (v[:, 0] << 18) | (v[:, 1] << 12) | (v[:, 2] << 6) | v[:, 3]
        b = np.stack([n >> 16, (n >> 8) & 255, n & 255], 1).astype(np.uint8).tobytes()
    if not b.startswith(b'Mathematica Graphics Format'): raise Unsupported('bitmap header')
    W, H = struct.unpack('>II', b[29:37]); nch = b[39]; i = 42 + 4 * nch
    if not W or not H: raise Unsupported('the cached picture is empty')
    img = np.full((H, W, 3), 255, np.uint8); x = y = 0
    while i + 1 < len(b) and y < H:
        n = b[i]
        if n: px = b[i+2:i+5]; img[y, x:x+n] = np.frombuffer(px, np.uint8) if len(px) == 3 else 255; x += n; i += 5
        elif b[i+1] == 0: x = 0; y += 1; i += 2
        elif b[i+1] == 1: break
        else:
            n = b[i+1]; px = np.frombuffer(b[i+2:i+2+4*n], np.uint8).reshape(-1, 4)[:, 1:]
            m = min(len(px), W - x); img[y, x:x+m] = px[:m]; x += n; i += 2 + 4 * n + n % 2
    return img[::-1]

# ------------------------------------------------------------ numbers
def unpack(raw):
    t = re.sub(r'\\\n|\s', '', raw)
    if not t.startswith('1:'): raise Unsupported('CompressedData kind ' + t[:4])
    b = zlib.decompress(base64.b64decode(t[2:] + '=' * (-len(t[2:]) % 4)))
    if b[:4] != b'!boR': raise Unsupported('packed header')
    nd = struct.unpack('<i', b[5:9])[0]; dims = struct.unpack(f'<{nd}i', b[9:9+4*nd]); n = int(np.prod(dims)); d = b[9+4*nd:]
    size = len(d) // n
    dt = {('e', 8): '<f8', ('n', 2): '<i2', ('n', 4): '<i4', ('i', 4): '<i4', ('n', 8): '<i8'}.get((chr(b[4]), size))
    if not dt: raise Unsupported(f'packed type {chr(b[4])}{size}')
    return np.frombuffer(d[:n*size], dt).reshape(dims).astype(float)
CONST = {'GoldenRatio': (1 + 5**.5) / 2, 'Pi': math.pi, 'E': math.e, 'Degree': math.pi / 180}
def num(x):
    if isinstance(x, float): return x
    if isinstance(x, Y) and x in CONST: return CONST[x]
    h = head(x)
    if h == 'NCache': return num(x.args[1])
    if h in ('Neg',): return -num(x.args[0])
    if h in ('Plus', 'Minus', 'Times', 'Divide', 'Power', 'Rational'):
        a, b = num(x.args[0]), num(x.args[1])
        if a is None or b is None: return None
        return {'Plus': a+b, 'Minus': a-b, 'Times': a*b, 'Divide': a/b if b else None, 'Power': a**b, 'Rational': a/b if b else None}[h]
    if h == 'Sqrt': return math.sqrt(num(x.args[0]))
    return None
def arr(x):
    """nested List / CompressedData -> numpy array, or a list of arrays when ragged"""
    if head(x) == 'CompressedData': return unpack(x.args[0])
    if head(x) == 'NCache': return arr(x.args[1])
    if head(x) == 'List':
        v = [arr(a) if head(a) in ('List', 'CompressedData') or (head(a) == 'NCache' and head(a.args[1]) == 'List') else num(a) for a in x.args]
        if any(a is None for a in v): raise Unsupported('coordinates: ' + repr(x)[:80])
        try: return np.array(v, float)
        except ValueError: return v
    raise Unsupported('coordinates: ' + repr(x)[:60])
def col(x):
    v = [num(a) for a in x.args]
    if x.head == 'RGBColor': return tuple(v[:3])
    if x.head == 'GrayLevel': return (v[0],) * 3
    if x.head == 'Hue': return colorsys.hsv_to_rgb(v[0] % 1 if v[0] != 1 else 0, v[1] if len(v) > 1 else 1, v[2] if len(v) > 2 else 1)
    if x.head == 'CMYKColor': c, m, y, k = v[:4]; return tuple((1-q)*(1-k) for q in (c, m, y))
def rgb(c): return '#%02x%02x%02x' % tuple(int(round(255 * min(1, max(0, q)))) for q in c)
ATS = {'Opacity', 'Thickness', 'AbsoluteThickness', 'PointSize', 'AbsolutePointSize', 'Dashing', 'AbsoluteDashing', 'EdgeForm', 'FaceForm', 'Specularity', 'JoinForm', 'CapForm', 'RGBColor', 'Hue', 'GrayLevel', 'CMYKColor', 'Directive', 'Arrowheads'}
def style(st, x):
    h = x.head
    if h == 'Directive':
        for a in x.args:
            if isinstance(a, E): style(st, a)
        return
    if h in ('RGBColor', 'Hue', 'GrayLevel', 'CMYKColor'):
        st['c'] = col(x); n = {'RGBColor': 3, 'Hue': 3, 'GrayLevel': 1, 'CMYKColor': 4}[h]
        if len(x.args) > n: st['o'] = num(x.args[n])
    elif h == 'Opacity': st['o'] = num(x.args[0])
    elif h == 'Thickness': st['t'] = ('r', num(x.args[0]) or 0.004)
    elif h == 'AbsoluteThickness': st['t'] = ('a', num(x.args[0]) or 1)
    elif h == 'PointSize': st['p'] = ('r', num(x.args[0]) or 0.01)
    elif h == 'AbsolutePointSize': st['p'] = ('a', num(x.args[0]) or 3)
    elif h in ('Dashing', 'AbsoluteDashing'):
        l = x.args[0]; v = [num(a) for a in (l.args if head(l) == 'List' else [l])]
        st['d'] = [(q if h[0] == 'A' else ('r', q)) for q in v if q is not None]
    elif h == 'EdgeForm': st['edge'] = False if str(x.args[0]) == 'None' else True
PRIM = {'LineBox', 'Line3DBox', 'PointBox', 'Point3DBox', 'PolygonBox', 'Polygon3DBox', 'DiskBox', 'CircleBox', 'RectangleBox', 'InsetBox', 'ArrowBox'}
def collect(x, st, pts, out, skipped):
    if not isinstance(x, E): return
    h = x.head
    if h == 'List':
        st = dict(st)
        for a in x.args:
            if isinstance(a, E) and a.head in ATS: style(st, a)
            else: collect(a, st, pts, out, skipped)
    elif h in ('GraphicsComplexBox', 'GraphicsComplex3DBox'): collect(E('List', x.args[1:2]), st, arr(x.args[0]), out, skipped)
    elif h in ('TagBox', 'Annotation', 'GraphicsGroupBox', 'GraphicsGroup3DBox', 'StyleBox', 'TooltipBox'):
        st = dict(st)
        for a in x.args[1:]:
            if isinstance(a, E) and a.head in ATS: style(st, a)
        collect(E('List', [x.args[0]]) if head(x.args[0]) != 'List' else x.args[0], st, pts, out, skipped)
    elif h in PRIM:
        if h in ('DiskBox', 'CircleBox'):
            c = arr(x.args[0]) if pts is None or head(x.args[0]) == 'List' else pts[int(num(x.args[0])) - 1]
            r = num(x.args[1]) if len(x.pos()) > 1 else 1.0
            rr = (r, r) if r is not None else tuple(arr(x.args[1]))
            ang = tuple(arr(x.args[2])) if len(x.pos()) > 2 else None
            out.append((h, (c, rr, ang), st)); return
        if h in ('InsetBox', 'RectangleBox', 'ArrowBox'): skipped[h] = skipped.get(h, 0) + 1; return
        v = arr(x.args[0])
        def dim(a): return 1 + dim(a[0]) if len(a) and hasattr(a[0], '__len__') else 1
        need = 2 if h.startswith(('Line', 'Poly')) else 1
        if pts is not None:
            def idx(a): return pts[np.asarray(a, int) - 1]
            groups = [v] if dim(v) == 1 else list(v)
            geo = [idx(g) for g in groups]
        else:
            d = dim(v)
            geo = [np.atleast_2d(v)] if d <= 2 else [np.asarray(g) for g in v]
        for g in geo: out.append((h, np.asarray(g, float), st))
    elif h in ('Rule', 'RuleDelayed'): pass
    elif h == 'CompressedData': pass
    else: skipped[h] = skipped.get(h, 0) + 1

def ticks(a, b, n=6):
    span = b - a; raw = span / n; m = 10 ** math.floor(math.log10(raw)); s = next(k * m for k in (1, 2, 2.5, 5, 10) if k * m >= raw * .999)
    t = [k * s for k in range(math.ceil(a / s - 1e-9), math.floor(b / s + 1e-9) + 1)]
    return t, s
def fmt(v, s):
    if abs(v) < s * 1e-6: return '0'
    d = max(0, -math.floor(math.log10(s) + 1e-9)); d = d + (1 if abs(s * 10**d - round(s * 10**d)) > 1e-6 else 0)
    return f'{v:.{d}f}'
def lst(x): return x.args if head(x) == 'List' else [x]
def label(x):
    if x is None or str(x) == 'None': return ''
    return boxes.code(x).strip().strip('"').strip() if isinstance(x, (E, S)) else ''
def has_geometry(x): return any(True for _ in _prims(x))
def _prims(x):
    if isinstance(x, E):
        if x.head in PRIM: yield x
        for a in x.args: yield from _prims(a)

def draw2d(gb, out, width=None):
    prims, skipped = [], {}
    collect(E('List', [gb.args[0]]), {}, None, prims, skipped)
    for k in ('Prolog', 'Epilog'):
        o = gb.opt(k)
        if o is not None: collect(E('List', [o]), {}, None, prims, skipped)
    if not prims: raise Unsupported('the saved plot is empty')
    xs, ys = [], []
    for h, g, st in prims:
        if h in ('DiskBox', 'CircleBox'): c, r, _ = g; xs += [c[0]-r[0], c[0]+r[0]]; ys += [c[1]-r[1], c[1]+r[1]]
        else: xs += list(g[:, 0]); ys += list(g[:, 1])
    xs, ys = [np.array(q)[np.isfinite(q)] for q in (xs, ys)]
    data = [[xs.min(), xs.max()], [ys.min(), ys.max()]]
    pr = gb.opt('PlotRange'); R = [list(q) for q in data]; explicit = [False, False]
    if head(pr) == 'List' and len(pr.args) == 2:
        for k, q in enumerate(pr.args):
            if head(q) == 'List':
                for e in (0, 1):
                    v = num(q.args[e])
                    if v is not None: R[k][e] = v; explicit[k] = True
    for k in (0, 1):
        if R[k][0] == R[k][1]: R[k][0] -= .5; R[k][1] += .5
    clip = [list(q) for q in R]
    pad = gb.opt('PlotRangePadding'); pads = lst(pad) if head(pad) == 'List' else [pad, pad]
    P = []
    for k in (0, 1):
        q = pads[min(k, len(pads)-1)]
        lohi = q.args if head(q) == 'List' and len(q.args) == 2 else [q, q]; e = []
        for z in lohi:
            if head(z) == 'Scaled': e.append(num(z.args[0]) * (R[k][1] - R[k][0]))
            elif isinstance(z, float): e.append(z)
            elif z is None or str(z) == 'Automatic': e.append(0.02 * (R[k][1] - R[k][0]))
            else: e.append(0)
        P.append(e)
    R = [[R[k][0] - P[k][0], R[k][1] + P[k][1]] for k in (0, 1)]
    ar = gb.opt('AspectRatio'); ar = num(ar) if ar is not None else None
    if ar is None: ar = (R[1][1] - R[1][0]) / (R[0][1] - R[0][0])
    ar = min(4, max(.05, ar))
    frame, axes = gb.opt('Frame'), gb.opt('Axes')
    fr = frame is not None and 'True' in repr(frame)
    ax = [str(q) == 'True' for q in (axes.args if head(axes) == 'List' else [axes, axes])]
    ft = gb.opt('FrameTicks'); tk = gb.opt('Ticks')
    if str(gb.opt('Ticks')) == 'None': tk = 'None'
    if ft is not None and head(ft) == 'FrontEndValueCache': ft = ft.args[0]
    show_ft = fr and (ft is None or str(ft) != 'None') and not (head(ft) == 'List' and 'Automatic' not in repr(ft) and not re.search(r'\d', repr(ft)) and 'Scaled' not in repr(ft))
    fl = gb.opt('FrameLabel'); al = gb.opt('AxesLabel')
    flat = [q for p in lst(fl) for q in lst(p)] if fl is not None else []
    if head(fl) == 'List' and fl.args and head(fl.args[0]) == 'List':      # {{left,right},{bottom,top}}
        fb, fL, ftop = fl.args[1].args[0], fl.args[0].args[0], fl.args[1].args[1]
    else: fb, fL, ftop = (flat + [None] * 3)[:3]
    title = label(gb.opt('PlotLabel')) or label(ftop); xl, yl = label(fb), label(fL)
    W = width or 480; mL, mR, mT, mB = (46 if show_ft or (ax[1] and not fr) else 12) + (16 if yl else 0), 14, 12 + (20 if title else 0), (26 if show_ft else 14) + (16 if xl else 0)
    pw = W - mL - mR; ph = pw * ar
    if ph > 620: pw = 620 / ar; ph = 620; W = pw + mL + mR
    Ht = ph + mT + mB
    X = lambda v: mL + (v - R[0][0]) / (R[0][1] - R[0][0]) * pw
    Yy = lambda v: mT + (R[1][1] - v) / (R[1][1] - R[1][0]) * ph
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:.1f} {Ht:.1f}" width="{W:.0f}" height="{Ht:.0f}" font-family="Helvetica, Arial, sans-serif" font-size="10"><rect width="100%" height="100%" fill="#fff"/>',
         f'<clipPath id="c"><rect x="{X(clip[0][0])-3:.2f}" y="{Yy(clip[1][1])-3:.2f}" width="{X(clip[0][1])-X(clip[0][0])+6:.2f}" height="{Yy(clip[1][0])-Yy(clip[1][1])+6:.2f}"/></clipPath>']
    T = []
    org = gb.opt('AxesOrigin'); org = [num(q) for q in org.args] if head(org) == 'List' else [None, None]
    org = [q if q is not None else (0 if R[k][0] <= 0 <= R[k][1] else clip[k][0]) for k, q in enumerate(org)]
    org = [min(max(q, R[k][0]), R[k][1]) for k, q in enumerate(org)]
    ln = lambda x1, y1, x2, y2, c='#555': T.append(f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" stroke="{c}" stroke-width=".7"/>')
    tx = lambda x, y, s, a='middle': T.append(f'<text x="{x:.2f}" y="{y:.2f}" text-anchor="{a}" fill="#333">{html.escape(s)}</text>')
    (tX, sX), (tY, sY) = ticks(*clip[0]), ticks(*clip[1], n=5)
    if ax[0] and str(axes) != 'None':
        y = Yy(org[1]); ln(mL, y, mL + pw, y)
        for v in tX:
            ln(X(v), y, X(v), y - 4)
            if not show_ft and (abs(v - org[0]) > sX * 1e-6 or not ax[1]): tx(X(v), y + 12, fmt(v, sX))
    if ax[1]:
        x = X(org[0]); ln(x, mT, x, mT + ph)
        for v in tY:
            ln(x, Yy(v), x + 4, Yy(v))
            if not show_ft and abs(v - org[1]) > sY * 1e-6: tx(x - 4, Yy(v) + 3.5, fmt(v, sY), 'end')
    if fr:
        T.append(f'<rect x="{mL}" y="{mT}" width="{pw:.2f}" height="{ph:.2f}" fill="none" stroke="#555" stroke-width=".7"/>')
        if show_ft:
            for v in tX: ln(X(v), mT + ph, X(v), mT + ph - 4); tx(X(v), mT + ph + 13, fmt(v, sX))
            for v in tY: ln(mL, Yy(v), mL + 4, Yy(v)); tx(mL - 5, Yy(v) + 3.5, fmt(v, sY), 'end')
    if title: tx(mL + pw / 2, 18, title)
    if xl: tx(mL + pw / 2, Ht - 5, xl)
    if yl: T.append(f'<text transform="translate(11 {mT+ph/2:.1f}) rotate(-90)" text-anchor="middle" fill="#333">{html.escape(yl)}</text>')
    o += T; o.append('<g clip-path="url(#c)">' if not any(h in ('DiskBox', 'CircleBox') for h, _, _ in prims) else '<g>')
    for h, g, st in prims:
        c = rgb(st.get('c', (0, 0, 0))); op = st.get('o', 1); op = f' opacity="{op:g}"' if op != 1 else ''
        k, t = st.get('t', ('a', 1)); sw = t * pw if k == 'r' else t
        dash = ' stroke-dasharray="' + ' '.join(f'{(q[1]*pw if isinstance(q, tuple) else q):.2f}' for q in st['d']) + '"' if st.get('d') else ''
        stroke = f'fill="none" stroke="{c}" stroke-width="{max(sw,.4):.2f}" stroke-linejoin="round"{dash}{op}'
        if h == 'LineBox':
            p = ' '.join(f'{X(a):.2f},{Yy(b):.2f}' for a, b in g[:, :2] if np.isfinite(a) and np.isfinite(b)); o.append(f'<polyline points="{p}" {stroke}/>')
        elif h == 'PolygonBox': p = ' '.join(f'{X(a):.2f},{Yy(b):.2f}' for a, b in g[:, :2]); o.append(f'<polygon points="{p}" fill="{c}"{op}/>')
        elif h == 'PointBox':
            k, t = st.get('p', ('a', 3)); r = (t * pw if k == 'r' else t) / 2
            o += [f'<circle cx="{X(a):.2f}" cy="{Yy(b):.2f}" r="{r:.2f}" fill="{c}"{op}/>' for a, b in g[:, :2]]
        elif h in ('DiskBox', 'CircleBox'):
            (cx, cy), (rx, ry), ang = g
            if ang is None: shape = f'<ellipse cx="{X(cx):.2f}" cy="{Yy(cy):.2f}" rx="{rx/(R[0][1]-R[0][0])*pw:.2f}" ry="{ry/(R[1][1]-R[1][0])*ph:.2f}" '
            else:
                a = np.linspace(ang[0], ang[1], 90); q = [(cx + rx*math.cos(v), cy + ry*math.sin(v)) for v in a] + ([(cx, cy)] if h == 'DiskBox' else [])
                shape = f'<poly{"gon" if h == "DiskBox" else "line"} points="' + ' '.join(f'{X(u):.2f},{Yy(v):.2f}' for u, v in q) + '" '
            o.append(shape + (f'fill="{c}"{op}/>' if h == 'DiskBox' else stroke + '/>'))
    o.append('</g></svg>'); open(out, 'w').write('\n'.join(o))
    msg = 'redrawn from the stored vector data'
    if skipped: msg += '; not drawn: ' + ', '.join(f'{k}×{v}' for k, v in skipped.items())
    return msg

def draw3d(gb, out):
    prims, skipped = [], {}; collect(E('List', [gb.args[0]]), {}, None, prims, skipped)
    if not prims: raise Unsupported('the saved graphic is empty')
    allp = np.vstack([g for _, g, _ in prims]); lo, hi = allp.min(0), allp.max(0)
    pr = gb.opt('PlotRange')
    if head(pr) == 'List' and len(pr.args) == 3:
        for k, q in enumerate(pr.args):
            if head(q) == 'List':
                a, b = num(q.args[0]), num(q.args[1])
                if a is not None: lo[k] = a
                if b is not None: hi[k] = b
    ext = np.where(hi - lo < 1e-12, 1, hi - lo); br = gb.opt('BoxRatios')
    ratio = np.array([num(q) for q in br.args]) if head(br) == 'List' and all(num(q) is not None for q in br.args) else ext
    sc = ratio / ext / ratio.max(); mid = (lo + hi) / 2
    vp = gb.opt('ViewPoint'); vp = np.array([num(q) for q in vp.args]) if head(vp) == 'List' else np.array([1.3, -2.4, 2.0])
    vv = gb.opt('ViewVertical'); vv = np.array([num(q) for q in vv.args]) if head(vv) == 'List' else np.array([0, 0, 1.0])
    f = -vp / np.linalg.norm(vp)
    if np.linalg.norm(np.cross(f, vv)) < 1e-6: vv = np.array([0, 1.0, 0])
    r = np.cross(f, vv); r /= np.linalg.norm(r); u = np.cross(r, f); D = np.linalg.norm(vp)
    def proj(p):
        q = (np.atleast_2d(p) - mid) * sc; z = D + q @ f
        return np.stack([q @ r / z, q @ u / z, z], 1)
    corners = np.array([[lo[0] if i & 1 == 0 else hi[0], lo[1] if i & 2 == 0 else hi[1], lo[2] if i & 4 == 0 else hi[2]] for i in range(8)])
    boxed = str(gb.opt('Boxed')) != 'False'
    q = proj(np.vstack([corners, allp]) if boxed else allp); a, b = q[:, :2].min(0), q[:, :2].max(0)
    W = 440; s = (W - 24) / max(b[0] - a[0], (b[1] - a[1]) * .8, 1e-9); Ht = (b[1] - a[1]) * s + 24; W = (b[0] - a[0]) * s + 24
    X = lambda p: (12 + (p[:, 0] - a[0]) * s, 12 + (b[1] - p[:, 1]) * s)
    items = []
    if boxed:
        for i in range(8):
            for bit in (1, 2, 4):
                if not i & bit:
                    p = proj(corners[[i, i | bit]]); x, y = X(p); items.append((1e9 + p[:, 2].mean(), f'<line x1="{x[0]:.1f}" y1="{y[0]:.1f}" x2="{x[1]:.1f}" y2="{y[1]:.1f}" stroke="#999" stroke-width=".7"/>'))
    lights = [((2, 0, 2), (.6, .3, .3)), ((2, 2, 2), (.3, .6, .3)), ((0, 2, 2), (.3, .3, .6))]
    for h, g, st in prims:
        if h == 'Polygon3DBox':
            p = proj(g); x, y = X(p); w = (g - mid) * sc; n = sum(np.cross(w[j] - w[0], w[j+1] - w[0]) for j in range(1, len(w) - 1)); L = np.linalg.norm(n)
            if L < 1e-300: n, L = -f, 1.0
            n = n / L; cv = np.array([n @ r, n @ u, -(n @ f)]); cv = cv if cv[2] > 0 else -cv
            c = np.array([.3, .25, .25])
            for d, k in lights: d = np.array(d, float); c = c + max(0, cv @ d / np.linalg.norm(d)) * np.array(k)
            base = np.array(st.get('c', (.95, .95, .95))); cc = rgb(np.minimum(1, c * base)); op = st.get('o', 1)
            pts = ' '.join(f'{i:.1f},{j:.1f}' for i, j in zip(x, y))
            items.append((p[:, 2].mean(), f'<polygon points="{pts}" fill="{cc}" stroke="{cc}" stroke-width=".6"' + (f' fill-opacity="{op:g}" stroke-opacity="0"' if op != 1 else '') + '/>'))
        elif h == 'Line3DBox':
            c = rgb(st.get('c', (0, 0, 0))); k, t = st.get('t', ('a', .6)); sw = t * W if k == 'r' else t; p = proj(g); x, y = X(p)
            seg = any(z[0] == 'Polygon3DBox' for z in prims)
            for i in ([slice(j, j+2) for j in range(len(g)-1)] if seg else [slice(None)]):
                pts = ' '.join(f'{m:.1f},{n:.1f}' for m, n in zip(x[i], y[i]))
                items.append((p[i, 2].mean() - (.02 if seg else 0), f'<polyline points="{pts}" fill="none" stroke="{c}" stroke-opacity="{st.get("o", 1):g}" stroke-width="{max(.4, sw):.2f}"/>'))
        elif h == 'Point3DBox':
            p = proj(g); x, y = X(p); items += [(z, f'<circle cx="{i:.1f}" cy="{j:.1f}" r="2" fill="{rgb(st.get("c", (0,0,0)))}"/>') for i, j, z in zip(x, y, p[:, 2])]
    items.sort(key=lambda t: -t[0])
    open(out, 'w').write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:.1f} {Ht:.1f}" width="{W:.0f}" height="{Ht:.0f}"><rect width="100%" height="100%" fill="#fff"/>\n' + '\n'.join(t[1] for t in items) + '</svg>')
    return 'redrawn from the stored 3-D data; shading is approximate' + ('; not drawn: ' + ', '.join(skipped) if skipped else '')
