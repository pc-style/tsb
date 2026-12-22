#!/usr/bin/env python3
"""Writes an instrumented copy of the reference's scanner.go and a `go build -overlay` file for the oracle.

usage: instrument.py REF_TSC_DIR OUT_DIR
Every public scanner entry point reports (operation, argument, resulting state) to `scanner.Trace`; the reference
checkout itself is not touched. The replaying side is tests/scan/replay.blood.
"""
import json, os, re, sys

ref, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
here = os.path.dirname(os.path.abspath(__file__))
src_path = f"{ref}/internal/scanner/scanner.go"
src = open(src_path, encoding="utf-8").read()

# method -> (operation code, expression for the recorded argument); keep in sync with replay.blood
OPS = {
    "Reset": (1, "0"),
    "SetText": (2, "len(text)"),
    "SetLanguageVariant": (3, "int(languageVariant)"),
    "SetScriptTarget": (4, "int(scriptTarget)"),
    "SetSkipTrivia": (5, "b2i(skip)"),
    "SetSkipJSDocLeadingAsterisks": (6, "b2i(skip)"),
    "ResetPos": (7, "pos"),
    "ResetTokenState": (8, "pos"),
    "Rewind": (10, "state.traceID"),
    "Scan": (20, "0"),
    "ReScanLessThanToken": (21, "0"),
    "ReScanGreaterThanToken": (22, "0"),
    "ReScanTemplateToken": (23, "b2i(isTaggedTemplate)"),
    "ReScanAsteriskEqualsToken": (24, "0"),
    "ReScanSlashToken": (25, "b2i(len(reportErrors) > 0 && reportErrors[0])"),
    "ReScanJsxToken": (26, "b2i(allowMultilineJsxText)"),
    "ReScanHashToken": (27, "0"),
    "ReScanQuestionToken": (28, "0"),
    "ScanJsxTokenEx": (29, "b2i(allowMultilineJsxText)"),
    "ScanJsxIdentifier": (30, "0"),
    "ScanJsxAttributeValue": (31, "0"),
    "ReScanJsxAttributeValue": (32, "0"),
    "ScanJSDocCommentTextToken": (33, "b2i(inBackticks)"),
    "ScanJSDocToken": (34, "0"),
}

def sub1(pattern, repl, text):
    text, n = re.subn(pattern, repl, text, count=1, flags=re.M)
    if n != 1:
        sys.exit(f"instrument.py: pattern not found, the reference changed: {pattern}")
    return text

for name, (op, arg) in OPS.items():
    src = sub1(
        rf"^func \((s|scanner) \*Scanner\) {name}\((.*)\) ?(.*)\{{$",
        rf"func (\1 *Scanner) {name}(\2) \3{{\n\tif Trace.begin(\1) {{\n\t\tdefer Trace.end(\1, {op}, {arg})\n\t}}",
        src,
    )
src = sub1(r"^type ScannerState struct \{$", "type ScannerState struct {\n\ttraceID int", src)
src = sub1(
    r"^func \(s \*Scanner\) Mark\(\) ScannerState \{$",
    "func (s *Scanner) Mark() ScannerState {\n\tif Trace.owns(s) {\n\t\treturn Trace.mark(s)\n\t}",
    src,
)
src = sub1(
    r"^func \(s \*Scanner\) errorAt\((.*)\) \{$",
    r"func (s *Scanner) errorAt(\1) {\n\tif Trace.owns(s) {\n\t\tTrace.report(diagnostic, pos, length, args)\n\t}",
    src,
)

os.makedirs(out, exist_ok=True)
with open(f"{out}/scanner.go", "w", encoding="utf-8") as f:
    f.write(src)
with open(f"{out}/overlay.json", "w", encoding="utf-8") as f:
    json.dump({"Replace": {
        src_path: f"{out}/scanner.go",
        f"{ref}/internal/scanner/trace.go": f"{here}/trace.go",
        f"{ref}/cmd/scantrace/main.go": f"{here}/main.go",
    }}, f, indent=1)
