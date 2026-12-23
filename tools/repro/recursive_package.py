#!/usr/bin/env python3
"""Writes a Blood package of mutually recursive methods, to time `blood` on code shaped like the checker.

usage: recursive_package.py OUT [METHODS]      (default 2500 methods, 12 files, one namespace)
then:  cd OUT && blood build --dev -o /tmp/x; edit a function in src/f3.blood; time blood build --dev -o /tmp/x
"""
import os, random, sys

out, n = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 2500
files, kinds, r = 12, 400, random.Random(7)
os.makedirs(f"{out}/src", exist_ok=True)
with open(f"{out}/package.blood", "w") as f:
    f.write('Package {\n    name: "big"\n    entry: "ts.main"\n    caps: [.Stdio]\n}\n')
core = ['namespace ts', '', '@derive(Copy, Eq) @repr(u16) pub enum Kind {'] + [f'    K{i}' for i in range(kinds)] + ['}', '''
@derive(Copy, Eq) pub struct Node { pub id: u32 }
@derive(Copy, Eq) pub struct Type { pub id: u32 }
@derive(Copy) pub struct Links { pub ty: u32, pub flags: u32, pub sym: u32 }
pub struct Program { pub kinds: Vec<Kind>, pub first: Vec<u32>, pub next: Vec<u32>, pub parent: Vec<u32>, pub names: Vec<str> }
pub struct Checker { pub p: view Program, pub links: Vec<Links>, pub type_flags: Vec<u32>, pub members: Vec<Vec<u32>>, pub depth: u32, pub diags: Vec<str> }
pub fn Checker.kind(c: Checker, n: Node) -> Kind { c.p.kinds[n.id.to_u64()] }
pub fn Checker.child(c: Checker, n: Node) -> Node { Node { id: c.p.first[n.id.to_u64()] } }
pub fn Checker.sibling(c: Checker, n: Node) -> Node { Node { id: c.p.next[n.id.to_u64()] } }
pub fn Checker.parent(c: Checker, n: Node) -> Node { Node { id: c.p.parent[n.id.to_u64()] } }
pub fn Checker.new_type(mut c: Checker, f: u32) -> Type {
    c.type_flags.push(f)
    c.members.push([])
    Type { id: c.type_flags.len().to_u32() }
}
pub fn main() needs { std.sys.Stdio } fails { std.sys.IoError } {
    let p = Program { kinds: [], first: [], next: [], parent: [], names: [] }
    for i in 0u32..1000 { p.kinds.push(.K1); p.first.push((i * 2 + 1) % 1000); p.next.push((i + 1) % 1000); p.parent.push(i / 2); p.names.push("n$i") }
    let c = Checker { p, links: [], type_flags: [], members: [], depth: 0, diags: [] }
    for _ in 0..1000 { c.links.push(Links { ty: 0, flags: 0, sym: 0 }) }
    let acc: u32 = 0
    for i in 0u32..1000 { acc = acc.wrapping_add(c.check_0(Node { id: i }).id) }
    std.sys.Stdio.write_out("$acc ${c.type_flags.len()}\\n")?
}
''']
with open(f"{out}/src/core.blood", "w") as f:
    f.write("\n".join(core))


def fn(i):
    L = []
    cs = [r.randrange(n) for _ in range(5)]
    form = i % 5
    L.append(f'pub fn Checker.check_{i}(mut c: Checker, n: Node) -> Type {{')
    L.append('    if c.depth > 6 { return Type { id: 0 } }')
    L.append('    let i = n.id.to_u64()')
    if form == 0:
        L += ['    if c.links[i].ty != 0 { return Type { id: c.links[i].ty } }', '    c.depth += 1', '    let t = match c.kind(n) {']
        for j in range(5): L.append(f'        .K{(i + j * 7) % kinds} | .K{(i + j * 7 + 1) % kinds} => c.check_{cs[j]}(c.child(n)),')
        L += ['        _ => c.new_type(1),', '    }', '    c.depth -= 1', '    c.links[i].ty = t.id', '    t']
    elif form == 1:
        L += ['    c.depth += 1', '    let acc: u32 = 0', '    let k = c.child(n)', '    let count: u32 = 0', '    while k.id != 0 && count < 3 {',
              f'        let t = c.check_{cs[0]}(k)', '        acc = acc.wrapping_mul(31).wrapping_add(t.id)', '        k = c.sibling(k)', '        count += 1', '    }',
              '    c.depth -= 1', f'    if acc > {i} {{ c.check_{cs[1]}(c.parent(n)) }} else {{ c.new_type(acc) }}']
    elif form == 2:
        L += [f'    if c.kind(n) is .K{i % kinds} | .K{(i + 9) % kinds} {{', f'        c.diags.push("error {i} at ${{n.id}}: type ${{c.p.names[i]}} is not assignable")', '        return Type { id: 0 }', '    }',
              '    c.depth += 1', f'    let a = c.check_{cs[0]}(c.child(n))', f'    let b = c.check_{cs[1]}(c.sibling(n))', '    c.depth -= 1',
              '    c.links[i].flags |= a.id & 3', '    if a == b { return a }', '    c.new_type(a.id | b.id)']
    elif form == 3:
        L += ['    let list: Vec<u32> = []', '    let k = c.child(n)', '    while k.id != 0 && list.len() < 4 {', '        list.push(k.id)', '        k = c.sibling(k)', '    }', '    c.depth += 1',
              '    for x in list {', f'        let t = c.check_{cs[0]}(Node {{ id: x }})', f'        if t.id == {i} {{ c.depth -= 1; return c.check_{cs[1]}(n) }}', '    }', '    c.depth -= 1', '    let r = c.new_type(list.len().to_u32())',
              '    c.members[r.id.to_u64() - 1] = move list', '    r']
    else:
        L += ['    c.depth += 1', '    let r = Type { id: 0 }']
        for j in range(3): L += [f'    if c.links[i].flags & {1 << (j + 3)} != 0 {{', f'        r = c.check_{cs[j]}(c.parent(n))', f'    }} else if c.kind(n) == .K{(i * 3 + j) % kinds} {{', f'        r = c.check_{cs[4]}(n)', '    }']
        L += ['    c.depth -= 1', '    c.links[i].sym = r.id', '    r']
    L += ['}', '']
    return '\n'.join(L)


per = -(-n // files)
for k in range(files):
    with open(f"{out}/src/f{k}.blood", "w") as f:
        f.write("namespace ts\n\n" + "\n".join(fn(i) for i in range(k * per, min(n, (k + 1) * per))))
