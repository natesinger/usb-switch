import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from sexp import parse, find, find_all
lib_dir, libname, names = sys.argv[1], sys.argv[2], sys.argv[3:]
tree = parse(open(os.path.join(lib_dir, libname + '.kicad_sym')).read())[0]
syms = {s[1]: s for s in find_all(tree, 'symbol')}
for n in names:
    s = syms[n]
    ext = find(s, 'extends')
    props = {p[1]: p[2] for p in find_all(s, 'property')}
    print('==', libname + ':' + n, 'extends=' + (ext[1] if ext else '-'), '| FP:', props.get('Footprint'), '|', (props.get('Description') or '')[:110])
    base = syms[ext[1]] if ext else s
    for u in find_all(base, 'symbol'):
        pins = []
        for p in find_all(u, 'pin'):
            at = find(p, 'at'); nm = find(p, 'name'); num = find(p, 'number')
            hide = any(x == 'hide' for x in p) or (find(p, 'hide') is not None and find(p, 'hide')[1] == 'yes')
            pins.append('%s:%s(%s%s)' % (num[1], nm[1], p[1], ',H' if hide else ''))
        if pins:
            print('  ', u[1], ' '.join(pins))
