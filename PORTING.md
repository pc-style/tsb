# Porting the Go reference to Blood

The reference is `~/ref/ts/tsc/internal`. Keep its function names, order and structure so both can be read side by side.

## Names

- Functions: `getTypeOfSymbol` becomes `get_type_of_symbol`; acronyms are one word (`isJSDocNode` is `is_jsdoc_node`,
  `isJsxOpeningLikeElement` is `is_jsx_opening_like_element`). `tools/gen/names.py` has the exact rule. A reserved word
  gets a trailing underscore (`match_`), except `type`, which is `ty`, and `namespace`, which is `ns`.
- Integer constants keep the reference's names exactly: `NodeFlagsAmbient`, `SymbolFlagsClass`, `TypeFlagsUnion`.
  They are plain `u32` (`i32` where the reference has negative values).
- Kinds are enum variants without the prefix: `a.kind(n) is .Identifier | .PrivateIdentifier`. For ranges compare
  `k.ix()` with `KindFirstKeyword` and friends.
- Messages are enum variants with the reference's names: `.Cannot_find_name_0`.
- Well-known names are constants: `Atom.KW_DEFAULT`, `Atom.G_ARRAY`, `Atom.INTERNAL_CALL`. Compare atoms, never their text.

## Shapes

| Go | Blood |
|---|---|
| `node.AsBinaryExpression().Left`, `node.Expression()`, `node.Name()`, `node.Type()` | `a.left(n)`, `a.expression(n)`, `a.name(n)`, `a.ty(n)` |
| `node.Kind`, `node.Flags`, `node.Pos()`, `node.End()`, `node.Parent` | `a.kind(n)`, `a.node_flags(n)`, `a.pos(n)`, `a.end(n)`, `a.parent(n)` |
| `node.Text()` | `a.text(n)` (an `Atom`); `a.str(a.text(n))` for the characters |
| `node == nil` | `n.nil()` |
| `for _, s := range node.Statements()` | `let l = a.statements(n)`, `for i in 0..a.len(l) { let s = a.at(l, i) ... }` |
| `node.ForEachChild(f)` | `a.for_each_child(n, { c => ... })`, or `child_cursor` when the body needs `mut` access |
| `symbol.Flags()`, `symbol.Exports()` | `a.sym_flags(s)`, `a.sym_exports(s)` |
| `table.Get(name)`, `for i := range table.Len()` | `a.get(t, name)`, `for i in 0..a.table_len(t) { a.table_symbol_at(t, i) }` |
| `factory.NewIdentifier(text)` | `a.new_identifier(atom)`; set ranges with `a.set_range`, parents with `a.adopt_children` |
| `[]*Type` stored in a type, or returned | a pooled list handle (`TypeList`); build with a local `Vec<Type>`, then `c.list(v)` |
| a `map` keyed by a pointer | a `HandleMap` keyed by the handle, a `PagedMap` if it's read all the time or most handles have a value, or a field in a links record |
| a method on `Checker` | `pub fn Checker.name(mut c: Checker, ...)`, called as `c.name(...)` |
| a nil-able function parameter | an enum of the cases, or two functions |
| `core.IfElse(x, y, z)` | `if x { y } else { z }` |
| `defer`, multiple results | `defer`, a tuple |

## Blood habits that matter here

- Copy handles into locals before calling anything that takes `mut c`; never hold a borrow of a `Vec` element across it.
- Write through the index each time: `c.value_links[l].resolved_type = t`.
- A function can't call itself from a closure that changes a captured variable. `blood check` and `lower.sh` accept it, but
  the build refuses it as `bad_callback`. Walk children with a cursor instead.
- A checker holds a view of the program, so Blood refuses a closure that captures a local when it's passed beside `mut c`
  (`view_escapes`, `live_view`). Prefer an index loop: `for i in 0..c.type_count(l) { let t = c.type_at(l, i) ... }`. Where the
  reference passes callbacks around, give the function a context parameter instead of a capture:
  `c.some_type(t, want, { mut c, want, u => c.is_type_identical_to(u, want) })`. Closures without `mut c` may capture freely.
- A `view str` from the store can't be held across a `mut c` call: compare atoms, or `.clone()` the text.
- Two shapes pass while the callee ends in stubs and are refused once it has a body: a read of `c` around a call that takes `mut c`
  (`c.type_flags(c.get_apparent_type(t))`), and a field of `c` passed beside `mut c` (`c.instantiate_type(t, c.any_mapper)`). Write
  `{ let x = c.get_apparent_type(t); c.type_flags(x) }`, or a local, and `c.any_mapper.clone()`. `tools/port/nested.py --fix FILE` does it.
- `Ast.str` returns printable text: a lone surrogate becomes U+FFFD, and the 0xFE that marks internal names becomes `__`. Compare
  atoms, or read `atoms.bytes(a)`, whenever the exact text matters. Never intern what `c.str(...)` returned.
- `v[i]` borrows; `v.get(i)` clones. Iterate handles by index when the body changes the store.
- Integer arithmetic traps on overflow: use `@overflow(wrap)` for hashes, and check before subtracting from a `u32`.
- `const` arrays are read in place; put tables there, not in functions.
- Unported code calls `todo("reference_function_name")`. It never guesses a result.

## The checker

`src/check/checker.blood` explains the state. Every record is a row behind a handle, and `tools/port/draft.sh OUT checker` writes
drafts in exactly these shapes, so start from them.

| Go | Blood |
|---|---|
| `t.flags`, `t.objectFlags`, `t.symbol`, `t.alias`, `t.id` | `c.type_flags(t)`, `c.type_object_flags(t)`, `c.type_symbol(t)`, `c.type_alias(t)`, `t.i` |
| `t.AsMappedType().templateType`, `t.AsUnionType().origin` | `c.mapped_template_type(t)`, `c.union_origin(t)` (accessors in `access_gen.blood`) |
| `t.objectFlags \|= x`, `d.target = v` | `c.add_object_flags(t, x)`, `c.set_object_target(t, v)` |
| `sig.parameters`, `info.keyType`, `alias.symbol`, `root.node` | `c.signature_parameters(s)`, `c.index_info_key_type(i)`, `c.alias_symbol(x)`, `c.root_node(r)` |
| `links := c.valueSymbolLinks.Get(s)`; `links.resolvedType = t` | `let links = c.value_symbol_links.at(s.i)`; `c.value_symbol_links.rows[links].resolved_type = t` |
| `[]*Type`, `[]*Symbol`, `[]*Signature` in a signature or a record | `List<Type>`, ...: `c.len(l)`, `c.at(l, i)`, `c.first(l)`, `c.vec(l)`, `c.list(v)`, `c.append`, `c.concat`, `c.slice` |
| a slice built locally | `Vec<Type>`; `c.list(v)` turns it into a `List` |
| `getTypeListKey(types)` | `types.key()`: equal lists are the same handle |
| `keyBuilder` | `c.key([a.i, b.i, flags])` |
| `c.someCache[k]` | `Type { i: c.some_cache.get(k) }`, `c.some_cache.set(k, t.i)`; the struct's comments give each key |
| `target.instantiations[key]` | `c.instantiations.get(pair(target.i, key))`; aliases and conditional roots have maps of their own |
| `mapper.Map(t)` | `c.map_type_with(m, t)` |
| `name string` that is an identifier or property name | `Atom`; `c.a.str(x)` for the text |
| `value any` of a literal type | `Value` |
| `*ast.Diagnostic`, `diagnosticOutput *[]*ast.Diagnostic` | `Diag`, `DiagOut` (`NO_OUT` is nil; `c.new_out()`, `c.push_out`, `c.take_out`) |
| `c.error(node, diagnostics.X, name, c.TypeToString(t))` | `c.error(node, .X, [c.str(name), c.type_to_string(t), "${n}"])`; `c.str` gives an atom's text, owned, because `[str]` takes no views |
| `ast.NewDiagnostic(file, range, ..)` | `c.new_diagnostic(any_node_of_the_file, pos, end, .X, args)`; the other constructors are in src/check/errors.blood |
| `c.addDeferredDiagnostic(func() {..})` | a `DeferredDiagnostic` variant (src/check/errors.blood) |
| a context passed beside `c` | a concrete struct that holds no view: `f(mut c: Checker, mut x: MyContext)`; a generic `x: X` is refused |
| `*Relater`, `*InferenceState`, `*FlowState` | a struct passed as `mut r: Relater, mut c: Checker`, not kept in the checker |

- `c.f(c.g(x), c.h(y))` is fine when `f` takes `mut c`. `r.go(mut c, c.g(x))` is refused: put `c.g(x)` in a local first.
- `tools/port/stubs.sh` writes a `todo` stub for each function nobody has ported, from the reference's signature, so call anything you need.
  Run it after you add functions or pull. Keep the stub's signature when you port a function; if it's wrong for Blood, change it and fix the callers.
- A `todo` that runs stops the compiler with the function's name. Never replace one with a plausible value.
