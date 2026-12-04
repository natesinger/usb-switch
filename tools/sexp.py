"""Minimal S-expression reader/writer for KiCad files."""
import re

_tok = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))', re.S)


class Sym(str):
    """Bare (unquoted) atom."""


def parse(text):
    stack, cur = [], []
    for m in _tok.finditer(text):
        lp, rp, qs, atom = m.groups()
        if lp:
            stack.append(cur)
            cur = []
        elif rp:
            done = cur
            cur = stack.pop()
            cur.append(done)
        elif qs is not None:
            cur.append(qs.replace('\\"', '"').replace('\\\\', '\\'))
        elif atom is not None:
            cur.append(Sym(atom))
    return cur


def dump(node, indent=0):
    pad = '\t' * indent
    if isinstance(node, list):
        simple = all(not isinstance(x, list) for x in node)
        if simple:
            return pad + '(' + ' '.join(_atom(x) for x in node) + ')'
        head = []
        rest = []
        for x in node:
            if not rest and not isinstance(x, list):
                head.append(_atom(x))
            else:
                rest.append(x)
        out = pad + '(' + ' '.join(head)
        for x in rest:
            if isinstance(x, list):
                out += '\n' + dump(x, indent + 1)
            else:
                out += ' ' + _atom(x)
        return out + '\n' + pad + ')'
    return pad + _atom(node)


def _atom(x):
    if isinstance(x, Sym):
        return str(x)
    if isinstance(x, bool):
        return 'yes' if x else 'no'
    if isinstance(x, (int, float)):
        return fmt(x)
    s = str(x).replace('\\', '\\\\').replace('"', '\\"')
    return '"' + s + '"'


def fmt(v):
    if isinstance(v, int):
        return str(v)
    s = ('%.4f' % v).rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


def find(node, key):
    for x in node:
        if isinstance(x, list) and x and x[0] == key:
            return x
    return None


def find_all(node, key):
    return [x for x in node if isinstance(x, list) and x and x[0] == key]
