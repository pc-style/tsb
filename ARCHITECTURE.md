# Architecture

tsb ports the semantics of Microsoft's TypeScript 7.1.2 compiler onto flat, handle-based stores. The reference builds a
graph of heap objects; tsb keeps every node, symbol, type and signature as a row in a column store, named by a `u32`.
That gives small records, cheap copies, no reference counting, and a program that can be shared between threads as is.

## The pipeline

1. **Load.** Read and decode files, in parallel, through the `ts.vfs` service. No compiler code touches the OS directly.
2. **Parse and bind.** One task per file scans, parses and binds into that file's own `Ast` (nodes, lists, symbols, symbol
   tables, flow nodes, atoms) plus a `SourceFile` with the facts about it. Nothing is shared, so there are no locks.
3. **Merge.** `Ast.absorb` appends each file's columns to the program's `Ast` in program order and shifts the handles.
   After this the `Program` never changes. Node handles are unique across the program, and each file owns a
   consecutive range of them, so `Program.file_of` is a binary search.
4. **Check.** N checkers share a `view Program`. Each has its own `Ast.over(program.ast)` overlay for synthetic nodes,
   transient symbols and new names, and its own types, signatures and caches. Files are assigned to checkers as in
   the reference (`src/program/checker_pool.blood`). No type crosses from one checker to another.
5. **Emit.** Transforms add nodes to an overlay of their own, in the task of the file's checker, which they ask about names. Printing
   JavaScript asks it nothing, so a thread without a checker takes the overlay's columns over and makes the text, if there is such a
   thread. Declarations are printed by their checker, whose store they are in. The texts are written once all checkers are done.

## Handles

`Node`, `NodeList`, `Symbol`, `SymbolTable`, `FlowNode`, `FlowList`, `Atom`, `Type`, `Signature`, `Mapper` and the pooled
lists are structs around one `u32` (`.i`). They are `Copy`; comparing them is identity, like comparing pointers in the
reference. **Handle 0 is nil**, and every accessor reads zero, nil or empty through it, so the reference's nil checks
become `x.nil()`. A nil list and an empty list are different handles, as they are in the reference.

An overlay store owns the handles from its `lo` upward and reads anything lower from the store beneath. Writing to a
handle that the overlay doesn't own is an index underflow, which traps.

## Files marked "contract"

The lead owns these. Additions are welcome; changes to what exists go through the lead.

| File | What it fixes |
|---|---|
| `src/ast/ast.blood` | The store: nodes, lists, symbols, symbol tables, flow, overlays, merging |
| `src/ast/node_gen.blood`, `kind_gen.blood` | Accessors, setters, factories and slot tables per kind (`tools/gen/ast.py`) |
| `src/ast/flags_gen.blood`, `src/check/flags_gen.blood` | The reference's constants (`tools/gen/flags.py`) |
| `src/ast/source_file.blood` | `SourceFile`, `ParsedFile`, `Program` |
| `src/check/checker.blood`, `src/check/types.blood` | The `Checker` struct, type and signature records, pools, caches |

## Nodes

A node has a kind, flags, a range, a parent, and fields. Fields sit in consecutive slots of `Ast.extra`: children first
in visit order, then values, then the binder's fields. `SLOT_<field>` maps a kind to that field's slot, so
`a.expression(n)` works for any kind and gives nil when the kind has no such field. Because the layout is a table, visiting
children, shifting handles and setting parents are each one loop, not one function per kind.

What every node has lies in three columns of eight-byte records, each pairing what is read together: `heads` (where the slots
start, the kind, and which of its first slots hold children), `links` (flags and parent) and `spans` (start and end). Eight bytes is
what one instruction can address.

While a file is parsed, from `Ast.start_file` to `Ast.end_file`, the three columns and `extra` end in blank rows, added 128 at a time,
so that a new node only writes the fields that aren't zero. In that time `a.next_node()` says how many nodes there are, and the length
of a column doesn't. `end_file` cuts the blank rows off. At any other time the length of each column is the number of nodes, which
`Ast.over` and every read through an overlay rely on, and an overlay never has blank rows.

The parser doesn't set parents either. `end_file` does it for all nodes of the file at once, so nothing that runs during parsing, JSDoc
and reparsing included, may call `a.parent(n)` on a node of that file. Code that adds nodes to a finished tree sets their parents
itself, with `set_parent` or `adopt_children`.

Children are visited with `let it = a.child_cursor(n)` and `a.next_child(mut it)`. The cursor holds no borrow, so the loop body
may change the store or the checker.

## Namespaces

The compiler proper is one namespace, `ts`, because Blood resolves bare names only within a namespace and the reference's
packages refer to each other constantly. Subsystems with a narrow interface have their own: `ts.vfs`, `ts.module`, `ts.config`,
`ts.cli`, `ts.lsp`, `ts.testrunner`. They write `ts.Node`, `ts.Kind` and so on.

| Directory | Contents |
|---|---|
| `src/core/`, `src/text/` | Containers; atoms, paths, positions, number formatting |
| `src/diag/` | Messages, `Diagnostic`, rendering |
| `src/scan/`, `src/parse/`, `src/bind/` | Scanner, parser, binder and flow graph |
| `src/ast/` | The store, node predicates and other AST utilities (`util_*.blood`) |
| `src/check/` | The checker |
| `src/print/`, `src/transform/`, `src/sourcemap/` | Printer, transforms, source maps |
| `src/vfs/`, `src/module/`, `src/config/`, `src/program/` | Files, module resolution, options, program construction |
| `src/incremental/` | `.tsbuildinfo` files and what a later build can reuse |
| `src/ls/` | What an editor asks about a program, in the compiler's own terms |
| `src/api/` | The library for linters, codemods and other tools; `examples/lint` and `examples/rename` use it |
| `src/apiserver/` | `tsb --api`, which the npm package `typescript` talks to: a process for each project, behind one that the client starts |
| `src/cli/`, `src/lsp/`, `src/testrunner/` | The command line, the language server, the conformance runner |
