"""Copy the cleared original files into archive/ and record their original names, dates and checksums.
   python3 tools/archive.py --check     only report what would be copied
   python3 tools/archive.py             copy"""
import os, re, sys, csv, time, shutil, hashlib
SRC = os.environ.get('NOTEBOOKS', os.path.expanduser('~/MathematicNotebooks')); P = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EX = re.compile('(?:' + '|'.join(l.strip() for l in open(f'{P}/exclude.txt') if l.strip() and l[0] != '#') + ')$')
rows, seen = [], {}
for d, ds, fs in os.walk(SRC):
    ds[:] = sorted(x for x in ds if not x.startswith(('_', '.')))
    for f in sorted(fs):
        rel = os.path.relpath(os.path.join(d, f), SRC)
        if f.startswith(('.', 'Icon\r')) or rel == 'GLOSSARY.md' or EX.search(rel): continue
        new = rel.replace(':', '-'); p = os.path.join(SRC, rel)
        assert new.lower() not in seen, ('names collide on some systems', rel, seen[new.lower()]); seen[new.lower()] = rel
        assert not re.search(r'[<>"|?*\\]|[ .](?:/|$)', new), ('not a valid Windows name', rel)
        rows.append([new, rel, time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(os.path.getmtime(p))), os.path.getsize(p), hashlib.sha256(open(p, 'rb').read()).hexdigest()])
        if '--check' not in sys.argv:
            os.makedirs(os.path.dirname(f'{P}/archive/{new}'), exist_ok=True); shutil.copyfile(p, f'{P}/archive/{new}')
if '--check' not in sys.argv:
    with open(f'{P}/archive/manifest.csv', 'w', newline='') as h: w = csv.writer(h); w.writerow(['file', 'original path', 'file date', 'bytes', 'sha256']); w.writerows(rows)
print(len(rows), 'files', sum(r[3] for r in rows) // 1024, 'KB')
