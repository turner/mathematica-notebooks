"""Notebook boxes -> plain code text, and -> HTML with MathML for 2-D notation."""
import re, html
from wl import E, S, Y, head, text
TWO_D = {'FractionBox', 'SuperscriptBox', 'SubscriptBox', 'SubsuperscriptBox', 'SqrtBox', 'RadicalBox', 'GridBox',
         'UnderscriptBox', 'OverscriptBox', 'UnderoverscriptBox'}
WRAP = {'StyleBox', 'TagBox', 'FormBox', 'InterpretationBox', 'AdjustmentBox', 'ButtonBox', 'FrameBox', 'BoxData', 'TooltipBox', 'ErrorBox', 'PanelBox'}
INFIX = {'=', ':=', '->', '→', '⧴', ':>', '+', '-', '*', '/', '==', '===', '=!=', '!=', '<', '>', '<=', '>=', '≤', '≥', '⩵', '≠', '&&', '||', '//', '/.', '//.', '/;', '/@', '@@', '+=', '-=', '<>', '×'}
OPEN = {'(', '[', '{', '⟦', ',', ''}
unhandled = {}

def leaves(b, out):
    """Flatten to a list of text leaves and 2-D box expressions."""
    if isinstance(b, S): out.append(re.sub(r'(?<=\d|\.)`[\d.]*$', '', text(b)) if '`' in b else text(b)); return
    if isinstance(b, Y): out.append(' ' if b == '~' else str(b)); return
    if isinstance(b, float): out.append(f'{b:g}'); return
    h = b.head
    if h == 'RowBox':
        items = b.args[0].args if head(b.args[0]) == 'List' else b.args
        for a in items: leaves(a, out)
    elif h in WRAP:
        leaves(b.args[0], out) if b.args else None
    elif h == 'List':
        for n, a in enumerate(b.pos()):
            if n: out.append('\n')
            leaves(a, out)
    elif h == 'Cell': leaves(b.args[0], out)
    elif h in ('TextData',): leaves(b.args[0], out)
    elif h == 'OutputFormData': out.append(text(b.args[1]).strip('\n'))
    elif h in TWO_D: out.append(b)
    elif h == 'TemplateBox' and 'Spacer' in str(b.args[1]): out.append(' ')
    elif h == 'Times':                       # juxtaposed boxes
        for a in b.args: leaves(a, out)
    else:
        unhandled[h] = unhandled.get(h, 0) + 1
        out.append(f'⟨{h}⟩')
    return

def space(ls):
    """Insert the spaces Mathematica shows but does not store."""
    out = []; depth = 0
    def prev():
        for x in reversed(out):
            if isinstance(x, E): return 'x'
            if x.strip(' '): return x.strip(' ') if x.strip() else '\n'
        return ''
    for i, x in enumerate(ls):
        if isinstance(x, E): 
            p = out[-1] if out else ''
            if isinstance(p, str) and p and (p[-1].isalnum() or p[-1] in ')]}'): out.append(' ')
            elif isinstance(p, E): out.append(' ')
            out.append(x); continue
        if x == '': continue
        if x == '\n':
            out.append('\n'); continue
        last = out[-1] if out else ''
        pv = prev()
        if x in INFIX and pv and pv not in OPEN and pv not in INFIX and not pv.endswith('\n') and pv[-1:] not in '([{,':
            if not (isinstance(last, str) and last.endswith(' ')): out.append(' ')
            out.append(x); out.append(' '); continue
        if x == ',': out.append(','); out.append(' '); continue
        if x == '//' or x == ';': out.append(x); continue
        if last and x[0].isalnum() and ((isinstance(last, E) or last[-1].isalnum() or last[-1] in ')]}⟧') ): out.append(' ')
        if x.strip() and x[0] in '({' and isinstance(last, str) and last and (last[-1] in ')]}' or last[-1].isalnum()) and x[0] == '{': out.append(' ')
        out.append(x)
    # collapse duplicate spaces
    res = []
    for x in out:
        if isinstance(x, str) and res and isinstance(res[-1], str):
            if not x.strip(' ') and (res[-1].endswith((' ', '\n'))) : continue
            if x.startswith(' ') and res[-1].endswith(' '): x = x.lstrip(' ')
        if x != '': res.append(x)
    # indent explicit newlines that carry no indent of their own
    d = 0; fin = []
    for i, x in enumerate(res):
        if x == '\n':
            nxt = next((y for y in res[i+1:] if not (isinstance(y, str) and not y.strip(' '))), '')
            k = d - (1 if isinstance(nxt, str) and nxt[:1] in ')]}' else 0)
            fin.append('\n' + '  ' * max(0, k)); continue
        if isinstance(x, str) and len(x) < 3:
            d += sum(c in '([{⟦' for c in x) - sum(c in ')]}⟧' for c in x)
        fin.append(x)
    return fin

def atomlike(s): return bool(re.fullmatch(r'[\w.$`πθϕ]+|\w+\[[^\[\]]*\]', s)) 
def par(b):
    s = code(b); return s if atomlike(s) else f'({s})'
def code1(b):
    h, a = b.head, b.args
    if h == 'FractionBox': return f'{par(a[0])}/{par(a[1])}'
    if h == 'SuperscriptBox': return f'{par(a[0]) if code(a[0]) not in (")", "]") else code(a[0])}^{par(a[1])}'
    if h == 'SubscriptBox': return f'Subscript[{code(a[0])}, {code(a[1])}]'
    if h == 'SubsuperscriptBox': return f'Subscript[{code(a[0])}, {code(a[1])}]^{par(a[2])}'
    if h == 'SqrtBox': return f'Sqrt[{code(a[0])}]'
    if h == 'RadicalBox': return f'({code(a[0])})^(1/{par(a[1])})'
    if h == 'GridBox':
        return '{' + ', '.join('{' + ', '.join(code(c) for c in r.args) + '}' for r in a[0].args) + '}'
    if h == 'UnderoverscriptBox': return f'{code(a[0])}[{code(a[1])} .. {code(a[2])}] '
    if h in ('UnderscriptBox', 'OverscriptBox'): return f'{code(a[0])}[{code(a[1])}]'
def code(b):
    ls = []; leaves(b, ls)
    s = ''.join(x if isinstance(x, str) else code1(x) for x in space(ls)).strip(' ')
    s = re.sub(r'(?:[ \t]*\n)+(?=[ \t]*\n)', '', s)
    for a, c in (('→', '->'), ('⧴', ':>'), ('⩵', '=='), ('⟦', '[['), ('⟧', ']]'), ('≤', '<='), ('≥', '>='), ('≠', '!='), ('\u200a', '')): s = s.replace(a, c)
    return s

def has2d(b, kinds=TWO_D):
    return isinstance(b, E) and (b.head in kinds or any(has2d(a, kinds) for a in b.args))

# ------------------------------------------------------------------ MathML
TOK = re.compile(r'\s+|\d+\.?\d*(?:`[\d.]*)?|\.\d+|[A-Za-z$][\w$`]*|[^\W\d_]|"[^"]*"|->|:=|==|=!=|!=|<=|>=|&&|\|\||\[\[|.', re.S)
def mtokens(s):
    out = ''
    for t in TOK.findall(s):
        e = html.escape(t)
        if not t.strip() or t.isspace(): out += '<mspace width="0.28em"/>' if t != '\u200a' else ''
        elif t[0] == '"': out += f'<mtext>{e}</mtext>'
        elif t[0].isdigit() or (t[0] == '.' and len(t) > 1): out += f'<mn>{html.escape(re.sub(r"`.*", "", t))}</mn>'
        elif t[0].isalpha() or t[0] == '$': out += f'<mi mathvariant="normal">{e}</mi>'
        elif t in '()[]{}⟦⟧': out += f'<mo stretchy="true" form="{"prefix" if t in "([{⟦" else "postfix"}">{e}</mo>'
        else: out += f'<mo>{"−" if t == "-" else e}</mo>'
    return out
def mrow(b):
    ls = []; leaves(b, ls)
    return '<mrow>' + ''.join(mtokens(x) if isinstance(x, str) else m1(x) for x in space(ls)) + '</mrow>'
def m1(b):
    h, a = b.head, b.args
    r = [mrow(x) for x in a[:3] if not (isinstance(x, E) and x.head in ('Rule', 'RuleDelayed'))] if h != 'GridBox' else []
    if h == 'FractionBox': return f'<mfrac>{r[0]}{r[1]}</mfrac>'
    if h == 'SuperscriptBox': return f'<msup>{r[0]}{r[1]}</msup>'
    if h == 'SubscriptBox': return f'<msub>{r[0]}{r[1]}</msub>'
    if h == 'SubsuperscriptBox': return f'<msubsup>{r[0]}{r[1]}{r[2]}</msubsup>'
    if h == 'SqrtBox': return f'<msqrt>{r[0]}</msqrt>'
    if h == 'RadicalBox': return f'<mroot>{r[0]}{r[1]}</mroot>'
    if h == 'UnderoverscriptBox': return f'<munderover>{r[0]}{r[1]}{r[2]}</munderover>'
    if h == 'UnderscriptBox': return f'<munder>{r[0]}{r[1]}</munder>'
    if h == 'OverscriptBox': return f'<mover>{r[0]}{r[1]}</mover>'
    if h == 'GridBox':
        return '<mtable>' + ''.join('<mtr>' + ''.join(f'<mtd>{mrow(c)}</mtd>' for c in row.args) + '</mtr>' for row in a[0].args) + '</mtable>'
def math(inner): return f'<math>{inner}</math>'
def typeset(b):
    """HTML for an output: one <math> when short, otherwise wrapping text with <math> islands."""
    ls = []; leaves(b, ls); ls = space(ls)
    n = sum(len(x) if isinstance(x, str) else len(code1(x)) for x in ls)
    grid = any(isinstance(x, E) and x.head == 'GridBox' for x in ls)
    if (n <= 90 or grid) and any(isinstance(x, E) for x in ls) and not any(isinstance(x, str) and '\n' in x for x in ls):
        return math('<mrow>' + ''.join(mtokens(x) if isinstance(x, str) else m1(x) for x in ls) + '</mrow>')
    return ''.join(html.escape(x) if isinstance(x, str) else math(m1(x)) for x in ls)

# ------------------------------------------------------------------ text cells
def inline(x):
    if isinstance(x, S): return html.escape(text(x))
    if isinstance(x, Y): return html.escape(str(x))
    if isinstance(x, float): return f'{x:g}'
    h = x.head
    if h == 'List': return ''.join(inline(a) for a in x.args if not (isinstance(a, E) and a.head == 'Rule'))
    if h == 'StyleBox':
        t = inline(x.args[0])
        if str(x.opt('FontWeight', '')).strip('"') == 'Bold': t = f'<b>{t}</b>'
        if str(x.opt('FontSlant', '')) == 'Italic': t = f'<i>{t}</i>'
        if str(x.opt('FontFamily', '')) == 'Courier': t = f'<code>{t}</code>'
        v = x.opt('FontVariations')
        return t
    if h == 'ButtonBox':
        t = inline(x.args[0]); d = x.opt('ButtonData'); url = None
        def find(y):
            nonlocal url
            if isinstance(y, E):
                if y.head == 'URL': url = text(y.args[0])
                for z in y.args: find(z)
        find(d)
        return f'<a href="{html.escape(url, True)}">{t}</a>' if url else t
    if h in ('Cell', 'TextData'): return inline(x.args[0])
    if h == 'OutputFormData': return html.escape(text(x.args[1]).strip('\n'))
    if h in ('BoxData', 'FormBox'): return typeset(x.args[0])
    if h in ('CounterBox', 'ValueBox'): return ''
    unhandled[h] = unhandled.get(h, 0) + 1
    return html.escape(code(x))
