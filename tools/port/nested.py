#!/usr/bin/env python3
"""Finds, and with --fix rewrites, calls that `blood check` accepts while a callee is a stub and refuses once it has a body.

usage: tools/port/nested.py [--fix] src/check/yourfile.blood[:line] ...

  c.type_flags(c.get_apparent_type(t))   a read of `c` around a call that takes `mut c` (live_view)
                                         becomes { let x = c.get_apparent_type(t); c.type_flags(x) }
  c.instantiate_type(t, c.any_mapper)    a field of `c` passed beside `mut c` (aliased_call_arguments)
                                         becomes c.instantiate_type(t, c.any_mapper.clone())
"""
import glob, re, sys

sig = {}
for f in glob.glob('src/**/*.blood', recursive=True):
    for m in re.finditer(r'fn Checker\.(\w+)(?:<[^>]*>)?\(\s*(mut c|c): Checker', open(f).read()):
        sig[m.group(1)] = m.group(2) == 'mut c'
    for m in re.finditer(r'fn Ast\.(\w+)(?:<[^>]*>)?\(\s*(mut a|a): Ast', open(f).read()):
        sig['a.' + m.group(1)] = m.group(2) == 'mut a'

def close(s, i):
    """The index of the bracket that closes the one at i, stepping over strings."""
    d, j = 0, i
    while j < len(s):
        ch = s[j]
        if ch == '"':
            j += 1
            while j < len(s) and s[j] != '"': j += 2 if s[j] == '\\' else 1
        elif ch in '([{': d += 1
        elif ch in ')]}':
            d -= 1
            if d == 0: return j
        j += 1
    return len(s) - 1

def one(text, lines):
    """The first replacement to make: (start, end, new text)."""
    for m in re.finditer(r'\bc\.((?:a\.)?\w+)\(', text):
        name = m.group(1)
        if name not in sig: continue
        line_start = text.rfind('\n', 0, m.start()) + 1
        if '//' in text[line_start:m.start()]: continue
        if lines and text.count('\n', 0, m.start()) + 1 not in lines: continue
        a, b = m.end() - 1, close(text, m.end() - 1)
        args = text[a:b]
        if not sig[name]:
            for n in re.finditer(r'\bc\.((?:a\.)?\w+)\(', args):
                if not sig.get(n.group(1)): continue
                before = args[1:n.start()]
                # Lifting out of a closure, a block or the right side of `&&` would change whether the call happens.
                if re.search(r'\{|&&|\|\|', before): continue
                e = close(args, n.end() - 1) + 1
                if '\n' in args[:e]: continue
                inner = args[n.start():e]
                return m.start(), b + 1, '{ let x = ' + inner + '; ' + text[m.start():a] + args[:n.start()] + 'x' + args[e:] + ') }'
        else:
            for n in re.finditer(r'\bc\.(\w+)(?=[,)]|$)', args):
                before = args[:n.start()]
                if before.rstrip()[-1:] not in ('(', ',') or before.count('(') - before.count(')') != 1 or '{' in before: continue
                return a + n.start(), a + n.end(), n.group() + '.clone()'
    return None

args = sys.argv[1:]
fix = '--fix' in args
for arg in args:
    if arg == '--fix': continue
    f, _, at = arg.partition(':')
    lines = {int(x) for x in at.split(',')} if at else None
    text = open(f).read()
    while (r := one(text, lines)):
        print(f'{f}:{text.count(chr(10), 0, r[0]) + 1}: {text[r[0]:r[1]][:110]}')
        text = text[:r[0]] + r[2] + text[r[1]:]
    if fix: open(f, 'w').write(text)
