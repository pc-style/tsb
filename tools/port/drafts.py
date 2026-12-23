"""Collects the drafted checker functions that compile, so that they can stand in for `todo` stubs.

usage: python3 tools/port/drafts.py          redraft, and write tools/port/drafts.txt
       python3 tools/port/drafts.py use      put drafts.txt into src/check/stubs_gen.blood, less what newer code breaks;
                                             `DRAFTS=1 tools/port/stubs.sh` does this, and a plain `stubs.sh` undoes it

A draft here passed `blood check` and lowering, and nobody has compared it with the Go source. A function leaves the stubs, draft or
not, when a file under src defines it.
"""
import collections
import os
import re
import shutil
import subprocess
import sys

ROOT = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True).stdout.strip()
POOL = f"{ROOT}/tools/port/drafts.txt"
STUBS = "src/check/stubs_gen.blood"
SCRATCH = "/tmp/drafts-tree"
ENV = dict(os.environ, PATH=os.path.expanduser("~/.blood/bin") + ":" + os.environ["PATH"])
FN = re.compile(r"^pub fn (Checker\.\w+)\(.*\{$", re.M)

FIXES = [
    (r"\bc\.compiler_options\b", "c.options"),
    (r"\bc\.program\b", "c.p"),
    (r"\bc\.(assignable|subtype|strict_subtype|comparable|identity)_relation\b", lambda m: "Relation." + "".join(w.capitalize() for w in m[1].split("_"))),
    (r"Atom \{ i: 0 \}", "Atom.EMPTY"),
    (r"(?<=[\[, (])c\.a\.str\((\w+)\)(?=[\], ])", r"c.str(\1)"),
    (r"\bnew_symbol_table\(\)", "c.a.new_table()"),
    (r"\bcommonjs_module_indicator\b", "common_js_module_indicator"),
    (r"^(\s*)// @ts.*\n", ""),
]


def functions(text):
    """The top-level `pub fn Checker.x` items: name to (header without the brace, whole text)."""
    out = {}
    for m in FN.finditer(text):
        end = text.find("\n}\n", m.end())
        if end >= 0:
            out[m[1]] = (m[0][:-2], text[m.start():end + 2])
    return out


def stub_lines(tree):
    return open(f"{tree}/{STUBS}").read().split("\n")


def header(line):
    """The signature of a stub's line."""
    return re.sub(r" \{ (c\.was_canceled = true; )?todo\(.*", "", line)


def merge(tree, pool):
    """Puts each draft in the place of the stub with the same signature."""
    used, out = 0, []
    for line in stub_lines(tree):
        m = re.match(r"pub fn (Checker\.\w+)\(", line)
        body = pool.get(m[1]) if m else None
        if body and header(line) == body[0]:
            out.append(body[1])
            used += 1
        else:
            out.append(line)
    open(f"{tree}/{STUBS}", "w").write("\n".join(out))
    return used


def captures(body):
    """Whether a closure that gets `mut c` uses a local or parameter of the function around it, which Blood refuses."""
    for m in re.finditer(r"\{ mut c((?:, (?:move )?\w+)*) =>", body):
        depth, end = 0, m.start()
        while end < len(body):
            depth += {"{": 1, "}": -1}.get(body[end], 0)
            end += 1
            if depth == 0:
                break
        inner, outer = body[m.end():end], body[:m.start()] + body[end:]
        outside = set(re.findall(r"\blet (\w+)|(?:^|[(,] )(?:mut |move )?(\w+): |\bfor (\w+) in", outer, re.M))
        names = {x for group in outside for x in group if x} | set(re.findall(r"\((?:mut c: Checker, )?(\w+): ", outer))
        own = set(re.findall(r"\w+", m[1])) | {"c", "mut", "move"} | set(re.findall(r"\blet (\w+)|\bfor (\w+) in", inner) and [x for g in re.findall(r"\blet (\w+)|\bfor (\w+) in", inner) for x in g if x])
        if any(re.search(rf"(?<![.\w]){n}\b(?!:)", inner) for n in names - own):
            return True
    return False


def read_pool():
    return functions(open(POOL).read()) if os.path.exists(POOL) else {}


def blood(*args):
    # Always from an empty store: with this many changed functions an old one takes minutes.
    shutil.rmtree("/tmp/drafts-db", ignore_errors=True)
    r = subprocess.run(["blood", "--db", "/tmp/drafts-db", *args], cwd=SCRATCH, env=ENV, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def redraft():
    drafts = "/tmp/drafts-raw"
    shutil.rmtree(drafts, ignore_errors=True)
    subprocess.run([f"{ROOT}/tools/port/draft.sh", drafts, "checker"], check=True, stdout=subprocess.DEVNULL)
    shutil.rmtree(SCRATCH, ignore_errors=True)
    os.makedirs(SCRATCH)
    subprocess.run(f"git ls-files -co --exclude-standard | tar cT - | tar x -C {SCRATCH}", shell=True, cwd=ROOT, check=True)
    subprocess.run([f"{ROOT}/tools/port/stubs.sh"], check=True, stdout=subprocess.DEVNULL)
    shutil.copy(f"{ROOT}/{STUBS}", f"{SCRATCH}/{STUBS}")
    plain = stub_lines(SCRATCH)
    headers = {m[1]: header(line) for line in plain if (m := re.match(r"pub fn (Checker\.\w+)\(", line))}
    pool, dropped = {}, collections.Counter()
    for f in sorted(os.listdir(drafts)):
        for name, (head, body) in functions(open(f"{drafts}/{f}").read()).items():
            if name not in headers or name in pool:
                continue
            for a, b in FIXES:
                body = re.sub(a, b, body, flags=re.M)
            if "TODO" in body:
                dropped["TODO in the draft"] += 1
            elif captures(body):
                dropped["a closure captures a local"] += 1
            elif head != headers[name]:
                dropped["another signature"] += 1
            else:
                pool[name] = (head, body)
    print(f"{len(headers)} stubs, {len(pool)} candidates, dropped {dict(dropped)}", flush=True)
    os.makedirs(f"{SCRATCH}/src/check/d")
    paths = {f"src/check/d/{i:04d}.blood": name for i, name in enumerate(pool)}
    for p, name in paths.items():
        open(f"{SCRATCH}/{p}", "w").write(f"namespace ts\n\n{pool[name][1]}\n")
    subprocess.run([sys.executable, f"{ROOT}/tools/port/nested.py", "--fix", *paths], cwd=SCRATCH, check=True, stdout=subprocess.DEVNULL)
    for p, name in paths.items():
        pool[name] = (pool[name][0], open(f"{SCRATCH}/{p}").read().split("\n", 2)[2].rstrip("\n"))
    why = {}

    def drop(name, path, reason):
        if name in pool:
            line = ""
            m = re.search(re.escape(path) + r":(\d+)", reason)
            if m:
                line = open(f"{SCRATCH}/{path}").read().split("\n")[int(m[1]) - 1].strip()
            why[name] = f"{reason[:230]} | {line[:160]}"
            del pool[name]
            os.remove(f"{SCRATCH}/{path}")

    def write_stubs():
        rest = [line for line in plain if not ((m := re.match(r"pub fn (Checker\.\w+)\(", line)) and m[1] in pool)]
        open(f"{SCRATCH}/{STUBS}", "w").write("\n".join(rest))

    for _ in range(25):
        write_stubs()
        code, log = blood("check", "--all-errors")
        if code == 0:
            break
        before = len(pool)
        for m in re.finditer(r"^\[\w+\] .*? (?:at |\()(src/check/d/\d+\.blood).*$", log, re.M):
            drop(paths[m[1]], m[1], m[0])
        for m in re.finditer(r"^\[\w+\] .*?\((?:tsb:)?ts\.(Checker\.\w+)\).*$", log, re.M):
            for p, name in paths.items():
                if name == m[1]:
                    drop(name, p, m[0])
        if before == len(pool):
            # Blood infers what a function borrows from its body, so a draft can break a finished function that calls it.
            called = set()
            for f, n in set(re.findall(r"(src/[\w/]+\.blood):(\d+)", log)):
                called |= set(re.findall(r"\bc\.(\w+)\(", "\n".join(open(f"{SCRATCH}/{f}").read().split("\n")[max(0, int(n) - 6):int(n) + 6])))
            for p, name in paths.items():
                if name[len("Checker."):] in called:
                    drop(name, p, "breaks a finished function that calls it")
        print(f"check: {before} -> {len(pool)}", flush=True)
        if before == len(pool):
            sys.exit("the rest of the tree has errors:\n" + log[-3000:])
    for _ in range(12):
        write_stubs()
        files = [p for p, name in paths.items() if name in pool]
        reach = f"{SCRATCH}/src/check/reach_gen.blood"
        subprocess.run([sys.executable, f"{ROOT}/tools/port/reach.py", reach, *files], cwd=SCRATCH, check=True, stdout=subprocess.DEVNULL)
        code, log = blood("test", "src/check/reach_gen.blood")
        os.remove(reach)
        if code == 0:
            break
        before = len(pool)
        for m in re.finditer(r"^refused ts\.lowers (Checker\.\w+): (.*(?:\n -->.*)?)", log, re.M):
            for f in set(re.findall(r"src/check/d/\d+\.blood", m[2])):
                drop(paths[f], f, m[2].replace("\n", " "))
            if not re.search(r"src/check/", m[2]):
                for p, name in paths.items():
                    if name == m[1]:
                        drop(name, p, m[2])
        print(f"lower: {before} -> {len(pool)}", flush=True)
        if before == len(pool):
            sys.exit("lowering fails outside the drafts:\n" + log[:3000])
    head = "// Drafts of checker functions that pass `blood check` and lowering, written by tools/port/drafts.py. Nobody has compared them\n// with the Go source. To take one over, move it to your file and review it there.\n\n"
    open(POOL, "w").write(head + "\n\n".join(pool[n][1] for n in sorted(pool)) + "\n")
    open("/tmp/drafts-dropped.txt", "w").write("\n".join(f"{n}\t{w}" for n, w in sorted(why.items())) + "\n")
    print(f"{len(pool)} drafts in tools/port/drafts.txt; why {len(why)} were dropped is in /tmp/drafts-dropped.txt")


def use():
    """Merges the drafts into this checkout's stubs, dropping the ones that newer code breaks until `blood check` passes."""
    plain, pool = "\n".join(stub_lines(ROOT)), read_pool()
    for _ in range(12):
        open(f"{ROOT}/{STUBS}", "w").write(plain)
        used = merge(ROOT, pool)
        shutil.rmtree("/tmp/use-db", ignore_errors=True)
        r = subprocess.run(["blood", "--db", "/tmp/use-db", "check", "--all-errors"], cwd=ROOT, env=ENV, capture_output=True, text=True)
        if r.returncode == 0:
            print(f"{used} of the stubs have a draft as their body")
            return
        log, bad = r.stdout + r.stderr, set()
        text = open(f"{ROOT}/{STUBS}").read().split("\n")
        for m in re.finditer(r"^\[\w+\] .*$", log, re.M):
            at = re.search(rf"{STUBS}:(\d+)", m[0])
            if at:
                n = int(at[1]) - 1
                while n >= 0 and not text[n].startswith("pub fn "):
                    n -= 1
                bad |= set(re.findall(r"^pub fn (Checker\.\w+)", text[n]))
            bad |= {x for x in re.findall(r"\((?:tsb:)?ts\.(Checker\.\w+)\)", m[0]) if x in pool}
        if not bad & set(pool):
            for f, n in set(re.findall(r"(src/[\w/]+\.blood):(\d+)", log)):
                near = "\n".join(open(f"{ROOT}/{f}").read().split("\n")[max(0, int(n) - 6):int(n) + 6])
                bad |= {"Checker." + x for x in re.findall(r"\bc\.(\w+)\(", near)}
        if not bad & set(pool):
            open(f"{ROOT}/{STUBS}", "w").write(plain)
            sys.exit("this checkout fails `blood check` without the drafts too:\n" + log[:1500])
        for name in bad:
            pool.pop(name, None)
    open(f"{ROOT}/{STUBS}", "w").write(plain)
    sys.exit("too many drafts are out of date; run tools/port/drafts.py")


if sys.argv[1:] == ["use"]:
    use()
else:
    redraft()
