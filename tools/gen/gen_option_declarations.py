#!/usr/bin/env python3
"""Generates the option tables and the per-option code of src/config from the reference's internal/tsoptions.

usage: tools/gen/gen_option_declarations.py [--ref ~/ref/ts/tsc/internal]

Writes
  src/config/declarations_generated.blood   the declarations, enum values and lib files (declarations_generated.go)
  src/config/option_fields_generated.blood  parse, merge, serialize and compare, one line per option field
                                            (options_generated.go)
"""
import argparse
import json
import pathlib
import re

from gen_options import ENUM_TYPES, PATH_TYPES, enum_members, snake, struct_fields

GO_KIND = {
    "CommandLineOptionTypeString": "String", "CommandLineOptionTypeNumber": "Number",
    "CommandLineOptionTypeBoolean": "Boolean", "CommandLineOptionTypeObject": "Object",
    "CommandLineOptionTypeList": "List", "CommandLineOptionTypeListOrElement": "ListOrElement",
    "CommandLineOptionTypeEnum": "Enum",
}
BOOL_FIELDS = {
    "IsFilePath": "is_file_path", "IsTSConfigOnly": "is_tsconfig_only", "IsCommandLineOnly": "is_command_line_only",
    "ShowInSimplifiedHelpView": "show_in_simplified_help_view", "listPreserveFalsyValues": "list_preserve_falsy_values",
}


def text(s: str) -> str:
    return json.dumps(s, ensure_ascii=False).replace("$", "$$")


class Tables:
    def __init__(self, ref: pathlib.Path, root: pathlib.Path):
        self.ref = ref
        self.src = (ref / "tsoptions/declarations_generated.go").read_text()
        self.core = (ref / "core/options_generated.go").read_text()
        self.fields = (ref / "tsoptions/options_generated.go").read_text()
        self.enum_values = {n: {m: v for m, v, _ in enum_members(self.core, n)[0]} for n in ENUM_TYPES}
        for n in ENUM_TYPES:
            for alias, target in enum_members(self.core, n)[1]:
                self.enum_values[n][alias] = self.enum_values[n][target]
        # The message table shortens names over 128 bytes and keeps the full name in a comment.
        messages = (root / "src/diag/messages.blood").read_text()
        self.short = dict(re.findall(r"^    // (\w+)\n    (\w+)$", messages, re.M))
        self.messages = set(re.findall(r"^    (\w+)$", messages, re.M))

    def msg(self, go: str) -> str:
        name = go.removeprefix("diagnostics.")
        name = self.short.get(name, name)
        assert name in self.messages, name
        return f".{name}"

    def enum_const(self, go: str) -> int:
        name = go.removeprefix("core.")
        for n in ENUM_TYPES:
            if name.startswith(n) and name[len(n):] in self.enum_values[n]:
                return self.enum_values[n][name[len(n):]]
        raise SystemExit(f"unknown enum constant {go}")

    def block(self, header: str) -> str:
        """The body of a top-level Go declaration that starts with `header` and ends at a `}` or `})` in column 0."""
        m = re.search(re.escape(header) + r"\n(.*?)^\}\)?$", self.src, re.S | re.M)
        assert m, header
        return m.group(1)

    @staticmethod
    def props(body: str) -> dict[str, str]:
        """The fields of one struct literal, without those of the literals nested in it."""
        indent = re.match(r"\t+", body).group(0)
        return dict(re.findall(rf"^{indent}(\w+):\s+(.*?),?$", body, re.M))

    def list_decls(self, var: str) -> list[dict[str, str]]:
        return [self.props(e) for e in re.findall(r"^\t\{\n(.*?)^\t\},$", self.block(f"{var} = []*CommandLineOption{{"), re.S | re.M)]

    def enum_map(self, var: str):
        body = self.block(f"var {var} = collections.NewOrderedMapFromList([]collections.MapEntry[string, any]{{")
        return re.findall(r'\{Key: "([^"]+)", Value: (.+?)\},', body)


def decl(t: Tables, p: dict[str, str], enums: dict[str, tuple[int, int]], elements: dict[str, int], options: str = "") -> str:
    """One `CommandLineOption` literal. `options` names the set of options an object holds."""
    name = json.loads(p["Name"])
    kind = GO_KIND[p["Kind"]]
    out = [f"name: {text(name)}", f"kind: .{kind}"]
    for key, value in p.items():
        if key in ("Name", "Kind", "ElementOptions"):
            continue
        elif key == "ShortName":
            out.append(f"short_name: {text(json.loads(value))}")
        elif key == "PathKind":
            out.append(f"path_kind: .{value.removeprefix('CommandLineOptionPathKind')}")
        elif key in BOOL_FIELDS:
            if value == "true":
                out.append(f"{BOOL_FIELDS[key]}: true")
        elif key in ("Description", "Category"):
            out.append(f"{key.lower()}: {t.msg(value)}")
        elif key == "minValue":
            out.append(f"min_value: {value}")
        elif key == "extraValidation":
            assert value == "extraValidationLocale"
            out.append("validates_locale: true")
        elif key == "DefaultValueDescription":
            if value.startswith("diagnostics."):
                d = f".Message({t.msg(value)})"
            elif value in ("true", "false"):
                d = f".Bool({value})"
            elif value == "core.TSUnknown":
                d = ".Unknown"
            elif value.startswith('"'):
                d = f".Text({text(json.loads(value))})"
            elif value.isdigit():
                d = f".Number({value})"
            else:
                d = f".Number({t.enum_const(value)})"
            out.append(f"default_value: {d}")
        else:
            raise SystemExit(f"unhandled declaration field {key} on {name}")
    if kind == "Enum":
        start, end = enums[name]
        out.append(f"enum_values: IndexRange {{ start: {start}, end: {end} }}")
    if kind in ("List", "ListOrElement") and name in elements:
        out.append(f"element: .Some(OptionId {{ ix: {elements[name]} }})")
    if options:
        out.append(f"options: .{options}")
    return f"    CommandLineOption {{ {', '.join(out)} }},"


def declarations(t: Tables) -> str:
    out = [
        "// Generated by tools/gen/gen_option_declarations.py from internal/tsoptions/declarations_generated.go. Do not edit.",
        "namespace ts",
        "",
    ]
    # Enum values, in declaration order.
    maps = re.findall(r'"(\w+)":\s+(\w+),', t.block("var commandLineOptionEnumMap = map[string]*collections.OrderedMap[string, any]{"))
    deprecated = {k: set(re.findall(r'"([^"]+)"', v)) for k, v in re.findall(
        r'"(\w+)":\s+collections\.NewSetFromItems\((.*?)\),',
        t.block("var commandLineOptionDeprecated = map[string]*collections.Set[string]{"))}
    enums, rows = {}, []
    for name, var in maps:
        start = len(rows)
        for key, value in t.enum_map(var):
            dep = ", deprecated: true" if key in deprecated.get(name, ()) else ""
            if value.startswith('"'):
                rows.append(f"    OptionEnumValue {{ key: {text(key)}, file: {value}{dep} }},")
            else:
                rows.append(f"    OptionEnumValue {{ key: {text(key)}, value: {t.enum_const(value)}{dep} }},")
        enums[name] = (start, len(rows))
    out += ["/// The accepted spellings of every enum option, grouped by option and in the reference's order.",
            f"pub const OPTION_ENUM_VALUES: [OptionEnumValue; {len(rows)}] = [", *rows, "]", ""]

    single = lambda var: t.props(t.block(f"var {var} = CommandLineOption{{"))
    named = lambda var: t.props(re.search(rf"^var {var} = &CommandLineOption\{{\n(.*?)^\}}", t.src, re.S | re.M).group(1))
    elements_body = t.block("var commandLineOptionElements = map[string]*CommandLineOption{")
    element_decls = [(k, t.props(b)) for k, b in re.findall(r'^\t"(\w+)": \{\n(.*?)^\t\},$', elements_body, re.S | re.M)]
    root = re.search(r"^var tsconfigRootOptionsMap = .*?^\}$", t.src, re.S | re.M).group(0)
    root_members = re.findall(r"^\t\t(?:(\w+),|\{\n(.*?)^\t\t\},)$", root, re.S | re.M)

    common, compiler = t.list_decls("commonOptionsWithBuild"), t.list_decls("optionsForCompiler")
    build = [single("TscBuildOption")] + t.list_decls("OptionsForBuild")
    acquisition = t.list_decls("typeAcquisitionDecls")
    count = len(common) + len(compiler) + len(build) + len(acquisition) + len(root_members) + 1
    elements = {k: count + i for i, (k, _) in enumerate(element_decls)}

    sections, lines, at = {}, [], 0

    def section(name, decls):
        nonlocal at
        sections[name] = (at, at + len(decls))
        lines.append(f"    // {name}")
        lines.extend(decls)
        at += len(decls)

    section("COMMON_OPTIONS", [decl(t, p, enums, elements) for p in common])
    section("COMPILER_ONLY_OPTIONS", [decl(t, p, enums, elements) for p in compiler])
    section("BUILD_ONLY_OPTIONS", [decl(t, p, enums, elements) for p in build])
    section("TYPE_ACQUISITION_OPTIONS", [decl(t, p, enums, elements) for p in acquisition])
    root_decls, root_ids = [], {}
    for var, body in root_members:
        p = named(var) if var else t.props(body)
        p = {k: v for k, v in p.items() if k in ("Name", "Kind", "Category", "DefaultValueDescription")}
        name = json.loads(p["Name"])
        root_ids[name] = at + len(root_decls)
        root_decls.append(decl(t, p, enums, elements, {"compilerOptions": "Compiler", "typeAcquisition": "TypeAcquisition"}.get(name, "")))
    section("ROOT_OPTIONS", root_decls)
    section("ROOT_OPTION", [decl(t, {"Name": '"undefined"', "Kind": "CommandLineOptionTypeObject"}, enums, elements, "Root")])
    section("ELEMENT_OPTIONS", [decl(t, p, enums, elements) for _, p in element_decls])
    out += ["/// Every option declaration. `OptionSet` names the sections.",
            f"pub const OPTION_TABLE: [CommandLineOption; {at}] = [", *lines, "]", ""]
    for name, (start, end) in sections.items():
        if name in ("ROOT_OPTION", "ELEMENT_OPTIONS"):  # reached through an `OptionId`
            continue
        out.append(f"pub const {name}: IndexRange = IndexRange {{ start: {start}, end: {end} }}")
    ids = {"ROOT_OPTION_ID": sections["ROOT_OPTION"][0], "COMPILE_ON_SAVE_OPTION": root_ids["compileOnSave"],
           "LIB_ELEMENT": elements["lib"]}
    out.append("")
    out += [f"pub const {n}: OptionId = OptionId {{ ix: {i} }}" for n, i in ids.items()]

    libs = re.findall(r"core\.ScriptTarget(\w+): (\"[^\"]+\")", t.block("var targetToLibMap = map[core.ScriptTarget]string{"))
    out += ["", "/// The default library file of each target; the others use `lib.d.ts`.",
            "pub fn target_to_lib_file(target: ScriptTarget) -> str {", "    match target {"]
    out += [f"        .{target} => {lib}," for target, lib in libs]
    out += ['        _ => "lib.d.ts",', "    }", "}"]
    return "\n".join(out) + "\n"


def option_fields(t: Tables) -> str:
    fields = [(f[3], f[2]) for f in struct_fields(t.core, "CompilerOptions") if f[0] == "field"]
    types = dict(fields)
    go_names = {f[1]: f[3] for f in struct_fields(t.core, "CompilerOptions") if f[0] == "field"}

    def go_func(name: str) -> str:
        return re.search(rf"^func {name}\(.*?^\}}", t.fields, re.S | re.M).group(0)

    def parse(go: str) -> str:
        if go == "Tristate":
            return "parse_tristate(value)"
        if go in ENUM_TYPES:
            return f"{go}.from_value(parse_enum(value)) ?? {'.Unknown' if go == 'ModuleResolutionKind' else '.None'}"
        if go == "tspath.SourceMapLocation":
            return r'parse_string(value).replace("\\", "/")'
        if go == "string" or go in PATH_TYPES:
            return "parse_string(value)"
        if go == "*int":
            return "parse_number(value)"
        if go == "[]PluginImport":
            return "parse_plugins(value)"
        if go.startswith("*collections"):
            return "parse_string_map(value)"
        return "parse_string_array(value)"

    def is_set(go: str, name: str) -> str:
        f = snake(name)
        if go == "Tristate" or go == "ModuleResolutionKind":
            return f"{{}}.{f} != .Unknown"
        if go in ENUM_TYPES:
            return f"{{}}.{f} != .None"
        if go == "string" or go in PATH_TYPES:
            return f'{{}}.{f} != ""'
        return f"{{}}.{f}.is_some()"

    def unset(go: str) -> str:
        if go == "Tristate" or go == "ModuleResolutionKind":
            return ".Unknown"
        return '""' if go == "string" or go in PATH_TYPES else ".None"

    out = [
        "// Generated by tools/gen/gen_option_declarations.py from internal/tsoptions/options_generated.go. Do not edit.",
        "namespace ts",
        "",
        "/// Stores a converted value in the option's field. False when no field has that name.",
        "pub fn CompilerOptions.set_option(mut options: CompilerOptions, name: str, value: ConfigValue) -> bool {",
        "    match name {",
    ]
    for name, go in fields:
        keys = '"moduleDetection" | "moduleDetectionKind"' if name == "moduleDetection" else text(name)
        out.append(f"        {keys} => options.{snake(name)} = {parse(go)},")
    out += ["        _ => return false,", "    }", "    true", "}"]

    merge = go_func("mergeCompilerOptionFields")
    merged = [n for n, _ in fields if f'explicitNullFields.Has("{n}")' in merge]
    missing = [n for n, _ in fields if n not in merged]
    out += ["", "/// Copies the options `source` sets over `target`. A name in `explicit_null` was written as `null`, which unsets it."]
    if missing:
        out.append(f"/// Like the reference, it leaves out: {', '.join(missing)}.")
    out += ["pub fn merge_compiler_option_fields(mut target: CompilerOptions, source: CompilerOptions, explicit_null: Vec<str>) {"]
    for name in merged:
        go, f = types[name], snake(name)
        copy = "" if go == "Tristate" or go in ENUM_TYPES or go == "*int" else ".clone()"
        out.append(f"    if {is_set(go, name).format('source')} {{ target.{f} = source.{f}{copy} }}")
    out += ["    for name in explicit_null { unset_compiler_option(mut target, name) }", "}"]
    out += ["", "priv fn unset_compiler_option(mut options: CompilerOptions, name: str) {", "    match name {"]
    out += [f"        {text(n)} => options.{snake(n)} = {unset(types[n])}," for n in merged]
    out += ["        _ => (),", "    }", "}"]

    # --showConfig. `serialize_compiler_options` renders by declared kind, so check that the reference does too.
    body = go_func("serializeCompilerOptions")
    shown = re.findall(r'^\t+result\.Set\("(\w+)", (.*)$', body, re.M)
    for name, value in shown:
        go = types[name]
        want = (r"options\.\w+ == core\.TSTrue\)" if go == "Tristate" else r"value\)" if go in ENUM_TYPES
                else r"options\.\w+\)" if go in ("string", "[]string", "*int", "[]PluginImport", "tspath.SourceMapLocation") or "collections" in go
                else r"core\.Map\(options\.\w+, func\(value tspath\.RootedDirectoryPath\) string \{" if go.startswith("[]")
                else r"serializeCompilerOptionPath\(options\.\w+\.AsPath\(\), configFilePath, caseSensitivity\)\)")
        want = r"serializeCompilerOptionEnumList\(options\.Lib, LibMap\)\)" if name == "lib" else want
        assert re.fullmatch(want, value), (name, value)
    out += ["", "/// The options `--showConfig` prints, in the reference's order.",
            f"pub const SHOW_CONFIG_OPTIONS: [str; {len(shown)}] = ["]
    out += [f"    {text(n)}," for n, _ in shown] + ["]"]

    # Which changes invalidate an incremental build.
    for go_name, doc in [
        ("CompilerOptionsAffectSemanticDiagnostics", "Whether a change between the two invalidates cached semantic diagnostics."),
        ("CompilerOptionsAffectDeclarationPath", "Whether a change between the two moves declaration files."),
        ("CompilerOptionsAffectEmit", "Whether a change between the two invalidates earlier output."),
    ]:
        compared = dict.fromkeys(re.findall(
            r"oldOptions\.(GetStrictOptionValue\(oldOptions\.\w+\)|GetPathsBasePath\(\"\"\)|\w+)", go_func(go_name)))

        def side(go_expr: str, who: str) -> str:
            if m := re.fullmatch(r"GetStrictOptionValue\(oldOptions\.(\w+)\)", go_expr):
                return f"{who}.get_strict_option_value({who}.{snake(go_names[m.group(1)])})"
            if go_expr.startswith("GetPathsBasePath"):
                return f'{who}.get_paths_base_path("")'
            return f"{who}.{snake(go_names[go_expr])}"
        out += ["", f"/// {doc}",
                f"pub fn {snake(go_name)}(old: CompilerOptions, new: CompilerOptions) -> bool {{"]
        tests = [f"{side(c, 'old')} != {side(c, 'new')}" for c in compared]
        out += ["    " + "\n        || ".join(tests), "}"]

    body = go_func("ForEachCompilerOptionAffectingBuildInfo")
    names = re.findall(r'CommandLineCompilerOptionsMap\.Get\("(\w+)"\)', body)
    assert len(names) == body.count("fn(CommandLineCompilerOptionsMap"), "unrecognized build info entry"
    out += ["", "/// The names of the options a `.tsbuildinfo` file records, in the reference's order.",
            f"pub const BUILD_INFO_OPTIONS: [str; {len(names)}] = ["]
    out += [f"    {text(n)}," for n in names] + ["]"]
    out += ["", "/// Every option, in the order of the reference's `CompilerOptions`.",
            f"pub const COMPILER_OPTION_FIELDS: [str; {len(fields)}] = ["]
    out += [f"    {text(name)}," for name, _ in fields] + ["]"]
    out += ["", "/// The option's stored value, or `.Null` when it is unset or no field has that name.",
            "pub fn CompilerOptions.get_option(options: CompilerOptions, name: str) -> ConfigValue {", "    match name {"]
    for name, go in fields:
        f = f"options.{snake(name)}"
        if go == "Tristate":
            v = f"ConfigValue.from_tristate({f})"
        elif go in ENUM_TYPES:
            v = f"ConfigValue.from_enum({f}.value())"
        elif go == "string" or go in PATH_TYPES:
            v = f"ConfigValue.from_text({f})"
        elif go == "*int":
            v = f"ConfigValue.from_integer({f})"
        elif go == "[]PluginImport":
            v = f"if {f} is .Some(xs) {{ serialize_plugins(xs) }} else {{ .Null }}"
        elif go.startswith("*collections"):
            v = f"if {f} is .Some(xs) {{ serialize_paths(xs) }} else {{ .Null }}"
        else:
            v = f"if {f} is .Some(xs) {{ ConfigValue.from_strings(xs) }} else {{ .Null }}"
        out.append(f"        {text(name)} => {v},")
    out += ["        _ => .Null,", "    }", "}"]
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default="~/ref/ts/tsc/internal")
    args = ap.parse_args()
    root = pathlib.Path(__file__).resolve().parents[2]
    t = Tables(pathlib.Path(args.ref).expanduser(), root)
    (root / "src/config/declarations_generated.blood").write_text(declarations(t))
    (root / "src/config/option_fields_generated.blood").write_text(option_fields(t))


if __name__ == "__main__":
    main()
