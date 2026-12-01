"""Reader for Mathematica notebook files.

Two generations are understood:
  * version 3 and later: a Wolfram Language expression, Notebook[{Cell[...], ...}]
  * version 2.x:         a (*^ ... ^*) file of  :[font = style; flags]  cells
Both become the same list of Cell objects.
"""
import re

class S(str):
    """String literal, body still escaped exactly as in the file."""
class Y(str):
    """Symbol (or any bare token)."""
class E:
    """head[args]"""
    __slots__ = ('head', 'args')
    def __init__(self, head, args): self.head, self.args = head, args
    def __repr__(self): return f'{self.head}[{", ".join(map(repr, self.args))[:300]}]'
    def pos(self): return [a for a in self.args if not (isinstance(a, E) and a.head in ('Rule', 'RuleDelayed'))]
    def opt(self, name, default=None):
        for a in self.args:
            if isinstance(a, E) and a.head in ('Rule', 'RuleDelayed') and str(a.args[0]) == name: return a.args[1]
            if isinstance(a, E) and a.head == 'List':
                for b in a.args:
                    if isinstance(b, E) and b.head in ('Rule', 'RuleDelayed') and str(b.args[0]) == name: return b.args[1]
        return default
def head(x): return x.head if isinstance(x, E) else None
class ParseError(Exception): pass

WS = re.compile(r'(?:\s|\\\n|\(\*(?:[^*(]|\*(?!\))|\((?!\*))*\*\))+')
STR = re.compile(r'"((?:[^"\\]|\\.)*)"', re.S)
NUM = re.compile(r'(\d+\^\^[0-9a-zA-Z.]+|\d+\.?\d*|\.\d+)(?:``?[-+]?[\d.]*)?(?:\*\^([-+]?\d+))?')
SYM = re.compile(r'(?:[A-Za-z$`]|\\\[[A-Za-z]+\])(?:[A-Za-z0-9$`]|\\\[[A-Za-z]+\])*')
OPS = re.compile(r'->|:>|:=|===|=!=|==|!=|<=|>=|<>|&&|\|\||/\.|//|/@|@@|;;|\*\*|__|[-+*/^=<>&|;@!.?:#%_,~\']')
BP = {'->':10,':>':10,':=':5,'=':5,';':3,'&':8,'||':20,'&&':21,'==':25,'!=':25,'===':25,'=!=':25,'<':25,'>':25,'<=':25,'>=':25,
      '/.':9,'//':7,'+':30,'-':30,'*':40,'/':41,'.':45,'^':60,'<>':55,'@':70,'@@':69,'/@':69,'|':15,';;':27,'?':75,':':14,'**':42,'~':50}
RIGHT = {'->', ':>', '^', '=', ':='}

class Parser:
    def __init__(self, s, i=0): self.s, self.i = s, i
    def ws(self):
        m = WS.match(self.s, self.i)
        if m: self.i = m.end()
    def err(self, what): raise ParseError(f'{what} at {self.i}: {self.s[self.i:self.i+50]!r}')
    def expr(self, bp=0):
        left = self.prefix()
        while True:
            self.ws()
            if self.s.startswith('[', self.i):
                self.i += 1; left = E(str(left) if isinstance(left, Y) else left, self.seq(']')); continue
            m = OPS.match(self.s, self.i)
            if not m:
                if bp < 40 and self.i < len(self.s) and (self.s[self.i] in '"({' or self.s[self.i].isalnum()):
                    left = E('Times', [left, self.expr(40)]); continue
                return left
            op = m[0]
            if op == ',' : return left
            if op == '&' or op == ';' or (op == '!' ) or op == "'":
                if op == '!' and bp > 70: return left
                if BP.get(op, 70) <= bp: return left
                self.i = m.end()
                if op == ';':
                    self.ws()
                    if self.i >= len(self.s) or self.s[self.i] in ')]},': left = E('Compound', [left]); continue
                    left = E('Compound', [left, self.expr(3)]); continue
                left = E('Function' if op == '&' else 'Post' + op, [left]); continue
            if op in ('_', '__', '#', '%'):
                if bp >= 80: return left
                self.i = m.end(); left = Y(f'{left}{op}'); continue
            p = BP.get(op)
            if p is None: self.err('operator ' + op)
            if p <= bp: return left
            self.i = m.end()
            right = self.expr(p - 1 if op in RIGHT else p)
            left = E({'->': 'Rule', ':>': 'RuleDelayed', '+': 'Plus', '-': 'Minus', '*': 'Times', '/': 'Divide', '^': 'Power'}.get(op, 'Op' + op), [left, right])
    def prefix(self):
        self.ws(); s, i = self.s, self.i
        if i >= len(s): self.err('end of file')
        c = s[i]
        if c == '"':
            m = STR.match(s, i)
            if not m: self.err('string')
            self.i = m.end(); return S(m[1])
        if c == '{': self.i += 1; return E('List', self.seq('}'))
        if s.startswith('\\(', i): self.i += 2; return self.linear()
        if s.startswith('\\!', i): self.i += 2; return self.prefix()
        if s.startswith('\\*', i): self.i += 2; return self.expr(60)
        if c == '(':
            self.i += 1; x = self.expr(); self.ws()
            if not s.startswith(')', self.i): self.err('expected )')
            self.i += 1; return x
        m = NUM.match(s, i)
        if m:
            self.i = m.end()
            if '^^' in m[1]: b, d = m[1].split('^^'); return float(int(d, int(b)))
            return float(m[1]) * 10.0 ** int(m[2] or 0)
        m = SYM.match(s, i)
        if m: self.i = m.end(); return Y(m[0])
        if s.startswith('<<', i): self.i += 2; return E('Get', [self.expr(60)])
        if c in '-+!':
            self.i += 1; x = self.expr(50 if c != '!' else 22)
            if c == '-': return -x if isinstance(x, float) else E('Neg', [x])
            return x if c == '+' else E('Not', [x])
        m = re.compile(r'#+\d*|%+\d*|_+[A-Za-z]*').match(s, i)
        if m: self.i = m.end(); return Y(m[0])
        self.err('unexpected')
    def seq(self, close):
        out = []
        while True:
            self.ws()
            if self.s.startswith(close, self.i): self.i += len(close); return out
            if self.s.startswith(',', self.i): self.i += 1; out.append(Y('Null')) if not out else None; continue
            out.append(self.expr()); self.ws()
            if self.s.startswith(',', self.i): self.i += 1
            elif not self.s.startswith(close, self.i): self.err('expected ' + close)

    # ---- linear box syntax:  \( a\^2 + x\/y \)
    LT = re.compile(r'\(\*.*?\*\)|[A-Za-z$][A-Za-z0-9$`]*(?:_+[A-Za-z0-9$]+)*|`|\d+\.?\d*(?:``?[\d.]*)?|\.\d+|\\\[[A-Za-z]+\]|\\:[0-9a-fA-F]{4}|\\\.[0-9a-fA-F]{2}|\\[0-7]{3}|'
                    r'===|=!=|->|:>|:=|==|!=|<=|>=|&&|\|\||//\.|//|/\.|/@|/;|@@|;;|\+\+|--|\+=|-=|<<|>>|\*\^|___?|\.\.\.?|.', re.S)
    def linear(self):
        row = self.linrow(); return row[0] if len(row) == 1 and not (row and isinstance(row[0], Y) and row[0].startswith('\n')) else E('RowBox', [E('List', row)])
    def linrow(self):
        s = self.s; out = []
        def operand():
            while True:
                m = re.compile(r'\\\n\s*|\s+').match(s, self.i)
                if not m: break
                self.i = m.end()
            x = self.linatom()
            return x
        while True:
            if self.i >= len(s): self.err('end inside \\(')
            if s.startswith('\\)', self.i): self.i += 2; return out
            m = re.compile(r'\\\n[ \t]*').match(s, self.i)
            if m: self.i = m.end(); continue
            m = re.compile(r'[ \t]*\n[ \t]*').match(s, self.i)
            if m:
                ind = len(m[0]) - m[0].rfind('\n') - 1
                self.i = m.end(); out.append(Y('\n' + ' ' * max(0, ind - 4))); continue
            if s[self.i] in ' \t': self.i += 1; out.append(Y('~')); continue   # insignificant, shown as a space in code
            two = s[self.i:self.i+2]
            if two in ('\\^', '\\_', '\\/', '\\&', '\\+', '\\%'):
                self.i += 2
                while out and isinstance(out[-1], Y) and (out[-1] == '~' or out[-1].startswith('\n')): out.pop()
                base = out.pop() if out else S('')
                b = operand()
                h = {'\\^': 'SuperscriptBox', '\\_': 'SubscriptBox', '\\/': 'FractionBox', '\\&': 'OverscriptBox', '\\+': 'UnderscriptBox'}.get(two)
                if two == '\\%':
                    if head(base) == 'SubscriptBox': out.append(E('SubsuperscriptBox', base.args + [b]))
                    elif head(base) == 'SuperscriptBox': out.append(E('SubsuperscriptBox', [base.args[0], b, base.args[1]]))
                    elif head(base) == 'UnderscriptBox': out.append(E('UnderoverscriptBox', base.args + [b]))
                    elif head(base) == 'OverscriptBox': out.append(E('UnderoverscriptBox', [base.args[0], b, base.args[1]]))
                    elif head(base) == 'SqrtBox': out.append(E('RadicalBox', base.args + [b]))
                    else: out.append(E('SuperscriptBox', [base, b]))
                else: out.append(E(h, [base, b]))
                continue
            if two == '\\@': self.i += 2; out.append(E('SqrtBox', [operand()])); continue
            out.append(self.linatom())
    def linatom(self):
        s = self.s
        if s.startswith('\\(', self.i): self.i += 2; return self.linear()
        if s.startswith('\\!', self.i): self.i += 2; return self.linatom()
        if s.startswith('\\*', self.i): self.i += 2; self.ws(); return self.expr(60)
        if s.startswith('\\@', self.i): self.i += 2; return E('SqrtBox', [self.linatom()])
        if s.startswith('\\`', self.i): self.i += 2; return Y('')
        if s.startswith('\\n', self.i): self.i += 2; return S('\\n')
        if s.startswith('\\t', self.i): self.i += 2; return S('  ')
        if s.startswith('\\ ', self.i): self.i += 2; return S(' ')
        m = STR.match(s, self.i)
        if m: self.i = m.end(); return S('\\"' + m[1] + '\\"')
        m = re.compile(r'\\[<>,;]').match(s, self.i)
        if m: self.i = m.end(); return S('')
        if s.startswith('TraditionalForm`', self.i): self.i += 16; return Y('')
        if s.startswith('StandardForm`', self.i): self.i += 13; return Y('')
        m = self.LT.match(s, self.i); self.i = m.end()
        return S(m[0])

# ---------------------------------------------------------------- characters
NAMED = dict(Rule='→', RuleDelayed='⧴', NoBreak='', InvisibleSpace='', VeryThinSpace='\u200a', ThinSpace='\u2009', MediumSpace=' ', ThickSpace=' ',
  IndentingNewLine='\n', NewLine='\n', RightSkeleton='»', LeftSkeleton='«', SkeletonIndicator='-', LeftDoubleBracket='⟦', RightDoubleBracket='⟧', Degree='°',
  GraySquare='■', FilledSquare='■', FilledSmallSquare='▪', EmptySquare='□', LessEqual='≤', GreaterEqual='≥', NotEqual='≠', Equal='⩵', Ellipsis='…', Copyright='©',
  Hyphen='-', Cross='×', Times='×', PartialD='∂', Sum='∑', Product='∏', Integral='∫', DifferentialD='ⅆ', Sqrt='√', Infinity='∞', ExponentialE='ⅇ', ImaginaryI='ⅈ',
  Alpha='α', Beta='β', Gamma='γ', Delta='δ', Epsilon='ϵ', CurlyEpsilon='ε', Zeta='ζ', Eta='η', Theta='θ', CurlyTheta='ϑ', Iota='ι', Kappa='κ', Lambda='λ', Mu='μ', Nu='ν', Xi='ξ',
  Pi='π', Rho='ρ', Sigma='σ', Tau='τ', Upsilon='υ', Phi='ϕ', CurlyPhi='φ', Chi='χ', Psi='ψ', Omega='ω', CapitalGamma='Γ', CapitalDelta='Δ', CapitalTheta='Θ',
  CapitalLambda='Λ', CapitalSigma='Σ', CapitalPhi='Φ', CapitalPsi='Ψ', CapitalOmega='Ω', CapitalPi='Π', Dash='–', LongDash='—', Bullet='•', Null='', Element='∈',
  And='∧', Or='∨', Not='¬', Prime='′', RightArrow='→', LeftArrow='←', Continuation='⋱', SpanFromLeft='', AliasDelimiter='', InvisibleTimes='\u2062', InvisibleComma='',
  NonBreakingSpace='\u00a0', OpenCurlyQuote='‘', CloseCurlyQuote='’', OpenCurlyDoubleQuote='“', CloseCurlyDoubleQuote='”', LineSeparator='\n', ParagraphSeparator='\n\n')
unknown_chars = {}
def plain_embedded(t):
    """Box markup left inside message strings, \\!\\(\\*ButtonBox[...]\\) , reduced to its visible text."""
    for _ in range(4):
        if '\\!\\(' not in t: break
        t = re.sub(r'\\!\\\(\\\*\w+Box\[\\?"((?:[^"\\]|\\[^"])*)\\?"(?:(?!\\!\\\().)*?\]\\\)', r'\1', t, flags=re.S)
        t = re.sub(r'\\!\\\(((?:(?!\\!?[()]).)*)\\\)', lambda m: re.sub(r'\\[(),]|\\ ', ' ', m[1]), t, flags=re.S)
        u = re.sub(r'\\\(((?:(?!\\[()]).)*)\\\)', r'\1', t, flags=re.S) if '\\!\\(' in t else t
        t = u
    return t
ESC = re.compile(r'\\(\n|\[([A-Za-z]+)\]|:([0-9a-fA-F]{4})|\.([0-9a-fA-F]{2})|([0-7]{3})|.)', re.S)
def text(raw, keep_embedded=False):
    """Decode a string literal to plain text."""
    if '\\!' in raw and not keep_embedded:
        out, i = '', 0
        for m in re.finditer(r'\\!\s*(?=\\\(|\\\*)', raw):
            if m.start() < i: continue
            try:
                inner = raw.replace('\\\\', '\\') if False else raw
                p = Parser(inner, m.end()); b = p.linatom()
            except (ParseError, IndexError): continue
            from boxes import code
            out += text(raw[i:m.start()], True) + code(b); i = p.i
        return out + text(raw[i:], True)
    def f(m):
        a = m[1]
        if a == '\n': return ''
        if m[2]:
            if m[2] not in NAMED: unknown_chars[m[2]] = unknown_chars.get(m[2], 0) + 1
            return NAMED.get(m[2], f'[{m[2]}]')
        if m[3]: return chr(int(m[3], 16))
        if m[4]: return chr(int(m[4], 16))
        if m[5]: return bytes([int(m[5], 8) & 255]).decode('mac_roman')
        return {'n': '\n', 't': '\t', '<': '', '>': '', '"': '"', '\\': '\\', 'r': '\n'}.get(a, '\\' + a if a in '()' else a)
    return plain_embedded(ESC.sub(f, raw))

# ---------------------------------------------------------------- notebooks
class Cell:
    def __init__(self, style, content, opts=None, kind='v3', depth=0, raw=''):
        self.style, self.content, self.opts, self.kind, self.depth, self.raw = style, content, opts, kind, depth, raw
        self.error = None

def skip_bracket(s, i):
    """i just past an opening [ ; return index just past its match."""
    d = 1; tok = re.compile(r'"(?:[^"\\]|\\.)*"|[\[\]]', re.S)
    for m in tok.finditer(s, i):
        if m[0] == '[': d += 1
        elif m[0] == ']':
            d -= 1
            if not d: return m.end()
    return len(s)

def read_v3(s):
    start = re.search(r'^Notebook\[\{', s, re.M) or re.search(r'Notebook\[\{', s)
    out = []; i = start.end(); problems = []
    tok = re.compile(r'Cell\[CellGroupData\[\{|Cell\[|\}\s*,\s*(?:Open|Closed|\{[\d, ]*\})\s*\]\s*(?:,\s*[^\]\[]*)?\]|\}')
    depth = 0
    while True:
        m = tok.search(s, i)
        if not m: problems.append('file ends before the notebook is closed'); break
        gap = s[i:m.start()].strip(' ,\n\t')
        if gap: problems.append(f'unread text between cells: {gap[:80]!r}')
        if m[0] == 'Cell[CellGroupData[{': depth += 1; i = m.end(); continue
        if m[0] == 'Cell[':
            p = Parser(s, m.start())
            try:
                x = p.expr(); i = p.i
                if head(x) != 'Cell': raise ParseError('not a cell')
                pos = x.pos(); style = str(pos[1]) if len(pos) > 1 and isinstance(pos[1], (S, Y)) else ''
                out.append(Cell(text(style), pos[0] if pos else S(''), x, 'v3', depth, s[m.start():i]))
            except (ParseError, RecursionError) as e:
                i = skip_bracket(s, m.end()); raw = s[m.start():i]
                st = re.findall(r'"([A-Z][A-Za-z]+)"', raw)
                c = Cell(st[-1] if st else 'Unknown', S(''), E('Cell', []), 'v3', depth, raw); c.error = str(e); out.append(c)
            continue
        if m[0] == '}': break
        depth -= 1; i = m.end()
    return out, problems

def read_v2(s):
    out, problems, depth = [], [], 0
    body = s[s.index('(*^') + 3:]
    parts = re.split(r'^:\[font = ', body, flags=re.M)
    end = re.search(r'\n\^\*\)\s*$', parts[-1])
    if not end: problems.append('no closing ^*) : file may be truncated')
    else: parts[-1] = parts[-1][:end.start()]
    for part in parts[1:]:
        m = re.match(r'([^\]]*)\]\n?', part)
        if not m: problems.append(f'unreadable cell header {part[:60]!r}'); continue
        flags = [f.strip() for f in m[1].split(';')]; style = flags[0].split(',')[0].strip()
        c = Cell(style, part[m.end():].rstrip('\n'), flags, 'v2', depth, part)
        if 'startGroup' in m[1]: depth += 1
        depth = max(0, depth - m[1].count('endGroup'))
        out.append(c)
    return out, problems

def load(path):
    b = open(path, 'rb').read()
    return b
def sniff(b):
    if b[:4] == b'8BPS': return 'psd'
    if b[:3] == b'GIF': return 'gif'
    if b[:14] == b'%!PS-Adobe-3.0': return 'ps'
    h = b[:200000]
    if b'(*^' in b[:300] and b'::[' in b[:2000]: return 'v2'
    if re.search(rb'(^|[\r\n])Notebook\[\{', b): return 'v3'
    if re.match(rb'\s*(\{|\w+ ?=|DEF )', h) or h.lstrip().startswith(b'DEF'): return 'data'
    return 'source'
def decode(b, kind):
    t = b.decode('mac_roman' if kind in ('v2', 'v3', 'source', 'data', 'ps') else 'latin1')
    return t.replace('\r\n', '\n').replace('\r', '\n')
def read(path):
    b = load(path); k = sniff(b)
    if k == 'v3': return k, *read_v3(decode(b, k))
    if k == 'v2': return k, *read_v2(decode(b, k))
    return k, None, []
