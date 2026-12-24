"""Makes a copy of the source in which the checker works out again what it remembered or skipped, and compares.

  python3 -I tools/audit/memos.py FOLDER HALF      writes the copy with half of the audits, 1 or 2; build it like the repository
  python3 -I tools/audit/memos.py --summary FILE   counts what builds wrote to FILE

Compiling a copy with all audits takes over 6 GB of memory, so there are two halves; HALF can also be `all`. With BLOOD_JOBS=1, a half
takes 5.5 GB.

The normal source has nothing for this, so the audit costs normal builds nothing. When a function changes that is named here, this
script stops and says which one.

There are two kinds of audits. `EDITS` are places that return a remembered answer: the copy makes the answer again there. `WRAPPED`
are functions that got a short way since BASE: the copy runs the version of BASE as well, in turns after the current one and before
it. The answers must be equal, and whichever runs last must not make a type, report an error, find a circularity or instantiate
anything, or only as much as the other one does before or after it. If it does, the short way leaves work out, or does more than the reference.
Within an audit there are no others, and after 20,000 calls of one kind every 64th is audited.

Some answers only settle in the second run, such as the type of a parameter that is being found out, so the last two runs are compared.

A difference is a line `audit: ...` on stderr. "answer" means that the answers differ, "left out" and "extra" that the short way does
too little or too much. The numbers are those of the arguments, and the place is that of the current node.
"""

import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = "bcf4a34"
COPIED = ["package.blood", "workspace.blood", "src", "tools", "tests", "examples", "benchmarks"]
FUNCTION = re.compile(r"^(pub |priv )?fn (?:Checker\.)?(\w+)\(")

# What BASE called otherwise: (pattern, text) for the old versions.
RENAMED = [
    ("c.structured_call_signature_count(resolved) != 0", "c.len(c.structured_call_signatures(resolved)) != 0"),
    ("c.len(c.structured_signatures(resolved)) != 0", "c.structured_has_signatures(resolved)"),
    ("c.a.get_container_flags(n)", "c.a.get_container_flags(n, c.a.kind(n))"),
    # The reference looks at every node.
    ("if !is_scope_kind(k) {", "if false {"),
    ("c.type_parameter_is_distributed(t)", "c.type_is_distributed(t)"),
    # The worker now leaves the test of the flags to its caller.
    ("c.is_string_index_signature_only_type_worker(object_type)", "c.is_string_index_signature_only_type(object_type)"),
    # Where these are remembered has changed.
    ("""        let key = c.get_indexed_access_key(object_type, index_type, persistent_access_flags, alias)
        let t = Type { i: c.indexed_access_types.get(key) }
        if t.nil() {
            t = c.new_indexed_access_type(object_type, index_type, persistent_access_flags)
            c.set_type_alias(t, alias)
            c.indexed_access_types.set(key, t.i)
        }
        return t
""", "        return c.get_deferred_indexed_access_type(object_type, index_type, persistent_access_flags, alias)\n"),
]
# The same for fields that moved, with patterns.
ROW = r"c\.value_symbol_links\.rows\[((?:[^\[\]]|\[[^\]]*\])+)\]\.(write_type|name_type|containing_type)"
MOVED = [(re.compile(rf"^(\s*){ROW} = (.*)$", re.M), r"\1{ let value = \4; c.set_links_\3(\2, value) }"),
         (re.compile(ROW), r"{ let row = \1; c.links_\2(row) }")]
# Functions of BASE that only old versions call, and what they call in its old version. Without those of `is_context_sensitive`, both versions
# would run both again for each level of a nested literal, which takes twice as long with every level.
HELPERS = {
    "get_normalized_union_or_intersection_type": [], "map_type_with_composite_mapper": [],
    "some_contains_type_parameter_reference": ["contains_type_parameter_reference"],
    **{name: ["is_context_sensitive"] for name in """
    any_context_sensitive is_context_sensitive_function_like_declaration has_context_sensitive_return_expression
    has_context_sensitive_yield_expression has_context_sensitive_yield""".split()},
}

exec((Path(__file__).with_name("places.py")).read_text())


def functions(text):
    """The start and end line of each top-level function in `text`, by name."""
    lines = text.split("\n")
    found = {}
    at = 0
    while at < len(lines):
        if match := FUNCTION.match(lines[at]):
            end = at
            if not (lines[at].rstrip().endswith("}") and lines[at].count("{") == lines[at].count("}")):
                while lines[end].rstrip() != "}":
                    end += 1
            found.setdefault(match[2], (at, end))
            at = end
        at += 1
    return found


def signature_of(text):
    """The parameters and the kind of the answer of the function that `text` starts with."""
    start = at = text.index("(") + 1
    depth, parameters = 0, []
    while depth >= 0:
        if text[at] in "([<" or text[at] == ">" and text[at - 1] == "-":
            depth += 1
        if text[at] in ")]>":
            depth -= 1
        if depth < 0 or depth == 0 and text[at] == ",":
            parameters.append(text[start:at].strip())
            start = at + 1
        at += 1
    return [p for p in parameters if p], re.match(r"(?: -> ([^{]*?))? (?:\{|needs)", text[at:])[1] or ""


def word(kind, value):
    """Blood code that makes a u32 of an answer."""
    if kind == "Vec<Type>":
        return f"types_as_number({value})"
    if kind == "List<Type>":
        return f"c.list_as_number({value})"
    if kind == "bool":
        return f"(if {value} {{ 1 }} else {{ 0 }})"
    if kind in ("i32", "i64"):
        return f"({value} + 1).to_u32()"
    if kind in ("u32",):
        return value
    return f"{value}.i"


class Copy:
    def __init__(self, folder, wrapped):
        self.folder = folder / "src/check"
        self.helpers = {name: called for name, called in HELPERS.items() if all(f in wrapped for f in called)}
        self.texts = {f.name: f.read_text() for f in self.folder.glob("*.blood")}
        self.others = {}
        self.names = []
        git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, check=True, capture_output=True, text=True).stdout
        self.base = {}
        for path in git("ls-tree", "--name-only", BASE, "src/check/").split():
            text = git("show", f"{BASE}:{path}")
            lines = text.split("\n")
            for name, (start, end) in functions(text).items():
                self.base.setdefault(name, "\n".join(lines[start:end + 1]))

    def number(self, name):
        if name not in self.names:
            self.names.append(name)
        return f"{self.names.index(name)}"

    def file_of(self, name):
        for file, text in self.texts.items():
            if name in functions(text):
                return file
        sys.exit(f"no function {name} in src/check")

    def edit(self, file, old, new):
        if file.startswith("../"):
            self.others[file] = (self.folder / file).read_text()
            return self.others.update({file: self.replaced(file, self.others[file], old, new)})
        self.texts[file] = self.replaced(file, self.texts[file], old, new)

    def replaced(self, file, text, old, new):
        if text.count(old) != 1:
            sys.exit(f"{file} has this {text.count(old)} times:\n{old}")
        return text.replace(old, re.sub(r"AUDIT\((\w+)\)", lambda m: self.number(m[1]), new))

    def base_version(self, base, name):
        """The function `base` of BASE as `NAME_before`, which calls itself and the helpers by their new names."""
        text = self.base[base]
        for old, new in RENAMED:
            text = text.replace(old, new)
        for old, new in MOVED:
            text = old.sub(new, text)
        text = re.sub(r"^(pub |priv )?fn Checker\.\w+\(", f"fn Checker.{name}_before(", text)
        for own, new in [(base, name), (name, name), *((h, h) for h in [*self.helpers, *self.helpers.get(base, [])])]:
            text = re.sub(rf"\b(c|Checker)\.{own}\b", rf"\1.{new}_before", text)
        return text

    def wrap(self, name, when="true", base=None, mask=None, own=None, same=None):
        """Renames a function and puts one in its place that also runs the version of BASE, or `base`.

        `own`: a parameter that the function changes. Only the run whose answer counts gets the caller's, and `same` is the condition
        for what both runs made of theirs, `x` and `y`."""
        file = self.file_of(name)
        lines = self.texts[file].split("\n")
        start, end = functions(self.texts[file])[name]
        body = "\n".join(lines[start:end + 1])
        parameters, kind = signature_of(body)
        given = [re.match(r"(mut )?(\w+): (.*)", p, re.S).groups() for p in parameters]
        arguments = ", ".join(f"mut {n}" if m else n for m, n, _ in given[1:])
        words = [f"{n}.i" if k in ("Type", "Node", "Symbol", "Signature", "TypeMapper", "Atom") or k.startswith("List<")
                 else n if k == "u32" else None for _, n, k in given[1:]]
        words = ([w for w in words if w] + ["0", "0"])[:2]
        changes = bool(given[0][0])
        self_call = re.compile(rf"\bc\.{name}\(")
        body = self_call.sub(f"c.{name}_now(", body.replace(f"fn Checker.{name}(", f"fn Checker.{name}_now(", 1))
        base_text = self.base_version(base or name, name) if base != "" else ""
        number = self.number(name)
        now, again = (f"c.{name}_{which}({arguments})" for which in ("now", "before"))
        signature = f"fn Checker.{name}({', '.join(parameters)}){f' -> {kind}' if kind else ''} {{"
        visible = re.match(r"(pub |priv )?", lines[start])[0]
        if mask:
            again = f"({again}) & {mask}"
        if not changes:
            wrapper = f"""{visible}{signature}
    let now = {now}
    let again = {again}
    if now != again {{ c.report_other_answer({number}, {word(kind, "now")}, {word(kind, "again")}, {words[0]}, {words[1]}) }}
    now
}}"""
        else:
            keep, answer, result = ("let now = ", "now", "now") if kind else ("", "", "")
            known, known_settled = ((word(kind, f"({v} & {mask})" if mask else v) if kind else "0") for v in ("now", "settled"))
            other = word(kind, "again") if kind else "0"
            repeat = f"let again = {again}" if kind else again
            drop, settled = ("let _ = ", "let settled = ") if kind else ("", "")
            now_again, start_own, same_own = now, "", ""
            if own:
                other_own = lambda call: "{ other_own = first_own.clone(); " + call.replace(f"mut {own}", "mut other_own") + " }"
                now_again, again = other_own(now), other_own(again)
                repeat = f"let again = {again}" if kind else again
                start_own = f"let first_own = {own}.clone()\n    let other_own = {own}.clone()"
                same_own = "let is_same = { let x = " + own + ".clone(); let y = other_own.clone(); " + same + " }"
                other = f"(if is_same {{ {other} }} else {{ {other} ^ 0x8000_0000 }})"
            count = {"Type": "c.types.len().to_u32()", "Signature": "c.signatures.len().to_u32()"}.get(kind, "NONE_IS_NEW")
            wrapper = f"""@inline(never)
{visible}{signature}
    let order = if {when} {{ c.plan_audit({number}) }} else {{ 0 }}
    {start_own}
    let first_new = if order != 0 {{ {count} }} else {{ 0 }}
    if order == REFERENCE_FIRST {{
        c.begin_audit({number})
        {drop}{again}
        c.reference_is_done()
        {repeat}
        c.expect_as_much_again()
        {keep}{now}
        {same_own}
        if c.is_other_work() {{
            {drop}{again}
            c.expect_that_work()
        }}
        c.end_audit_of_new({number}, {known}, {other}, first_new, {words[0]}, {words[1]})
        return {answer}
    }}
    {keep}{now}
    if order == REFERENCE_LAST {{
        c.begin_audit({number})
        {settled}{now_again}
        c.expect_as_much_again()
        {repeat}
        {same_own}
        if c.is_other_work() {{
            {drop}{now_again}
            c.expect_that_work()
        }}
        c.end_audit_of_new({number}, {known_settled}, {other}, first_new, {words[0]}, {words[1]})
    }}
    {result}
}}"""
        self.texts[file] = "\n".join([*lines[:start], body, wrapper, *([base_text] if base_text else []), *lines[end + 1:]])

    def write(self):
        for file, text in {**self.texts, **self.others}.items():
            (self.folder / file).write_text(text)
        names = ", ".join(f'"{n}"' for n in self.names)
        support = Path(__file__).with_name("audit.blood.txt").read_text().replace("AUDIT_NAMES", f"[{names}]").replace(
            "AUDIT_COUNT", str(len(self.names)))
        (self.folder / "audit.blood").write_text(support)


def make(folder, half):
    if folder.exists():
        sys.exit(f"{folder} is there already")
    folder.mkdir(parents=True)
    for name in COPIED:
        source = ROOT / name
        if source.is_dir():
            shutil.copytree(source, folder / name, symlinks=True)
        elif source.exists():
            shutil.copy(source, folder / name)
    wrapped = {"1": WRAPPED, "2": WRAPPED_TOO, "all": WRAPPED | WRAPPED_TOO}[half]
    copy = Copy(folder, wrapped)
    # The first items of EDITS belong to the audits themselves.
    for file, old, new in EDITS if half != "2" else [e for e in EDITS if "starts_audit" not in e[2] and "plan_audit" not in e[2] and "audit_" not in e[2] and "is_audit" not in e[2]]:
        copy.edit(file, old, new)
    for name in copy.helpers:
        copy.texts["utilities.blood"] += "\n" + copy.base_version(name, name) + "\n"
    for name in VISIBLE:
        file = copy.file_of(name)
        copy.texts[file] = re.sub(rf"^priv fn Checker\.{name}\(", f"fn Checker.{name}(", copy.texts[file], flags=re.M)
    for name, options in wrapped.items():
        copy.wrap(name, **options)
    copy.write()
    print(f"{len(copy.names)} audits in {folder}")


def summary(file):
    seen, wrong = {}, Counter()
    for line in open(file, errors="replace"):
        if match := re.search(r"audit: (\w+) (seen|answer|left out|extra) ?(\d*)", line):
            if match[2] == "seen":
                seen[match[1]] = max(seen.get(match[1], 0), int(match[3]))
            else:
                wrong[f"{match[1]} {match[2]}"] += 1
    print(f"{len(seen)} kinds of audits ran.", "Each checker reports at most eight differences of a kind:" if wrong else "No differences.")
    for name, count in wrong.most_common():
        print(f"  {name}: {count}")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--summary":
        summary(sys.argv[2])
    elif len(sys.argv) == 3 and sys.argv[2] in ("1", "2", "all"):
        make(Path(sys.argv[1]).resolve(), sys.argv[2])
    else:
        sys.exit(__doc__)
