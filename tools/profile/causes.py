#!/usr/bin/env python3
"""Says what the instructions of a function are for: checking bounds, saving registers, finding a record's address, and so on.

  causes.py all FILE BINARY               the whole program, in millions
  causes.py calls FILE BINARY NAME...     one call of these functions
  causes.py show FILE BINARY NAME         every executed instruction of a function, with how often one call runs it
  causes.py compare TSB BINARY TSRS BINARY NAME...    the table of research/tsrs-gap.md

FILE is a callgrind file with the addresses of instructions:
  VALGRIND_OPTS=--dump-instr=yes tools/profile/count.sh BINARY PROJECT FILE
Works on tsb, built with --symbols, and on tsrs. Needs objdump. The sorting follows registers through the code that ran, so it is
a close estimate; `show` prints what it decided for each instruction.
"""
import bisect, collections, os, re, subprocess, sys

SUB = {}
for r, names in {"rax": "eax ax al ah", "rbx": "ebx bx bl bh", "rcx": "ecx cx cl ch", "rdx": "edx dx dl dh", "rsi": "esi si sil", "rdi": "edi di dil", "rbp": "ebp bp bpl", "rsp": "esp sp spl"}.items():
    SUB[r] = r
    for n in names.split(): SUB[n] = r
for i in range(8, 16):
    SUB["r%d" % i] = "r%d" % i
    for s in "dwb": SUB["r%d%s" % (i, s)] = "r%d" % i
for i in range(16):
    for p in "xyz": SUB["%smm%d" % (p, i)] = "x%d" % i
CALLER = ["rax", "rcx", "rdx", "rsi", "rdi", "r8", "r9", "r10", "r11"] + ["x%d" % i for i in range(16)]
ARGS = ["rdi", "rsi", "rdx", "rcx", "r8", "r9", "x0", "x1"]
class I:
    __slots__ = "addr op args rd wr mem load store size target n cat why succ uses defs".split()
def regs(s): return [SUB[x] for x in re.findall(r"[a-z][a-z0-9]*", s) if x in SUB]
WIDTH = {"BYTE": 1, "WORD": 2, "DWORD": 4, "QWORD": 8, "XMMWORD": 16, "YMMWORD": 32, "OWORD": 16}
def decode(addr, text):
    x = I(); x.addr = addr; text = text.split("#")[0].strip()
    m = re.match(r"((?:rep\w* |lock |notrack |data16 |cs )*)(\S+)\s*(.*)", text); x.op = (m[1] + m[2]).strip(); a = m[3]
    x.target = None; x.rd = set(); x.wr = set(); x.mem = None; x.load = x.store = False; x.size = 0; x.cat = None; x.why = ""; x.n = 0; x.succ = []; x.uses = []; x.defs = []
    op = m[2]
    if op[0] == "j" or op == "call":
        t = re.match(r"(?:0x)?([0-9a-f]+)(?: <|$)", a); x.target = int(t[1], 16) if t else None; x.args = [a]
        mm = re.search(r"\[(.*?)\]", a)
        if mm: x.mem = mm[1]; x.load = True; x.size = 8
        if not t: x.rd |= set(regs(re.sub(r"<.*", "", a)))
        if op == "call": x.rd |= set(ARGS); x.wr |= set(CALLER)
        return x
    x.args = [p.strip() for p in re.split(r",(?![^\[]*\])", a)] if a else []
    mm = re.search(r"\[(.*?)\]", a)
    if mm and op not in ("lea", "nop"):
        x.mem = mm[1]; w = re.search(r"(\w+) PTR", a); x.size = WIDTH.get(w[1], 8) if w else 8
    if op == "nop": x.args = []; return x
    if op in ("push", "pop"):
        (x.rd if op == "push" else x.wr).update(regs(a)); return x
    if op == "ret": x.rd |= {"rax", "x0"}; return x
    nowrite = op in ("cmp", "test", "bt", "ucomisd", "comisd", "ptest", "ucomiss")
    for i, p in enumerate(x.args):
        ismem = "[" in p
        if i == 0 and not nowrite:
            if ismem:
                x.rd |= set(regs(p)); x.store = True
                if not op.startswith("mov") and not op.startswith("set") and not op.startswith("vmov"): x.load = True
            else:
                x.wr |= set(regs(p))
                pure = op.startswith(("mov", "set", "vmov", "lea", "pop", "tzcnt", "lzcnt", "bsf", "bsr", "popcnt", "pshuf", "bextr", "shlx", "shrx", "sarx", "andn", "rorx", "blsr", "cvt")) or (op == "imul" and len(x.args) == 3) or (op[0] == "v" and len(x.args) > 2)
                if not pure and not (op in ("xor", "pxor", "xorps", "sub", "pcmpeqd") and len(x.args) > 1 and p == x.args[1]): x.rd |= set(regs(p))
        else:
            if ismem and op != "lea": x.load = True
            if not (op in ("xor", "pxor", "xorps") and len(x.args) > 1 and x.args[0] == x.args[1]): x.rd |= set(regs(p))
    if op in ("mul", "div", "idiv") or (op == "imul" and len(x.args) == 1): x.rd |= {"rax", "rdx"}; x.wr |= {"rax", "rdx"}
    if op in ("cqo", "cdq", "cdqe", "cwde"): x.rd |= {"rax"}; x.wr |= {"rdx" if op in ("cqo", "cdq") else "rax"}
    if op in ("xchg", "xadd"): x.wr |= set(regs(a))
    if "movs" in op and "rep" in x.op: x.rd |= {"rsi", "rdi", "rcx"}; x.wr |= {"rsi", "rdi", "rcx"}; x.mem = "rsi"; x.load = x.store = True; x.size = 16
    return x
NOFLAGS = ("mov", "lea", "push", "pop", "nop", "set", "cmov", "vmov", "not", "shlx", "shrx", "sarx", "rorx", "pshuf", "punpck", "xorps", "por", "pxor", "pand", "call", "j", "cdq", "cqo", "bswap", "mulx")
def setsflags(x): return not x.op.startswith(NOFLAGS)
def clean(name):
    """a symbol without the hashes and suffixes that compilers add"""
    return re.sub(r"^blood\$(tsb_)?|\$[0-9a-f]{32}|_[0-9a-f]{40,}|::h[0-9a-f]{16}|\[[0-9a-f]{16}\]|\.llvm\.\d+", "", name)
def load(cg, binary):
    syms = []
    for l in subprocess.run(["nm", "-C", binary], capture_output=True, text=True).stdout.splitlines():
        p = l.split(" ", 2)
        if len(p) == 3 and p[0] and p[1] in tuple("tTwW"): syms.append((int(p[0], 16), clean(p[2])))
    syms.sort(); starts = [a for a, _ in syms]
    count = collections.Counter(); calls = collections.Counter(); addr = 0; skip = False; obj = None; objs = {}; mine = os.path.basename(binary); ok = True; cobj = None; other = 0
    def oname(s):
        m = re.match(r"\((\d+)\)(?: (.*))?$", s.strip())
        if m[2]: objs[m[1]] = m[2]
        return objs[m[1]]
    def step(s, cur): return int(s, 16) if s.startswith("0x") else cur if s == "*" else cur + int(s, 0) if s[0] in "+-" else int(s)
    for l in open(cg, errors="replace"):
        c = l[0]
        if c in "0123456789+-*":
            p = l.split(); addr = step(p[0], addr); v = int(p[2]) if len(p) > 2 else 0
            if skip: skip = False
            elif ok: count[addr] += v
            else: other += v
        elif l.startswith("calls="):
            p = l[6:].split(); t = int(p[1], 16) if p[1].startswith("0x") else step(p[1], addr); skip = True
            if cobj is None or os.path.basename(cobj) == mine: calls[t] += int(p[0])
            cobj = None
        elif l.startswith("ob="): ok = os.path.basename(oname(l[3:])) == mine
        elif l.startswith("cob="): cobj = oname(l[4:])
        elif l.startswith("fn="): cobj = None
    return count, calls, syms, starts, other
def functions(binary, want, syms):
    """want: start addresses. Yields each with its instructions."""
    dump = ["objdump", "-d", "--no-show-raw-insn", "-M", "intel"]
    if len(want) < 50:
        starts = [a for a, _ in syms]
        runs = [dump + ["--start-address=%d" % a, "--stop-address=%d" % next(x for x in starts[bisect.bisect_right(starts, a):] + [a + 65536] if x > a), binary] for a in want]
    else: runs = [dump + [binary]]
    for run in runs:
        cur = None; out = []
        for l in subprocess.Popen(run, stdout=subprocess.PIPE, text=True, errors="replace").stdout:
            if l[0] != " ":
                m = re.match(r"([0-9a-f]+) <(.*)>:", l)
                if m:
                    if cur is not None: yield cur, out
                    a = int(m[1], 16); cur = a if a in want else None; out = []
            elif cur is not None:
                m = re.match(r"\s*([0-9a-f]+):\t(.*)", l)
                if m: out.append(decode(int(m[1], 16), m[2]))
        if cur is not None: yield cur, out
PANIC = re.compile(r"panic|bounds|assert|abort|unwrap_failed|expect_failed|trap|unreachable|index_len|overflow", re.I)
BOUND = re.compile(r"bounds|index_len|slice_\w*index|out_of|slice.*fail|str_index|slice_error", re.I)
# Where `up` and the limits `lo` to `cell_lo` are in tsb's `Ast`, and in the `Ast` inside its `Checker`. They move when a field is
# added in front of them: `show` on Ast.parent and on a checker function that reads a kind has the new ones.
AST = {0x290: "up", 0x298: "up", **{0x2a0 + 4 * i: "lo" for i in range(7)}}
AST_IN_CHECKER = 0x6b0
def classify(function, ins, count, names):
    at = {x.addr: i for i, x in enumerate(ins)}
    for x in ins: x.n = count.get(x.addr, 0)
    N = len(ins)
    def ends_in_panic(i):
        """the name of the panic that this never-executed place runs into, or None"""
        for _ in range(40):
            if i is None or i >= N or ins[i].n: return None
            x = ins[i]
            if x.op == "ud2": return "trap"
            if x.op == "call":
                nm = names(x.target) if x.target else ""
                if PANIC.search(nm): return nm
            if x.op.startswith("ret"): return None
            i = at.get(x.target) if x.op == "jmp" else i + 1
        return None
    live = [i for i in range(N) if ins[i].n]
    # successors among executed instructions
    entry = set(); indirect = []
    preds = collections.Counter()
    for i in live:
        x = ins[i]
        if x.op.split()[-1] == "ret": continue
        if x.op.split()[-1] == "jmp":
            if x.target in at: x.succ = [at[x.target]]
            elif x.target is None: indirect.append(i)
            continue
        if i + 1 < N and ins[i + 1].n: x.succ.append(i + 1)
        if x.op[0] == "j" and x.target in at and ins[at[x.target]].n: x.succ.append(at[x.target])
    for i in live:
        for s in ins[i].succ: preds[s] += 1
    lone = [i for i in live if not preds[i] and i != live[0]]
    for i in indirect: ins[i].succ = lone
    # def-use, over executed code
    for i in live:
        x = ins[i]
        if x.op == "call": wr = {"rax", "rdx", "x0"}
        else: wr = x.wr
        for r in wr:
            if r == "rsp": continue
            seen = set(); todo = list(x.succ)
            while todo:
                j = todo.pop()
                if j in seen: continue
                seen.add(j); y = ins[j]
                if r in y.rd: x.uses.append((j, r)); y.defs.append((i, r))
                if r not in y.wr: todo += y.succ
    frame = any(ins[i].op == "mov" and ins[i].args[:2] == ["rbp", "rsp"] for i in live[:12])
    def stack(x): return x.mem and (re.search(r"\brsp\b", x.mem) or (frame and re.search(r"\brbp\b", x.mem)))
    first = live[0] if live else 0
    for i in live:
        x = ins[i]; op = x.op.split()[-1]
        if op in ("push", "pop") or (x.wr & {"rsp"}) or (op == "mov" and x.args[:2] == ["rbp", "rsp"]) or op == "leave": x.cat = "save"
        elif op in ("call", "ret"): x.cat = "call"
        elif op == "jmp" and x.target is not None and x.target not in at: x.cat = "call"
        elif op.startswith("nop"): x.cat = "nop"
        elif op == "jmp": x.cat = "jump"
    # checks
    for i in live:
        x = ins[i]
        if x.op[0] != "j" or x.op == "jmp": continue
        dead = None
        if x.target in at and not ins[at[x.target]].n: dead = at[x.target]
        elif i + 1 < N and not ins[i + 1].n: dead = i + 1
        if dead is None: continue
        p = ends_in_panic(dead)
        if not p: continue
        x.cat = "bounds" if BOUND.search(p) else "assert"
        for j in range(i - 1, max(-1, i - 12), -1):
            y = ins[j]
            if setsflags(y):
                if not y.cat and not (y.wr and any(ins[u].cat != x.cat for u, _ in y.uses)) and not y.store: y.cat = x.cat
                break
    def spread(cat, name):
        """what only feeds instructions of one kind belongs to it"""
        more = True
        while more:
            more = False
            for i in live:
                x = ins[i]
                if x.cat or not x.uses or x.store or x.op == "call": continue
                real = [u for u, _ in x.uses if not (x.load and x.size == 8 and ins[u].op.split()[-1] in ("call", "ret"))]
                if real and all(ins[u].cat == cat or ins[u].cat == name for u in real): x.cat = name; more = True
    spread("bounds", "bounds"); spread("assert", "assert")
    for i in live:
        x = ins[i]
        if x.cat: continue
        if stack(x): x.cat = "stack"
        elif x.op.startswith("lea") and re.search(r"\brsp\b|\brbp\b" if frame else r"\brsp\b", x.args[1]): x.cat = "stackaddr"
    def addressuse(i, r):
        y = ins[i]
        return y.mem is not None and r in regs(y.mem) and r not in regs(" ".join(a for a in y.args if "[" not in a))
    # address chains
    more = True; addr = set()
    while more:
        more = False
        for i in live:
            x = ins[i]
            if i in addr or not x.uses or x.store or x.op == "call" or (x.cat and x.cat != "stack"): continue
            u = [(j, r) for j, r in x.uses if ins[j].cat not in ("bounds", "assert")]
            if u and all(addressuse(j, r) or j in addr for j, r in u): addr.add(i); more = True
    for i in addr:
        x = ins[i]
        if x.cat: continue
        if x.load and x.size == 8: x.cat = "pointer"
        elif x.load: x.cat = "handle"
        elif x.op == "mov": x.cat = "move"
        else: x.cat = "scale"
    offset = {"Ast": 0, "Checker": AST_IN_CHECKER}.get(function[3:].split(".")[0]) if function.startswith("ts.") else None
    alive = set(live); store = set()
    for i in live if offset is not None else []:
        x = ins[i]; m = re.search(r"\+0x([0-9a-f]+)$", x.mem or "")
        what = AST.get(int(m[1], 16) - offset) if m else None
        if not what or not x.load or x.cat == "bounds" or stack(x): continue
        tests = [i] if x.op in ("cmp", "test", "sub") else [u for u, _ in x.uses if ins[u].op in ("cmp", "test", "sub")]
        store.add(i)
        for t in tests:
            store.add(t)
            if t + 1 in alive and ins[t + 1].op[0] == "j": store.add(t + 1)
    for i in store: ins[i].cat = "which store"
    for i in live:
        x = ins[i]
        if x.load and x.size == 8 and x.uses and not x.store and x.cat in (None, "pointer") and all(ins[u].store and ins[u].cat == "stack" for u, _ in x.uses):
            x.cat = "early"
            for u, _ in x.uses: ins[u].cat = "early"
    for i in live:
        x = ins[i]
        if x.cat: continue
        if x.size >= 16 or x.op.startswith(("movup", "movap", "vmov", "movdq")): x.cat = "copy"
        elif x.op == "mov" and not x.mem and x.args[1] in SUB: x.cat = "move"
        elif x.op[0] == "j" or x.op.startswith(("cmp", "test", "set", "cmov")): x.cat = "test"
        elif x.load and not x.store: x.cat = "load"
        elif x.store: x.cat = "store"
        else: x.cat = "arith"
    return live
CAUSES = [("bounds", "bounds"), ("address", "pointer handle scale"), ("which store", ""), ("registers, call", "save call"), ("read before a loop", "early"),
          ("asserts", "assert"), ("moves, stack", "move stack stackaddr"), ("rest", "test jump load store arith copy nop")]
OF = {kind: cause for cause, kinds in CAUSES for kind in kinds.split()}
class Profile:
    def __init__(p, file, binary):
        p.binary = os.path.expanduser(binary); p.count, p.calls, p.syms, p.starts, p.other = load(os.path.expanduser(file), p.binary)
        p.name = dict(p.syms)
    def sort(p, want):
        for start, ins in functions(p.binary, want, p.syms):
            live = classify(p.name[start], ins, p.count, lambda a: p.name.get(a, ""))
            causes = collections.Counter()
            for i in live: causes[OF.get(ins[i].cat, ins[i].cat)] += ins[i].n
            yield start, [ins[i] for i in live], causes
    def named(p, names):
        """one call of each function: name -> (calls, instructions, causes)"""
        want = {a: n for a, s in p.syms for n in names if p.count.get(a) and re.search(r"[.:]%s$" % re.escape(n), s)}
        out = {}
        for start, _, causes in p.sort(set(want)):
            k = p.calls[start] or 1; out[want[start]] = (p.calls[start], sum(causes.values()) / k, {c: v / k for c, v in causes.items()})
        return out
def main(mode, *args):
    p = Profile(*args[:2]); titles = [c for c, _ in CAUSES]
    if mode == "all":
        own = collections.Counter()
        for a, v in p.count.items(): own[p.starts[bisect.bisect_right(p.starts, a) - 1]] += v
        total = collections.Counter(); calls = 0
        for start, _, causes in p.sort({a for a, v in own.items() if v > 200000}): total.update(causes); calls += p.calls[start]
        for c, v in total.most_common(): print("%-20s %6.0f  %4.1f%%" % (c, v / 1e6, 100 * v / sum(total.values())))
        print("%.0f million in %.0f million calls. Smaller functions and libraries: %.0f" % (sum(total.values()) / 1e6, calls / 1e6, (sum(own.values()) + p.other - sum(total.values())) / 1e6))
    elif mode == "calls":
        for n, (calls, each, causes) in p.named(args[2:]).items(): print("%-40s %9d calls %6.1f  " % (n, calls, each) + "  ".join("%s %.1f" % (c, causes[c]) for c in titles if causes.get(c, 0) >= 0.05))
    elif mode == "show":
        for start, ins, _ in p.sort({a for a, s in p.syms if p.count.get(a) and re.search(r"[.:]%s$" % re.escape(args[2]), s)}):
            print("%s, %d calls" % (p.name[start], p.calls[start]))
            for x in ins: print("%7x %7.2f %-12s %s %s" % (x.addr, x.n / (p.calls[start] or 1), x.cat, x.op, (p.name.get(x.target) or "%x" % x.target) if x.target else ", ".join(x.args).replace(" PTR ", " ")))
    elif mode == "compare":
        a, b = p.named(args[4:]), Profile(*args[2:4]).named(args[4:])
        print("| function | calls, tsb and tsrs | tsb | tsrs | " + " | ".join(titles) + " |"); print("|---|---:|---:|---:|" + "---:|" * len(titles)); total = collections.Counter()
        for n in args[4:]:
            row = [a[n][1], b[n][1]] + [a[n][2].get(c, 0) - b[n][2].get(c, 0) for c in titles]; total.update(dict(enumerate(row)))
            print("| `%s` | %s, %s | " % (n, format(a[n][0], ","), format(b[n][0], ",")) + " | ".join("%d" % round(v) for v in row) + " |")
        print("| sum | | " + " | ".join("%d" % round(total[i]) for i in range(len(titles) + 2)) + " |")
if __name__ == "__main__":
    if len(sys.argv) < 4 or sys.argv[1] not in ("all", "calls", "show", "compare"): sys.exit(__doc__)
    main(*sys.argv[1:])
