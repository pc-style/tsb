#!/usr/bin/env python3
"""Generates src/config/options_generated.blood from the reference's internal/core/options_generated.go.

usage: tools/gen/gen_options.py [--ref ~/ref/ts/tsc/internal]

Emits the option enums, `CompilerOptions`, `BuildOptions`, `TypeAcquisition` and `PluginImport` with the
reference's field order, plus each enum's numeric value and, where something prints it, reference spelling.
"""
import argparse
import pathlib
import re

ENUM_TYPES = ["ModuleDetectionKind", "ModuleKind", "ModuleResolutionKind", "NewLineKind", "ScriptTarget", "JsxEmit"]
# The enums whose names something prints.
NAMED = {"ModuleKind", "ModuleResolutionKind", "ScriptTarget", "JsxEmit"}
PATH_TYPES = {
    "tspath.RootedDirectoryPath", "tspath.RootedFilePath", "tspath.RootedPath", "tspath.SourceMapLocation",
}


def snake(name: str) -> str:
    """`emitBOM` -> `emit_bom`, `esModuleInterop` -> `es_module_interop`."""
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    return re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name).lower()


def field_type(go: str) -> tuple[str, str]:
    """The Blood type and default for a Go field type."""
    if go == "Tristate":
        return "Tristate", ".Unknown"
    if go in ENUM_TYPES:
        return go, ".Unknown" if go == "ModuleResolutionKind" else ".None"
    if go == "string" or go in PATH_TYPES:
        return "str", '""'
    if go == "[]string" or (go.startswith("[]") and go[2:] in PATH_TYPES):
        return "Option<Vec<str>>", ".None"
    if go == "*int":
        return "Option<i64>", ".None"
    if go == "[]PluginImport":
        return "Option<Vec<PluginImport>>", ".None"
    if go == "*collections.OrderedMap[string, []string]":
        return "Option<Vec<PathMapping>>", ".None"
    raise SystemExit(f"no Blood type for Go type {go!r}")


def struct_fields(src: str, name: str):
    """Yields ('comment', text) and ('field', go_name, go_type, json_name) for one Go struct."""
    body = re.search(rf"^type {name} struct \{{\n(.*?)^\}}", src, re.S | re.M).group(1)
    for line in body.splitlines():
        line = line.strip()
        if not line or line.startswith("_ "):
            continue
        if line.startswith("//"):
            yield ("comment", line[2:].strip())
            continue
        m = re.match(r"(\w+)\s+(.+?)\s+`json:\"(\w+)", line)
        yield ("field", m.group(1), m.group(2), m.group(3))


def enum_members(src: str, name: str):
    """Yields (member, value, comments) and returns aliases separately."""
    body = re.search(rf"^type {name} int32\n\nconst \(\n(.*?)^\)", src, re.S | re.M).group(1)
    comments, members, aliases = [], [], []
    for line in body.splitlines():
        line = line.strip()
        if line.startswith("//"):
            comments.append(line[2:].strip())
            continue
        m = re.match(rf"{name}(\w+)\s+{name}\s*=\s*(\w+)", line)
        member, value = m.group(1), m.group(2)
        if value.isdigit():
            members.append((member, int(value), comments))
        else:
            aliases.append((member, value.removeprefix(name)))
        comments = []
    assert [v for _, v, _ in members] == sorted(v for _, v, _ in members), f"{name} is not ascending"
    return members, aliases


def emit_enum(out: list[str], src: str, name: str):
    members, aliases = enum_members(src, name)
    out += ["", f"/// Variants ascend by the reference's numeric value, so `<` and `>=` agree with it.",
            "@derive(Copy, Eq, Ord, Hash, Default)", f"pub enum {name} {{"]
    for i, (member, _, comments) in enumerate(members):
        out += [f"    /// {c}" for c in comments]
        out.append(f"    @std.Default(default) {member}" if i == 0 else f"    {member}")
    out.append("}")
    for alias, target in aliases:
        const = re.sub(r"(?<!^)([A-Z])", r"_\1", alias).upper()
        out += ["", f"pub const {snake(name).upper()}_{const}: {name} = {name}.{target}"]
    out += ["", "/// The reference's numeric value, as `.tsbuildinfo` files and the API store it.",
            f"pub fn {name}.value(x: {name}) -> i64 {{", "    match x {"]
    out += [f"        .{m} => {v}," for m, v, _ in members]
    out += ["    }", "}", "", f"pub fn {name}.from_value(value: i64) -> Option<{name}> {{", "    match value {"]
    out += [f"        {v} => .Some(.{m})," for m, v, _ in members]
    out += ["        _ => .None,", "    }", "}"]
    if name not in NAMED:
        return
    out += ["", f"/// The reference's `String()` spelling.", f"pub fn {name}.name(x: {name}) -> str {{", "    match x {"]
    strings = dict(re.findall(rf'case {name}(\w+):\n\t\treturn "([^"]+)"', src))
    out += [f'        .{m} => "{strings.get(m, m)}",' for m, _, _ in members]
    out += ["    }", "}"]


def emit_struct(out: list[str], src: str, name: str, doc: str):
    out += ["", f"/// {doc}", "@derive(Eq, Hash)", f"pub struct {name} {{"]
    for item in struct_fields(src, name):
        if item[0] == "comment":
            out.append(f"    /// {item[1]}" if item[1] != "Internal fields" else "\n    // Internal fields\n")
            continue
        _, _, go_type, json_name = item
        blood, default = field_type(go_type)
        out.append(f"    pub {snake(json_name)}: {blood} = {default}")
    out.append("}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default="~/ref/ts/tsc/internal")
    args = ap.parse_args()
    ref = pathlib.Path(args.ref).expanduser()
    root = pathlib.Path(__file__).resolve().parents[2]
    src = (ref / "core/options_generated.go").read_text()
    out = [
        "// Generated by tools/gen/gen_options.py from internal/core/options_generated.go. Do not edit.",
        "//",
        "// Paths are plain `str` and \"\" means unset. A list is `Option<Vec<str>>` because the reference tells a",
        "// missing list (`nil`) from an empty one.",
        "namespace ts",
    ]
    for name in ENUM_TYPES:
        emit_enum(out, src, name)
    emit_struct(out, src, "PluginImport", "One entry of `plugins`.")
    out += ["", "/// One entry of `paths`, in source order.", "@derive(Eq, Hash)", "pub struct PathMapping {",
            "    pub pattern: str", "    pub substitutions: Vec<str>",
            "    /// False when the value was no list, which is an error of its own.", "    pub is_list: bool = true", "}"]
    emit_struct(out, src, "CompilerOptions", "Every compiler option, as resolved from the command line and tsconfig.json.")
    emit_struct(out, src, "TypeAcquisition", "The `typeAcquisition` section of a config file.")
    emit_struct(out, src, "BuildOptions", "Options that only `tsc --build` reads.")
    (root / "src/config/options_generated.blood").write_text("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
