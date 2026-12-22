#!/usr/bin/env python3
"""Writes src/text/known_atoms.blood: the names every Atoms table holds under the same id.

usage: python3 tools/gen/known_atoms.py [path to the reference's tsc/internal]

To predeclare another name, add it to GROUPS and rerun. The first ids are the keywords in the reference's `ast.Kind`
order, so a keyword's token kind is its atom id plus a constant.
"""
import os
import re
import sys

REF = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/ref/ts/tsc/internal")
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")

# (constant prefix, names). A name's constant is the prefix plus the name in UPPER_SNAKE.
GROUPS = [
    # Property and binding names the checker, binder and emitter look for.
    ("", """prototype length name value exports then done next key kind target meta json hasInstance eval arguments call
        apply bind toString valueOf toLocaleString hasOwnProperty isPrototypeOf propertyIsEnumerable defineProperty
        writable enumerable configurable iterator asyncIterator dispose asyncDispose toPrimitive toStringTag species
        unscopables isConcatSpreadable match matchAll replace search split concat push pop shift unshift slice splice
        map filter reduce forEach join indexOf add has size keys values entries resolve reject all race create assign
        freeze caller callee message cause props children ref displayName defaultProps propTypes render state context
        element attributes description raw index input groups log exec test at url resolution
        jsx jsxs jsxDEV createElement cloneElement Fragment React h
        use param returns arg argument prop property typedef callback template see link linkcode linkplain
        exception throws augments deprecated overload internal author version since enumeration
        id data options result error e i j k n x y a b c t s p v el fn cb args self window document process console"""),
    ("", "__proto__ __esModule __dirname __filename"),
    # Global types and values (G_ARRAY is "Array").
    ("G_", """Array ReadonlyArray Object Function CallableFunction NewableFunction String Number Boolean Symbol BigInt
        RegExp Promise PromiseLike PromiseConstructorLike Iterable Iterator IterableIterator IteratorObject Generator
        AsyncIterable AsyncIterator AsyncIterableIterator AsyncIteratorObject AsyncGenerator IteratorYieldResult
        IteratorReturnResult BuiltinIteratorReturn Disposable AsyncDisposable Awaited IArguments ImportMeta
        ImportCallOptions ImportAttributes TemplateStringsArray ThisType NoInfer NonNullable Omit Extract Exclude Pick
        Partial Required Readonly Record Parameters ReturnType InstanceType Uppercase Lowercase Capitalize Uncapitalize
        TypedPropertyDescriptor SymbolConstructor AbstractModuleSource Error Map Set WeakMap WeakSet Date Math JSON
        Reflect Proxy NaN Infinity ArrayBuffer DataView Int8Array Uint8Array Uint8ClampedArray Int16Array Uint16Array
        Int32Array Uint32Array Float32Array Float64Array BigInt64Array BigUint64Array
        ClassDecoratorContext ClassMethodDecoratorContext ClassGetterDecoratorContext ClassSetterDecoratorContext
        ClassAccessorDecoratorContext ClassAccessorDecoratorTarget ClassAccessorDecoratorResult
        ClassFieldDecoratorContext"""),
    ("JSX_", """JSX Element ElementType ElementClass ElementAttributesProperty ElementChildrenAttribute
        IntrinsicElements IntrinsicAttributes IntrinsicClassAttributes LibraryManagedAttributes"""),
]
# Names whose constant cannot be derived from their text.
NAMED = [
    ("STAR", "*"),
    ("USE_STRICT", "use strict"),
    ("EXPORT_EQUALS", "export="),
    ("MODULE_EXPORTS", "module.exports"),
    ("NEW_TARGET", "new.target"),
    ("IMPORT_META", "import.meta"),
]


def snake(name):
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name.strip("_"))
    s = re.sub(r"([A-Z])([A-Z][a-z])", r"\1_\2", s)
    return s.upper()


def keywords():
    kinds = open(f"{REF}/ast/kind_generated.go").read()
    order = re.findall(r"^\tKind(\w+)Keyword\b", kinds.split("KindJSDocCommentTextToken", 1)[1].split("// Names")[0], re.M)
    table = open(f"{REF}/scanner/scanner.go").read().split("textToKeyword = ")[1].split("\n}")[0]
    text = {k: t for t, k in re.findall(r'"(\w+)":\s*ast\.Kind(\w+)Keyword', table)}
    assert len(order) == len(text), (len(order), len(text))
    return [text[k] for k in order]


def internal_symbol_names():
    src = open(f"{REF}/ast/symbol.go").read()
    return re.findall(r'InternalSymbolName(\w+)\s+= InternalSymbolNamePrefix \+ "(\w+)"', src)


def main():
    atoms = [("KW_" + k.upper(), k.encode()) for k in keywords()]
    keyword_count = len(atoms)
    digits_from = len(atoms) + 1
    atoms += [(None, str(n).encode()) for n in range(16)]
    seen = {t for _, t in atoms}
    for prefix, names in GROUPS:
        for name in names.split():
            t = name.encode()
            if t not in seen:
                atoms.append((prefix + snake(name).removeprefix(prefix), t))
                seen.add(t)
    for const, name in NAMED:
        atoms.append((const, name.encode()))
        seen.add(name.encode())
    for const, name in internal_symbol_names():
        atoms.append(("INTERNAL_" + snake(const), b"\xfe" + name.encode()))
    names = [c for c, _ in atoms if c]
    assert len(set(names)) == len(names), sorted(c for c in set(names) if names.count(c) > 1)
    assert len({t for _, t in atoms}) == len(atoms)

    blob = b"".join(t for _, t in atoms)
    out = ["// Generated by tools/gen/known_atoms.py. Do not edit.", "namespace ts", ""]
    out.append("/// How many atoms every table starts with: the empty string, then the names below.")
    out.append(f"pub const KNOWN_ATOMS: u32 = {len(atoms) + 1}")
    out.append("/// Atoms 1 to this one are the keywords, in the order of the reference's `ast.Kind`.")
    out.append(f"pub const LAST_KEYWORD_ATOM: u32 = {keyword_count}")
    out.append(f'/// `"0"`; the atoms of `"1"` to `"15"` follow it.')
    out.append(f"pub const Atom.DIGIT_0: Atom = Atom {{ i: {digits_from} }}")
    out.append("pub const Atom.EMPTY: Atom = Atom { i: 0 }")
    for i, (const, text) in enumerate(atoms, 1):
        if const:
            shown = text.decode("latin-1").replace("\xfe", "\\xfe")
            out.append(f"/// `{shown}`")
            out.append(f"pub const Atom.{const}: Atom = Atom {{ i: {i} }}")
    out.append("")
    out.append("/// The known names, back to back.")
    lit = "".join("\\xfe" if b == 0xFE else chr(b) for b in blob)
    out.append(f'priv const KNOWN_TEXT: [u8; {len(blob)}] = b"{lit}"')
    out.append("/// Each known name's length, from atom 1.")
    out.append(f"priv const KNOWN_LENS: [u8; {len(atoms)}] = [")
    lens = [str(len(t)) for _, t in atoms]
    for at in range(0, len(lens), 30):
        out.append("    " + ", ".join(lens[at:at + 30]) + ",")
    out.append("]")
    with open(os.path.join(ROOT, "src/text/known_atoms.blood"), "w") as f:
        f.write("\n".join(out) + "\n")
    print(f"{len(atoms)} known atoms, {len(blob)} bytes")


main()
