#!/usr/bin/env python3
"""Writes failing.txt: every fourslash test that doesn't pass, after a run of them all, as `group<TAB>test`.

usage: tests/conformance/editor/failing.py [SCRATCH]      (what the run had as --scratch; both take /tmp/tsb-test by default)

A test is in the group of the first thing that stops it, so it can fail again for another reason once that is fixed. For a request
that tsb doesn't answer, that is the request. For a wrong answer it is what the test is about, judged by its Go code: a test that no
rule knows goes to `other`, to be looked at."""
import collections
import json
import re
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
tests = Path.home() / "ref/ts/tsc/internal/fourslash/tests"

REQUESTS = {
    "textDocument/formatting": "formatting",
    "textDocument/rangeFormatting": "formatting",
    "textDocument/onTypeFormatting": "formatting",
    "custom/textDocument/sourceDefinition": "source definition",
    "textDocument/prepareCallHierarchy": "call hierarchy",
    "workspace/symbol": "workspace symbols",
    "textDocument/linkedEditingRange": "linked editing",
    "textDocument/codeLens": "code lens",
    "custom/textDocument/multiDocumentHighlight": "multi-document highlights",
}


def go_functions():
    """The text of each test function, by its name."""
    out = {}
    for path in tests.rglob("*_test.go"):
        text = path.read_text(errors="replace")
        starts = [(m.start(), m[1]) for m in re.finditer(r"^func (Test\w+)\(", text, re.M)] + [(len(text), "")]
        for (start, name), (end, _) in zip(starts, starts[1:]):
            out[name] = text[start:end]
    return out


def request_group(method, name, code):
    """The group of a request that has one to itself, or None."""
    if "/_vs_" in method:
        return "_vs_*"
    if method != "textDocument/codeAction":
        return REQUESTS.get(method)
    if "VerifyOrganizeImports" in code:
        return "organize imports"
    if re.search(r'VerifyImportFix|"fixMissingImport"|(Add|Update) import from', code) or "/importNameCodeFix" in name:
        return "import fixes"
    return "other code fixes"


def unsupported_group(note, name, code):
    if re.search("contentmapper", code, re.I):
        return "content mappers"
    if "own projects" in note:
        return "the reference server's projects"
    if "doesn't answer" in note:
        return request_group(note.rsplit(" ", 1)[-1], name, code) or "other"
    # It stops in a function that isn't ported.
    return failing_group(name, code)


def failing_group(name, code):
    area, short = name.split("/", 1)
    if re.search("contentmapper", code, re.I):
        return "content mappers"
    if re.search(r"VS\b", short):
        return "Visual Studio text"
    if area == "willRenameFiles":
        return "file renames"
    for method in [f"textDocument/{area}", f"custom/textDocument/{area}", f"workspace/{area}"]:
        if group := request_group(method, name, code):
            return group
    if "LoneSurrogate" in short:
        return "lone surrogates"
    if area == "completion":
        for pattern, group in [
            (r"xhaustiveCaseCompletions|SwitchCases/", "switch cases"),
            (r"IncludeCompletionsWithClassMemberSnippets", "class member snippets"),
            (r"ObjectLiteralMethodSnippet", "object literal methods"),
            (r"func TestJsxAttribute", "JSX attribute snippets"),
            (r"VerifyJSDocCompletion|func Test(DocCommentTemplate|JSDocSnippet)", "JSDoc comment snippets"),
            (r"AutoImport|func Test(CompletionsImport|ImportStatement|ImportType)|VerifyApplyCodeActionFromCompletion", "auto-imports"),
            (r"QuotePreference|ImportModuleSpecifierEnding", "ignored preferences"),
        ]:
            if re.search(pattern, code):
                return group
        return "other"
    if re.search(r"sourceMappingURL|declarationMap", code) and "isDefinitionAcross" not in short:
        return "declaration maps"
    if re.search(r'"references"|"composite"', code):
        return "project references"
    if re.search(r"@(typedef|callback|import|overload|satisfies|param|prop|type)\b", code):
        return "JSDoc names"
    return "other"


def main():
    scratch = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/tsb-test")
    go_names = {}
    for line in (here.parent / "fourslash.txt").read_text().splitlines():
        if not line.startswith("#"):
            name, go_name = line.split("\t")[:2]
            go_names[name] = go_name
    code = go_functions()
    seen, rows = set(), []
    for line in (scratch / "last.jsonl").read_text().splitlines():
        r = json.loads(line)
        if not r["id"].startswith("fourslash/"):
            continue
        name = r["id"].split("/", 1)[1]
        seen.add(name)
        status = r["results"][0]["status"]
        if status in ("Pass", "Skipped"):
            continue
        text = code[go_names[name].split("/")[0]]
        rows.append((unsupported_group(r["note"], name, text) if status == "Unsupported" else failing_group(name, text), name))
    if seen != set(go_names):
        sys.exit(f"{scratch}/last.jsonl isn't from a run of all fourslash tests")
    head = "# The fourslash tests that don't pass: group, test. Written by tests/conformance/editor/failing.py; README.md says how.\n"
    (here / "failing.txt").write_text(head + "".join(f"{group}\t{name}\n" for group, name in sorted(rows)))
    for group, n in collections.Counter(group for group, _ in rows).most_common():
        print(f"{n:5} {group}")


main()
