#!/usr/bin/env python3
"""Re-renders the reference's *.errors.txt baselines from the diagnostics parsed out of them.

usage: python3 tests/diag/rerender.py RENDER [BASELINES] [-k TEXT] [-v]
RENDER is the program built from tests/diag; BASELINES defaults to the reference checkout's baselines/reference.

A baseline shows every diagnostic twice, in the list at the top and marked in the file, which is enough to rebuild it:
start from the list, end from the tildes, arguments by matching the text against the message of that code, related
information from its own lines. The rebuilt diagnostics are shuffled before rendering, so their order is checked too.
"""
import argparse
import glob
import json
import os
import random
import re
import subprocess
import sys

ap = argparse.ArgumentParser()
ap.add_argument("render")
ap.add_argument("baselines", nargs="?", default=os.path.expanduser("~/ref/ts/tsc/testdata/baselines/reference"))
ap.add_argument("-k", default="")
ap.add_argument("-v", action="store_true")
opts = ap.parse_args()

go = open(os.path.expanduser("~/ref/ts/tsc/internal/diagnostics/diagnostics_generated.go"), encoding="utf-8").read()
TEXT = {
    int(code): json.loads(text)
    for code, text in re.findall(r'code: (\d+), category: \w+, key: "[^"]*", text: ("(?:[^"\\]|\\.)*")', go)
}
PATTERN = {}

C = {"cyan": "\x1b[96m", "yellow": "\x1b[93m", "off": "\x1b[0m"}
PLAIN = re.compile(r"^(?:(.*?)\((\d+|--),(\d+|--)\): )?(error|warning|suggestion|message) TS(\d+): (.*)$", re.S)
STYLED = r"\x1b\[96m(.*?)\x1b\[0m:\x1b\[93m(\d+)\x1b\[0m:\x1b\[93m(\d+)\x1b\[0m - "
PRETTY = re.compile(r"^(?:" + STYLED + r")?\x1b\[9\dm(error|warning|suggestion|message)\x1b\[0m\x1b\[90m TS(\d+): \x1b\[0m(.*)$", re.S)
RELATED = re.compile(r"^  " + STYLED + r"(.*)$", re.S)


class Unparsed(Exception):
    pass


def args_of(code, text):
    """The arguments that make message `code` say `text`."""
    if code not in PATTERN:
        seen, out = set(), ""
        for part in re.split(r"(\{\d+\})", TEXT[code]):
            m = re.fullmatch(r"\{(\d+)\}", part)
            if not m:
                out += re.escape(part)
            elif m[1] in seen:
                out += f"(?P=a{m[1]})"
            else:
                seen.add(m[1])
                out += f"(?P<a{m[1]}>.*?)"
        PATTERN[code] = re.compile(out, re.S)
    m = PATTERN[code].fullmatch(text)
    if not m:
        raise Unparsed(f"TS{code} doesn't say {text!r}")
    found = {int(k[1:]): v for k, v in m.groupdict().items()}
    return [found.get(i, "") for i in range(max(found) + 1)] if found else []


def chain_of(lines):
    root = {"chain": []}
    stack = [root]
    for line in lines:
        level = min((len(line) - len(line.lstrip(" "))) // 2, len(stack))
        if level == 0:
            raise Unparsed(f"continuation {line!r}")
        del stack[level:]
        entry = diag(-1, 0, 0, 0, "error", [line[level * 2 :]])
        stack[-1]["chain"].append(entry)
        stack.append(entry)
    return root["chain"]


def diag(file, pos, end, code, category, args):
    return {"file": file, "pos": pos, "end": end, "code": code, "category": category, "args": args, "chain": [], "related": []}


def mounted(name):
    """The name the harness gave the file; its directory decides the order."""
    if re.fullmatch(r"lib\..*\.d\.ts|lib\.d\.ts", name):
        return "bundled:///libs/" + name
    return name if name.startswith("/") or ":" in name[:3] else "/.src/" + name


class Files:
    def __init__(self):
        self.names, self.texts, self.by_name = [], [], {}

    def add(self, name, text):
        self.by_name.setdefault(name.lower(), len(self.names))
        self.names.append(mounted(name))
        self.texts.append(text)
        return len(self.names) - 1

    def find(self, name):
        """The index of a file, inventing one the baseline doesn't list."""
        ix = self.by_name.get(name.lower())
        return self.add(name, None) if ix is None else ix

    def pos(self, ix, line, col):
        """The byte offset of a one-based line and UTF-16 column."""
        text = self.texts[ix]
        if text is None or isinstance(text, int):
            # Unknown text: a position on its own line, which is all the output shows.
            need = max(text or 0, line)
            self.texts[ix] = need
            return (line - 1) * 1000 + col - 1
        start = line_starts(text)[line - 1]
        rest = text[start:]
        units = 0
        for i, ch in enumerate(rest.decode("utf-8", "surrogateescape")):
            if units >= col - 1:
                return start + len(rest.decode("utf-8", "surrogateescape")[:i].encode("utf-8", "surrogateescape"))
            units += 2 if ord(ch) > 0xFFFF else 1
        return len(text)

    def text(self, ix):
        text = self.texts[ix]
        if text is None:
            return b""
        return (b" " * 999 + b"\n") * text if isinstance(text, int) else text


def line_starts(text):
    return [0] + [m.end() for m in re.finditer(rb"\r\n|\r|\n|\xe2\x80[\xa8\xa9]", text)]


def parse(raw):
    pretty = b"\x1b[7m" in raw
    s = raw.decode("utf-8", "surrogateescape")
    first = re.search(r"\r\n\r\n\r\n(?===== |!!! )", s)
    if not first:
        raise Unparsed("no body")
    top, body = s[: first.start()], s[first.end() :].split("\r\n")
    if pretty:
        # The summary is glued to the last line: "\r\nFound ...".
        cut = max(i for i, l in enumerate(body) if l.startswith("Found "))
        body = body[:cut]

    # The files, with each one's lines and the lines that mark errors kept apart by replaying the renderer.
    heads, i = [], 0
    while i < len(body) and not body[i].startswith("==== "):
        i += 1
    global_lines = body[:i]
    sections = []
    while i < len(body):
        m = re.fullmatch(r"==== (.*) \((\d+) errors\) ====", body[i], re.S)
        if not m:
            raise Unparsed(f"header {body[i]!r}")
        j = i + 1
        while j < len(body) and not body[j].startswith("==== "):
            j += 1
        sections.append((m[1], int(m[2]), body[i + 1 : j]))
        i = j

    # The list at the top.
    found, related_ends = [], []
    if pretty:
        lines, i = top.split("\r\n"), 0
        while i < len(lines):
            m = PRETTY.match(lines[i])
            if not m:
                i += 1
                continue
            j = i + 1
            message = [m[6]]
            while j < len(lines) and lines[j].startswith("  ") and not RELATED.match(lines[j]):
                message.append(lines[j])
                j += 1
            ends = []
            while j < len(lines) and not PRETTY.match(lines[j]):
                r = RELATED.match(lines[j])
                j += 1
                if r:
                    shown = []
                    while j < len(lines) and lines[j].startswith("    \x1b[7m"):
                        shown.append(lines[j])
                        j += 1
                    number = [int(n[1]) for l in shown if (n := re.match(r"    \x1b\[7m *(\d+)\x1b", l))]
                    ends.append((number[-1], len(shown[-1].split("\x1b[96m")[1].split("\x1b")[0]), number[0]))
            related_ends.append(ends)
            found.append((m[1], m[2], m[3], m[4], int(m[5]), message))
            i = j
    else:
        for line in top.split("\r\n"):
            m = PLAIN.match(line)
            if m:
                found.append((m[1], m[2], m[3], m[4], int(m[5]), [m[6]]))
                related_ends.append([])
            elif found:
                found[-1][5].append(line)
            else:
                raise Unparsed(f"top line {line!r}")

    files = Files()
    diagnostics = [None] * len(found)
    libs = 0
    per_file = {}
    for k, (name, line, col, category, code, message) in enumerate(found):
        text = message[0]
        d = diag(-1, 0, 0, code, category, None)
        try:
            d["args"], d["chain"] = args_of(code, text), chain_of(message[1:])
        except Unparsed:
            # An argument with line breaks in it.
            d["args"] = args_of(code, "\r\n".join(message))
        d["where"] = (name, line, col)
        d["ends"] = related_ends[k]
        diagnostics[k] = d
        if name is not None:
            per_file.setdefault(name.lower(), []).append(d)

    def take_error(lines, i, d, files_later):
        """Consumes the `!!!` lines of `d` from lines[i], and queues its related information."""
        if not lines[i].startswith(f"!!! {d['category']} TS{d['code']}: "):
            raise Unparsed(f"expected TS{d['code']} at {lines[i]!r}")
        while i < len(lines) and lines[i].startswith(f"!!! {d['category']} TS{d['code']}: ") and i - take_error.start < take_error.size(d):
            i += 1
        while i < len(lines) and lines[i].startswith("!!! related TS"):
            text = [lines[i]]
            i += 1
            # Its chain: "  a", then "    b" below it, which looks like content anywhere else.
            while i < len(lines) and re.match("  " * len(text) + r"\S", lines[i]):
                text.append(lines[i])
                i += 1
            files_later.append((d, text))
        return i

    take_error.size = lambda d: 1 + count(d["chain"]) + sum(a.count("\n") for a in d["args"])
    later = []

    # Errors about options have position -1 and the checker's have 0. The second kind starts where the order restarts.
    i, before = 0, (0, [])
    for d in diagnostics:
        if d["where"][0] is None:
            if (d["code"], d["args"]) < before:
                d["file"] = -2
            before = max(before, (d["code"], d["args"])) if d["file"] == -1 else (0, [])
            take_error.start = i
            i = take_error(global_lines, i, d, later)
    if i != len(global_lines):
        raise Unparsed("lines left over among the global errors")

    pending = []
    for name, n, lines in sections:
        mine = per_file.get(name.lower(), [])
        if len(mine) != n:
            raise Unparsed(f"{name}: {len(mine)} listed, {n} counted")
        content, spans, i, active = [], {}, 0, list(mine)
        while i < len(lines):
            if not lines[i].startswith("    "):
                raise Unparsed(f"content {lines[i]!r}")
            content.append(lines[i][4:])
            i += 1
            for d in list(active):
                if d["where"][1] == "--":
                    raise Unparsed("library file among the inputs")
                if int(d["where"][1]) > ecma_line(content):
                    # Still ahead, unless this is the last line, which takes every error left.
                    rest = [l for l in lines[i:] if l.startswith("    ")]
                    if len(rest) != len(active) or not all(re.fullmatch(r"\s*~*", l) for l in rest):
                        break
                if i >= len(lines) or not re.fullmatch(r"    \s*~*", lines[i]):
                    raise Unparsed(f"no tildes for TS{d['code']} at {lines[i] if i < len(lines) else 'the end'!r}")
                marks = lines[i][4:]
                i += 1
                if i < len(lines) and lines[i].startswith("!!! "):
                    spans[id(d)] = (len(content) - 1, len(marks), marks.count("~"))
                    take_error.start = i
                    i = take_error(lines, i, d, later)
                    active.remove(d)
        if active:
            raise Unparsed(f"{name}: {len(active)} errors never marked")
        ix = files.add(name, "\n".join(content).encode("utf-8", "surrogateescape"))
        for d in mine:
            line, width, tildes = spans[id(d)]
            d["file"] = ix
            d["pos"] = files.pos(ix, int(d["where"][1]), int(d["where"][2]))
            before = sum(len(l.encode("utf-8", "surrogateescape")) + 1 for l in content[:line])
            end = before + len(content[line][:width].encode("utf-8", "surrogateescape"))
            d["end"] = max(end, d["pos"])
    inputs = len(files.names)

    for d in diagnostics:
        name, line, col = d.pop("where")
        if name is None and any(e["file"] == -2 for e in diagnostics[: diagnostics.index(d)]):
            d["file"] = -2
        if name is not None and d["file"] < 0:
            d["file"] = files.find(name)
            if line == "--":
                libs += 1
                d["pos"] = d["end"] = files.pos(d["file"], libs, 1)
            else:
                d["pos"] = d["end"] = files.pos(d["file"], int(line), int(col))
    for d, text in later:
        m = re.fullmatch(r"!!! related TS(\d+)(?: (.*?):(\d+|--):(\d+|--))?: (.*)", text[0], re.S)
        r = diag(-1, 0, 0, int(m[1]), "", args_of(int(m[1]), m[5]))
        r["chain"] = chain_of(text[1:])
        if m[2]:
            r["file"] = files.find(m[2])
            libs += 1
            line, col = (libs, 1) if m[3] == "--" else (int(m[3]), int(m[4]))
            r["pos"] = r["end"] = files.pos(r["file"], line, col)
            if d["ends"]:
                last, width, first = d["ends"].pop(0)
                r["end"] = files.pos(r["file"], last, width + 1)
        d["related"].append(r)
    for d in diagnostics:
        d.pop("ends")
    return {
        "mode": "baseline-pretty" if pretty else "baseline",
        "cwd": "",
        "files": [{"name": n, "text": files.text(k).decode("utf-8", "replace")} for k, n in enumerate(files.names)],
        "inputs": inputs,
        "diagnostics": diagnostics,
    }


def count(chain):
    return sum(1 + count(c["chain"]) for c in chain)


def ecma_line(content):
    """How many ECMAScript lines the file has up to the end of this content line."""
    return sum(1 + len(re.findall("\r|\u2028|\u2029", l)) for l in content)


paths = sorted(p for p in glob.glob(f"{opts.baselines}/**/*.errors.txt", recursive=True) if opts.k in p)
cases, skipped = [], []
rng = random.Random(1)
for path in paths:
    raw = open(path, "rb").read()
    try:
        case = parse(raw)
        rng.shuffle(case["diagnostics"])
        cases.append((path, raw, case))
    except Unparsed as e:
        skipped.append((path, str(e)))
    except Exception as e:
        skipped.append((path, f"{type(e).__name__}: {e} (line {e.__traceback__.tb_lineno})"))

with open("/tmp/diag-cases.jsonl", "w", encoding="utf-8", errors="replace") as f:
    for _, _, case in cases:
        f.write(json.dumps(case, ensure_ascii=False).replace("\u2028", "\\u2028").replace("\u2029", "\\u2029").replace("\x85", "\\u0085") + "\n")
subprocess.run([opts.render, "/tmp/diag-cases.jsonl", "/tmp/diag-out.bin"], check=True)
out = open("/tmp/diag-out.bin", "rb").read()
at = same = 0
different = []
for path, raw, case in cases:
    nl = out.index(b"\n", at)
    n = int(out[at:nl])
    got = out[nl + 1 : nl + 1 + n]
    at = nl + 1 + n
    if got == raw:
        same += 1
    else:
        different.append((path, raw, got))
for path, why in skipped if opts.v else skipped[:8]:
    print(f"not parsed: {os.path.relpath(path, opts.baselines)}: {why[:200]}")
for path, raw, got in different if opts.v else different[:8]:
    k = next((i for i, (a, b) in enumerate(zip(raw, got)) if a != b), min(len(raw), len(got)))
    print(f"differs: {os.path.relpath(path, opts.baselines)} at byte {k}\n  want {raw[max(0, k - 60):k + 60]!r}\n  got  {got[max(0, k - 60):k + 60]!r}")
print(f"{same} of {len(paths)} baselines equal, {len(different)} different, {len(skipped)} not parsed")
sys.exit(1 if different else 0)
