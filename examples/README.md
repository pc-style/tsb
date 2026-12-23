# Examples

Run them from the repository's root, after building `tsb` as [README.md](../README.md) says.

| Folder | Try | What it shows |
|---|---|---|
| [library](library) | `build/tsb -p examples/library` | A small project: it is checked and its JavaScript and source maps go to `examples/library/dist` |
| [mistakes](mistakes) | `build/tsb --noEmit examples/mistakes/orders.ts` | Six errors, with the same text and positions as `tsc` |

`tsb` has commands `tsc` doesn't have, each of which shows one step of the compiler:

```
build/tsb explain 2322                                   what an error code means, with an example that causes it
build/tsb tokens examples/mistakes/orders.ts             the scanner's tokens
build/tsb ast examples/mistakes/orders.ts                the syntax tree
build/tsb resolve ./catalog.js --from examples/library/src/main.ts    where an import leads
```
