# What to take from other compilers

**Spend effort in the checker, on doing less work per type; keep one checker per thread; get the output exact before
adding caches Go doesn't have.** In [tsrs][ts-res], the Rust port of the same Go checker, that recipe is 1.8 to 4.2
times faster than `tsc` with default settings, and up to 6.6 times with its extra caches and scheduling (`--fast`).
[Bun 1.5's `bun check`][bun15], also a port, is 1.5 to 3.7 times faster than 7.1.2 on 16 cores.

This page is for people writing the parser, binder and checker now. Every number is the linked project's own, on its
machine, unless it says otherwise. "38k" is a private 38,000-file project tsrs measures. Instruction counts are
single-threaded.

## Checker: less work per type

| What they did | Their measurement | tsb should |
| --- | --- | --- |
| Instantiated classes and interfaces share one member list and create a member on first use | Symbols on 38k [26.0M to 12.8M][ts-cpu1]. Go 7.1.2 now does it itself (`LazyState`, `MemberLayout` in `checker/types.go`) | Port it from the start, not eager members |
| Return stored property, signature and type lists instead of copies | 15.5M property-list copies found in one run; with ten smaller fixes [-9.5% instructions][ts-cpu1] | Return slices or id ranges. Blood's `Vec.get` clones: use `v[i]` or `get_view` |
| Build unions by merging inputs that are already sorted | [-10% on mikro-orm][ts-can], 0 to -0.6% on eight others | Do it in `add_types_to_union`; the result is identical |
| Test membership in named unions with one set | [-11.3% on 38k][ts-hill] | Do it when porting `add_named_unions` |
| Reject most failed property lookups with a 64-bit filter in the table header | The filter ends [52% of lookups][ts-cpu3]. Adding it saved 0.3%, a faster search behind it 1.1% | Put a filter word in the symbol table header |
| Split rare branches out of hot functions | Three rounds of it: [-9.5% parser instructions][ts-parse] | `@inline` the fast path, `@cold` the rest, never both on one function |
| Skip the xxh3 hash when a cache key is one type id | [-1.2% on 38k][ts-cpu3] | Key by id; hash only composite keys |
| Remember `inferTypes` walks that created nothing | [-7% vscode, -12% t3code][ts-infer], about 2% or less elsewhere | Later, with a shadow mode that recomputes every hit |
| Remember flow analysis results | [-5% webpack, -2% vscode][ts-flow] | Later, same rule |

Creation order and instantiation counts are visible. They decide when TS2589 fires and the order of some
printed types, and [tsrs lists real projects][ts-hist] where `tsc` itself reports different errors at 1 and 4 checkers. So port the order as well as the result, and compare with `tsc` at the same checker count.

## Trees and memory

| Design | Their measurement | tsb should |
| --- | --- | --- |
| [Zig][zig]: nodes in parallel arrays, 13 bytes each, rare children in one `u32` array | Parsing 22% faster with 15% fewer cache misses. `zig fmt`, which reads whole nodes: 11% faster, 19% less memory, but 34.5% more cache misses | Use parallel arrays for what passes scan alone (kind, flags, parent). Keep fields read together in one record |
| [Bun][bun-hir]: one vector per node kind, `u32` ids, no node header; `Expr` is at most 20 bytes | [2.2 to 4.9 times less memory than `tsc` 7.0.2][bun-pr], checker included | Closest to what Blood is good at. Go's header alone is 32 bytes |
| [tsrs][ts-ptr]: 32-bit handles instead of pointers | Peak -14 to -15%, instructions +6.5% | Use `u32` ids, and pass slices into hot loops so the base is loaded once |
| [oxc][oxc]: arena per file, 16-byte enums, `u32` spans | About 20%, 10% and up to 5% faster parsing | One arena per file, `u32` positions |
| [oxc][oxc]: dropped an interner behind a global lock | Parallel parsing about 30% faster. tsrs's [own attempt][ts-mem2]: parse +9% | Intern per file or per thread. [swc's atoms][swc] also avoid a global lock |
| [esbuild][esb]: three full passes over the tree, symbols as file and index pairs | None published | Bind in one pass; use (file, index) for symbols |
| [biome][bio]: lossless tree that shares equal subtrees | None found | Don't copy it: formatters need every space, a checker doesn't |

Go keeps types, signatures and symbols in typed arenas with small chunks (512 bytes, `core/arena.go`) because its
collector scans them. tsb has no collector, so large chunks per checker are the better default.

## Threads

- **Private types per checker.** Go does this and defaults to 4 checkers. tsrs's shared graph lowered peak memory
  5 to 10% but [cost 6 to 18% wall time][ts-rej], because every checker waited for a serial first phase.
- **Expect repeated work.** Going from 1 to 16 checkers adds [16% more instructions on vscode and 125% on
  t3code][ts-clus]. Each checker rebuilds the library types its files touch.
- **File placement matters.** Go 7.1.2 already groups files by imports (`compiler/checkerpool.go`). Letting idle
  checkers [take files from busy ones][ts-steal] cut wall time 11 to 15% at 4 checkers on 38k and vscode, but it makes
  output depend on timing in some projects. Ship Go's placement first.
- **Bun shows the alternative.** It shares one type graph between threads and commits results under [a long list of
  ordering rules][bun-commit]. It uses far less memory, and it is not a first version.
- **Watch front-end locks.** At 64 threads, [52% of tsrs's front-end samples][ts-fe64] were in kernel lock queues,
  from 650,000 contended lock acquisitions in 0.14 s. Resolve modules into per-thread results and merge.

## Measured and rejected by tsrs

Don't spend time on these without new evidence. The [full list][ts-rej] has the reasons.

- Interning type mappers or type lists: identity is visible, and the table costs more than it saves.
- Garbage-collecting types, or rolling back failed overload attempts.
- Relating types without error reporting first and explaining only failures: it changes when TS2859 fires.
- Larger inline fast paths in `getPropertyOfType`: +2.6 to +2.9% instructions.
- Sharing variance results between checkers: 40 extra lines of output on cal-diy.
- Vectorized comment and indentation skipping: fewer instructions, 1 to 5% more cycles.
- Memory-mapped sources, `x86-64-v3` builds and a persisted front end.

## Build settings

Profile-guided optimization gave tsrs [13 to 14% fewer instructions and 7 to 14% less CPU time][ts-pgo]; link-time
optimization alone gave 2 to 3% fewer instructions. Blood has `--pgo` and `--lto thin`. Turn them on once the checker
runs real projects, and keep the training projects out of the benchmark set.

[ts-res]: https://github.com/oxc-project/tsrs/blob/514f4ae3/bench/RESULTS.md
[ts-cpu1]: https://github.com/oxc-project/tsrs/blob/514f4ae3/notes/cpu-checker.md
[ts-cpu3]: https://github.com/oxc-project/tsrs/blob/514f4ae3/notes/perf-checker-cpu3.md
[ts-can]: https://github.com/oxc-project/tsrs/blob/514f4ae3/notes/perf-tsgo-can1357-speedups.md
[ts-hill]: https://github.com/oxc-project/tsrs/blob/514f4ae3/notes/perf-icount-hillclimb.md
[ts-parse]: https://github.com/oxc-project/tsrs/blob/514f4ae3/notes/perf-parse.md
[ts-infer]: https://github.com/oxc-project/tsrs/blob/514f4ae3/notes/perf-heavy-files-infer-memo.md
[ts-flow]: https://github.com/oxc-project/tsrs/blob/514f4ae3/notes/perf-flow-union-inference.md
[ts-hist]: https://github.com/oxc-project/tsrs/blob/514f4ae3/notes/open-history-dependence.md
[ts-ptr]: https://github.com/oxc-project/tsrs/blob/514f4ae3/notes/mem-pointer-compression.md
[ts-mem2]: https://github.com/oxc-project/tsrs/blob/514f4ae3/notes/mem-round2.md
[ts-rej]: https://github.com/oxc-project/tsrs/blob/514f4ae3/notes/perf-round2-followups.md#measured-and-rejected-do-not-redo
[ts-clus]: https://github.com/oxc-project/tsrs/blob/514f4ae3/notes/perf-clustered-assignment.md
[ts-steal]: https://github.com/oxc-project/tsrs/blob/514f4ae3/notes/perf-checker-stealing.md
[ts-fe64]: https://github.com/oxc-project/tsrs/blob/514f4ae3/notes/perf-frontend-64.md
[ts-pgo]: https://github.com/oxc-project/tsrs/blob/514f4ae3/notes/perf-pgo.md
[zig]: https://github.com/ziglang/zig/pull/7920
[bun-hir]: https://github.com/oven-sh/bun/blob/eb769f9e47d05249d39f587f0b2121b1625eb12f/src/sema/hir.rs
[bun-commit]: https://github.com/oven-sh/bun/blob/eb769f9e47d05249d39f587f0b2121b1625eb12f/src/sema/check/commit.rs
[bun-pr]: https://github.com/oven-sh/bun/pull/44361
[bun15]: https://bun.sh/blog/bun-v1.5
[oxc]: https://oxc.rs/docs/learn/performance
[swc]: https://github.com/swc-project/swc/blob/65fc676f/crates/hstr/src/lib.rs
[esb]: https://github.com/evanw/esbuild/blob/f6058f8/docs/architecture.md
[bio]: https://github.com/biomejs/biome/blob/691c068/crates/biome_rowan/src/green/node_cache.rs
