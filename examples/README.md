# Examples

Run them from the repository's root, after building `tsb` as [README.md](../README.md) says.

| Folder | Try | What it shows |
|---|---|---|
| [library](library) | `build/tsb -p examples/library` | A small project: it is checked and its JavaScript and source maps go to `examples/library/dist` |
| [mistakes](mistakes) | `build/tsb --noEmit examples/mistakes/orders.ts` | Six errors, with the same text and positions as `tsc` |
| [lint](lint/lint.blood) | `build/lint examples/lint/sample` | A linter in Blood whose two rules need types: promises that nobody waits for, and comparisons that never hold |
| [rename](rename/rename.blood) | `build/rename examples/library src/catalog.ts:4:3 borrowed` | A codemod in Blood that renames a name in every file. It checks the project with the new name first, and writes only with `--write` |

The last two are programs of their own on top of `ts.api`, tsb's library in [src/api](../src/api). Build them with:

```
blood --db /tmp/lint-db build example_lint.main -o build/lint
blood --db /tmp/rename-db build example_rename.main -o build/rename
```

`examples/check.sh` builds both and compares what they print with the `expected.txt` beside each.

`tsb` has commands `tsc` doesn't have, each of which shows one step of the compiler:

```
build/tsb explain 2322                                   what an error code means, with an example that causes it
build/tsb tokens examples/mistakes/orders.ts             the scanner's tokens
build/tsb ast examples/mistakes/orders.ts                the syntax tree
build/tsb resolve ./catalog.js --from examples/library/src/main.ts    where an import leads
build/tsb types examples/library/src/main.ts             the type of each name in a file
build/tsb types examples/library/src/main.ts:10:21       the type at a line and column
```
