# Blood limitations

What tsb ran into in Blood 0.0.19, each with the smallest program that shows it and what tsb does instead.

## `@derive(Eq)` fails on an enum of about 2,100 variants

```blood
@derive(Copy, Eq)
pub enum E { V0, V1, V2 }  // and so on to V2099
```

`rejected derive_attr: step_budget_exceeded: after 500001 steps`, although the variants have no fields. 2,050 variants
pass. `Show` fails at 2,200 as well; `Hash` and `std.arena.Ordinal` don't. The hint to raise `@budget(max_steps: ..)`
doesn't say where a derive would take it. `Msg` implements `Eq` by comparing indexes.

## An enum's tag is only reachable through a trait in `std.arena`

`@repr(u16)` fixes an enum's tag, but no cast or method on the enum reads it. `@derive(std.arena.Ordinal)` does it, which the
guide doesn't mention: `k.index()` is the variant's position as a `u64`, and `std.arena.Ordinal.of(n)` is the variant at a
position, or a trap. It works at 6,000 variants. In a release build `index()` and a generated `match` that returns the same
numbers both compile to one `movzwl`, so `Kind.ix`, `Msg.ix` and `Msg.at` cost nothing as they are.

## A function can't lend from a `const`

```blood
const T: [str; 2] = ["a", "b"]
fn t(i: u64) -> view str { T[i] }
```

`unsupported ownership: BIR ownership rule BorrowedReturn: function returns a borrowed register as owned`. Returning `str`
works and allocates nothing, because the copy still points at the constant.

## Identifiers end at 128 bytes

`syntax_error: expected an unescaped identifier (1 to 128 bytes)`. 113 of the reference's message names are longer; see the
comment on `Msg` for how they are shortened.

## A struct that holds a view and a buffer can't go through `Vec.push` or `Box.new`

```blood
struct T { up: Option<view T>, xs: Vec<u32> }
fn main() {
    let v: Vec<T> = []
    v.push(T { up: .None, xs: [1] })
}
```

`blood check` accepts it. `blood build` and `blood test` answer `BIR ownership rule BorrowedReturn: function returns a
borrowed register as owned (std.Vec.push)`. A view alone, or a `Vec` literal, is fine. `Ast` and `Atoms` are such structs:
start from a literal or `Vec.filled(n, ..)` and assign `v[i] = ..`.

The same error stops a function that moves such a struct from a parameter into a field of what it returns:

```blood
struct A { t: Option<T> = .None }
fn wrap(move t: T) -> A { A { t: .Some(move t) } }
```

A `Vec<T>` field and an assignment after the literal fail too. Building the `T` inside `wrap` works. `ConfigFile` keeps the
positions it needs as plain data instead of holding an `Ast`.

## `for x in xs` can't pass `x` next to a `mut` value of the same kind

```blood
fn T.add(mut a: T, b: T) {}
fn merge(xs: Vec<T>) {
    let all = T { up: .None, xs: [] }
    for x in xs { all.add(x) }
}
```

With `T` as above, this passes `blood check` and fails to build with `LenderKilled: lender was overwritten or dropped while a
loan was live`; so does `if xs[k] is .Some(x) { all.add(x) }`. `for k in 0..xs.len() { all.add(xs[k]) }` builds.

## A struct with a view field can't cross threads or be a constant

`std.tasks.par_map` refuses to return one (`no impl of Portable for T1`, without naming the type) even when the field is
`.None`, and `impl std.Portable` doesn't help. A `const` of one passes `blood check` and fails to build with `unsupported
const field type`. `Ast.into_parts` and `Atoms.into_parts` move the owned fields into a struct without the view, and
`from_parts` puts them back. Reading a shared store from workers, and making overlays on it there, is fine.

So a `Checker` lives and dies in one task: `LoadedProgram.run_checker` checks its files, prints their output and returns plain data.
Work that needs all checkers in between, like holding back output when any of them found an error, is done early and dropped later.

## `replace` on a slice counts as a view of it

```blood
fn strip(text: str) -> str { text[1..].replace("_", "") }
```

`rejected view_escapes`, although `replace` returns new text. Replace first and slice afterwards.

## A closure can't call the function it is in

```blood
pub struct Tree { pub kids: Vec<Tree> }
fn each(t: Tree, f: Tree -> ()) { for k in t.kids { f(k) } }
fn count(t: Tree, mut n: u64) {
    n += 1
    each(t) { k => count(k, mut n) }
}
```

`blood check` accepts it and `blood build` refuses it: `[solve] unsupported link: bad_callback (count)`. Recursive walks use
index loops instead of `for_each`.

## A program besides the manifest's `entry` can't use host services

`blood build ts.smoke.main`, with a `main` that only calls `std.sys.Stdio.write_out`, answers `[solve] unsupported generics`
unless `ts.smoke.main` is the `entry` of a `package.blood`. The same source builds as `ts.cli.main`. Each test program under
`tests/` is therefore a workspace member with its own manifest, and a member can't be a symbolic link.

## A struct with a view field refuses `fn(mut T)` callbacks in a loop

```blood
struct P { text: [u8], at: u64 }
fn P.next(mut p: P) -> bool { p.at += 1; p.at < p.text.len() }
fn P.many(mut p: P, f: fn(mut P) -> bool) { while f(mut p) {} }
fn main() {
    let p = P { text: b"abc", at: 0 }
    p.many(P.next)
}
```

`rejected cannot_mutate_immutable_borrow: cannot mutate read parameter p`, at `f(mut p)`, although `p` is `mut`. It passes with
`text: Vec<u8>`, so the scanner owns a copy of the source text and `Parser` has no view field.

Not every such closure fails: with a `mut C` struct receiver, three forms built and ran (a closure that captures locals, one that
doesn't, and two functions that recurse through each other's closures). We don't know what sets this one apart.

## A generic call on a struct with a view field breaks callbacks elsewhere in the recursion

```blood
@derive(Copy)
pub struct T { pub i: u32 }
pub struct P { pub n: u32 }
pub struct C { pub p: view P, pub n: u32, pub log: Vec<u32> }
pub fn C.at(c: C, t: T, i: u32) -> T { T { i: t.i + c.n + i } }
pub trait Host { fn look(mut h: Self, t: T) -> T }
impl Host for C { fn look(mut c: C, t: T) -> T { t } }
pub fn ask<X: Host>(mut h: X, t: T) -> T { h.look(t) }
pub fn C.other(mut c: C, t: T) -> T { if t.i == 7 { c.union_of([t], 1) } else { ask(mut c, t) } }
pub fn C.union_of(mut c: C, xs: [T], k: u32) -> T { if k > 3 { c.other(xs[0]) } else { c.map_by(xs[0], k + 1, C.other) } }
pub fn C.map_by(mut c: C, t: T, n: u32, f: (mut C, T) -> T) -> T {
    let out: Vec<T> = []
    for i in 0u32..3 {
        let s = c.at(t, i)
        out.push(f(mut c, s))
    }
    c.union_of(out, n)
}
```

`rejected cannot_mutate_immutable_borrow: cannot mutate read parameter c`, at the last line of `map_by`, although `c` is `mut`
and nothing is wrong with `map_by`. It passes when `other` doesn't call `ask`, or when `C` lacks the `p` or the `log` field.
Nearly every checker function is in one recursion, so one `f<X: Trait>(mut x: X)` called with a `mut Checker` anywhere refuses
`map_type` and its relatives.

As a default method of the trait (`fn ask(mut h: Self, t: T) -> T { h.look(t) }` inside `Host`, called `c.ask(t)`) it passes, but
is slow to check. With the name resolver written this way, 350 lines in seven default methods that the checker's recursion runs
through, `blood check` from an empty store took 99 s, 93 of them in `access`. The same code as plain `Checker` methods took
30 s, and 31 s without the resolver. So give the checker plain methods, generated if other hosts need the code too, as
`tools/gen/checker_names.py` does.

## An incremental build of mutually recursive code is slower than a build from nothing

`tools/repro/recursive_package.py /tmp/rec` writes 2,500 small methods that call each other at random (48,000 lines). On a
4-vCPU orb, one or two runs each:

| Command | Empty store | After editing one function |
|---|---|---|
| `blood check` | 3.3 to 3.8 s | 2.8 to 3.8 s |
| `blood build --dev` | 5.6 s | 32 to 34 s |
| `blood build` | 11 s | 38 s |

`--self-profile` puts 22 s of the 32 in `proof` and 6 in `replay`, both under `query check`. With 1,250 methods the dev build
after an edit takes 8 s, a quarter, so the time grows with the square of the group. The checker is one such group.

Build from an empty store: `rm -rf /tmp/bdb; blood --db /tmp/bdb build ...`. `blood check` and `blood test` don't need it.

## A struct that holds a view can't be passed `mut` beside a closure that captures

```blood
pub struct P { pub n: u32 }
pub struct C { pub p: view P, pub n: u32 }
pub fn C.each(mut c: C, f: (mut C, u32) -> bool) -> bool { f(mut c, 1) }
pub fn C.f(mut c: C) -> bool {
    let want: u32 = 4
    c.each { c, k => c.n + k > want }
}
```

`view_escapes: c holds a view of local want past its scope`. Blood has no lifetimes, so it assumes that the callback may store a
view of the capture in `c`. Without the `p` field the program checks. A capture that the closure changes is refused the same
way (`live_view`).

Give the function a context parameter with a concrete type that holds no view: `f: (mut C, Type, Type) -> bool`, or
`(mut C, mut Vec<Type>, Type) -> ()`. A generic context `x: X` is refused, because `X` could hold a view. A generic
context that travels by value works: `f: (mut C, move X, Type) -> X`.

## A loan through a view field ends at the next `mut` call

```blood
pub struct P { pub lists: Vec<Vec<u32>> }
pub struct C { pub p: view P, pub n: u32, pub log: Vec<u32> }
pub fn C.bump(mut c: C, x: u32) { c.n = c.n.wrapping_add(x) }
pub fn C.f(mut c: C, i: u64) { for x in c.p.lists[i] { c.bump(x) } }
```

`unsupported ownership: BIR ownership rule LenderKilled`, reported by lowering after the ownership check accepted the program.
It passes without the `log` field, and it passes when `P` is a parameter of `f` and not a field of `C`. Copying the view out first
(`let p = c.p`) fails with `UseUninit: reading from an uninitialized or already-moved slot` in the same struct.

Read through `c.p` again after each call: loop by index, and compare atoms where the reference holds a string.

## A service refuses a slice when its layer holds state

```blood
service Known { fn lacks(name: str) -> bool }
layer Known.Live: Known {
    let names: Vec<str> = ["ab"];
    fn lacks(name: str) -> bool { !names.contains(name) }
}
fn starts_unknown(name: str) -> bool needs { Known } { Known.lacks(name[..2]) }
```

`blood check` passes and `blood build` says `rejected view_escapes: borrowed view`, although the answer is a `bool`. `from {}` on the
operation, which the hint proposes, changes nothing. Without `names` in the layer it builds.

Call a function that hands its parameter on: `fn lacks(name: str) -> bool needs { Known } { Known.lacks(name) }`. That one takes the
slice.

## A slice returned beside another parameter counts as borrowed from both

```blood
pub struct P { pub list: Vec<u32>, pub name: str }
pub struct C { pub n: u32 }
pub fn C.bump(mut c: C, x: u32) { c.n = c.n.wrapping_add(x) }
pub fn C.list(c: C, p: P) -> [u32] from { p } { p.list }
pub fn C.f(mut c: C, p: P) { for x in c.list(p) { c.bump(x) } }
```

`LenderKilled` again, although `from { p }` says where the slice comes from. The same function returning `view str from { p }`
works. Write the accessor on `P`.

## A function pointer in a field can't be called in place

`(m.f)(1)` is `construct: malformed`, and `m.f(1)` looks for a method. Write `let f = m.f` and then `f(1)`.

## A view of a number isn't a number

```blood
pub fn first(v: Vec<u32>) -> u32 { if v.get_view(0) is .Some(x) { x } else { 0 } }
```

`expected view u32, found u32`. Use `v.get_cloned(0) ?? 0`, or an index.

## An `@inline` function can call its closure in one place only

`block_expand: remove @inline to pass a multi-site stack closure`. Drop `@inline`, or call the closure once.

## A function can't answer a view of a struct that it reaches through two indexes in one expression

`view_escapes: borrowed view (borrowed at expr 0)`, with or without `from { p }`:

```blood
pub struct Item { pub name: str }
pub struct File { pub items: Vec<Item> = [] }
pub fn item(all: Vec<File>, file: u64, i: u64) -> view Item { all[file].items[i] }
```

It compiles with the file in a variable of its own: `let f: view File = all[file]`, then `f.items[i]`. A `view str` from the same
two indexes compiles as it is.

## There is no unchecked index

An index in a hot loop always has its compare and branch. It costs little: 0.5 ns for a random read from a `Vec<u32>`, the same as
an index masked to the length, which has no branch. But it keeps the loop from being vectorized. `for x in v` and
`for i in 0..v.len()` have no check. `std.ffi.Ptr` reads without one, but every caller up to `main` then needs
`needs { std.Unsafe }`.

## Worker threads have 8 MiB of stack, and nothing changes that

`WORKER_STACK_BYTES` in `std/rt/sync.blood` is a constant, and no option or environment variable reads it. The main thread follows
`ulimit -s`, and can raise its own limit from Blood, which gave it 3 GiB when it was the first thing `main` did:

```blood
@derive(Copy) @repr(C) pub struct RLimit { pub cur: u64, pub max: u64 }
extern service StackSys { fn setrlimit(resource: i32, lim: RLimit) -> i32 = "setrlimit"; }
// in main: provide { StackSys } { StackSys.setrlimit(3, RLimit { cur: 4294967296, max: std.u64.MAX }) }
```

The manifest needs `ffi: Ffi { symbols: ["setrlimit"] }`. For workers, replacing `pthread_attr_setstacksize` works only from C: an
`@export` with that name is refused (`export symbol collides with a global the unit route's own writers own`), and `--wrap` isn't
an allowed linker flag. A 10-line C file in `c_sources` that maps 1 GiB per worker and calls `pthread_attr_setstack` did work
(recursion used 256 MiB). `par_map` also runs work on the calling thread, so both limits matter.

tsb has no C code. It raises the main thread's limit (`src/cli/stack.blood`), and a worker that meets a tree over 1,000 levels
deep leaves the file to the main thread (`Parser.gives_up_when_deep`). A program with such a file, which `SourceFile.nests_deeply`
marks, is checked on the main thread, one checker after another. Real code needs little: the most that a project in `benchmarks/` takes, all on one
checker, is 381 KiB (`zod` and `trpc`).

## Many small heap blocks don't scale over threads

Four workers that each keep 4 million `Vec<u32>`s of 1 to 16 items take 1,609 ms; one takes 360 ms for the same work per worker.
Appending the same items to one `Vec` per worker takes 128 and 103 ms. A worker also keeps only 512 KiB of freed small blocks
(`SLAB_KEEP_WORKER`) and returns the rest to the kernel, so freeing in bursts costs an `madvise` for every 16 KiB.

Keep lists as ranges in one pool (`ListPool`, `Ast.lists`), and reuse a scratch `Vec` with `clear()`, which is 5 times faster than a
new one even on one thread.

## Threads that allocate wait for each other in the kernel

Blood takes its larger blocks from glibc's `malloc`. That gives each thread an arena which grows a few pages at a time with
`mprotect`, and each call locks the memory map of the whole process. Loading `zod` (576 files) took 0.20 s on 2 cores and 0.32 s on
16, with 13,900 context switches. `perf record -e sched:sched_switch -g` shows threads in state `D` below plain `Vec` growth.

`src/cli/memory.blood` calls `mallopt` first thing in `main`, so that an arena takes its 64 MiB of addresses at once: 0.11 s and 780
switches. Any threaded Blood program on Linux can do the same with `ffi` and an `extern service`. The environment variable
`GLIBC_TUNABLES=glibc.malloc.top_pad=62000000` tries it without a build. Adding `glibc.malloc.hugetlb=1` saves another 5 to 10% of
the time for 3 to 30% more memory, but a program can't set that for itself.

Such an arena keeps what was freed. A `Vec` that doubles inside it leaves each earlier size behind, however low `M_MMAP_THRESHOLD`
is, because glibc looks at the threshold only when the arena's free end is too small. With four checkers, 89 of the 289 MB in the
arenas for `zod` were such holes. `Vec` has no way to ask for a mapping of its own. So tsb lowers `M_TOP_PAD`, `M_TRIM_THRESHOLD` and
`M_MMAP_THRESHOLD` once loading is over: 367 to 314 MB for `zod`, 752 to 673 for `effect`. With huge pages it keeps the holes,
because many of the mappings are smaller than 2 MiB and hardly any starts at a multiple of that: of 73 MB in them, 6 were in huge pages.

## The runtime overwrites a program's `mallopt` settings

```blood
extern service Malloc { fn mallopt(parameter: i32, value: i32) -> i32 = "mallopt" }
pub fn main() {
    provide { Malloc } { let _ = Malloc.mallopt(-3, 1_048_576) } // M_MMAP_THRESHOLD
    let block = Vec.with_capacity<u8>(131_072)                   // from here on it's 33,619,968
}
```

`std.rt.tune_glibc_mmap` sets `M_MMAP_THRESHOLD` to 33,619,968 and `M_TRIM_THRESHOLD` to 67,239,936, once, when the first thread asks
for a block of 128 KiB or has allocated that much in all. A preloaded `mallopt` that logs its arguments shows it. The runtime leaves
this out when `GLIBC_TUNABLES`, `MALLOC_MMAP_THRESHOLD_` or `MALLOC_TRIM_THRESHOLD_` is in the environment, so an experiment with one
of these also changes the other thresholds.

Allocate such a block first and set the values afterwards, as `src/cli/memory.blood` does. `M_TOP_PAD` and `M_ARENA_MAX` stay as they
are set.

## `to_vec` on a byte slice copies one byte at a time

```blood
fn slow(text: [u8]) -> Vec<u8> { text.to_vec() }
fn fast(text: [u8]) -> Vec<u8> {
    let copy: Vec<u8> = Vec.with_capacity(text.len())
    copy.push_bytes(text)
    copy
}
```

For 4 MB, the best of 50 runs is 1.24 ms for `slow` and 0.25 ms for `fast`. Use `push_bytes` for whole files; for short
slices it doesn't matter.

## Moving a string out of a loop's tuple passes `blood check` and fails to build

```blood
struct S { a: str }
fn main() {
    let v: Vec<S> = []
    for r in [("x", 1), ("y", 2)] { v.push(S { a: r.0 }) }
}
```

`blood build` answers `BIR ownership rule BorrowedWrite: mutating or dropping a borrowed or lending slot`. Write `r.0.clone()`.

The same answer comes for a field of a loop's variable that goes into an `Option` parameter:

```blood
struct D { text: str }
fn f(t: Option<str>) -> u64 { if t is .Some(s) { s.len() } else { 0 } }
fn all(v: Vec<D>) -> u64 { let n: u64 = 0; for d in v { n += f(.Some(d.text)) }; n }
```

Here `blood check` finds it, but not in `ComingFiles.add` of `src/vfs/held.blood`, where only `blood build` did. Take a `str` instead of the
`Option`.

## Indexing or passing a field of a call's result copies the field

```blood
// `c.file(node)` returns `view SourceFile`, whose `text` is a `str`.
contains_line_break(c.file(node).text[start..end])              // copies the whole text, then slices the copy
skip_trivia(c.file(node).text, c.a.end(node))                   // the same, in a function that has `mut c`

let file = c.file(node)
contains_line_break(file.text[start..end])                      // borrows
```

Nothing warns. The first form in the check of every arrow function cost 12% of the time to check the TypeScript compiler, whose
largest file has 3 MB. To find such copies, build with `--release --symbols` and look for calls to `__blood_retain_t_Str` and
`__blood_retain_t_Vec_*` in `objdump -d`, or for `memcpy` near the top of `perf report`.

## Link-time optimization is off by default

`blood build --release --lto thin` takes 64 s instead of 43 s on 16 cores and makes `tsb` 15 to 20% faster on one thread.
`--lto full` takes 156 s and gains no more.

## `blood build` refuses an index after a call that can change the vector's owner

`Project.identities` (`src/contentmapper/host.blood`) had this loop. `blood check` accepts it, and so does `blood build` while the
layer behind `identity` is one that always fails:

```blood
for i in 0..p.mappers.len() {
    match p.identity(i) {                       // has `mut p`
        .Err(.Initialize(d)) => return .Err(could_not_be_initialized(p.mappers[i], d)),
```

With a layer that does the work, the whole build stops with `[lower] rejected emit: unverified BIR proof (index bounds) at expr 18
(block 7 inst 3) (fn_4fbe9481...)`, without a name or a line. A small program of the same shape builds, so there is more to it.
Taking `p.mappers[i].clone()` before the call avoids it. To find such a function, make the package's entry a `main` that calls one
suspect at a time: Blood lowers only what `main` reaches, so each try takes seconds.

## A mutex in a widely used struct makes `blood build` refuse a loop elsewhere

With a field `shared: Option<[Mutex<SharedFiles>]>` in `FileLoader`, a release build stops with `[lower] rejected emit: unverified BIR
proof (index bounds) at expr 183 (block 40 inst 13) (fn_3bfc3ab9...)`, even when nothing reads the field. Without the field it builds.
`blood check` and `blood build --dev` accept both. The refused function isn't found: it's none of those that use the field, and a small
package of the same shape builds. Perhaps the optimizer takes every call with such a struct for one that can change a vector's length.
Pass the mutexes as a parameter of their own, as `FileLoader.load` does.

To find such a cause, keep the store of the failed build (`--db`): each further try fails after 25 s instead of 4 minutes.

## A package from Blood's repository stops `blood check` until it is fetched

`test_deps: [Dep { name: "verify", source: .Blood }]` in any member's manifest needs a `package.lock`, and then `blood check`
of the whole workspace answers `official dependency verify path cannot be verified against repository workspace.blood; run blood
pkg fetch` on each machine that hasn't run that. `tests/parse/properties_tests.blood` draws from `std.tape.fresh(seed)` instead and
reports the shortest failure.

`tests/model` needs the package's `Model`, so it isn't a member. A workspace inside this one can't take `../..` or a symlink to it as a
member either, so `tests/model/run.sh` copies `src/` beside the model into `build/model` and fetches the package there.

## A test with a `std.Tape` parameter can't have effects, not even `dbg`

```blood
fn small(x: u64) -> bool { if x > 5 { dbg(x) }
    x < 2 }
test "tape" (mut t: std.Tape) { assert t.pick(2) < 2 }                     // refused: unsupported link: bad_test_arg
test "seed and tape" (seed: u64, mut t: std.Tape) { assert t.pick(2) < 2 } // runs
test "with dbg" (seed: u64, mut t: std.Tape) { assert small(t.pick(2)) }   // refused: host effects require native execution
```

The parser and the printer reach `ts.todo`, which calls `dbg`. A test without parameters that makes its tapes with
`std.tape.fresh(seed)` runs natively.

## Passing on an element of a constant array copies the whole array

```blood
const NAMES: [str; 100] = ["a", "b"]  // and so on
fn same(a: str, b: str) -> bool { a.len() == b.len() && a == b }
fn find(name: str) -> u64 { for i in 0u64..100 { if same(NAMES[i], name) { return i } }; 999 }
```

Each call retains and drops all 100 strings, also with `--release`: a search takes 36 µs, and 350 µs in a table of 162 structs
of which `same` gets one field. Looking up the options in a config file spent 5 to 20 ms on that. `NAMES[i] == name`,
`NAMES[i].clone()` and `for n in NAMES` don't copy the array. Neither does a slice of it, which is what tsb uses:
`let names: [str] = NAMES`, then `same(names[i], name)`. An array of numbers or plain enums isn't affected.

## Passing a whole array to a function copies it to the stack

```blood
const SLOTS: [u8; 351] = slots()
@inline(never)
fn slot(kind: u64, slots: [u8; 351]) -> u8 { slots[kind] }  // slot(k, SLOTS) copies 351 bytes for each call
```

`slots: view [u8; 351]` copies them too. An inlined function doesn't copy, so this shows only when a function stops being inlined: with
one shared `Ast.field` that took its table this way, a check of zod made 5.4 million calls of `memcpy` instead of 0.4 million, which
cost 6.5% more instructions. `Ast.field` now gets a position in one big table, `SLOTS`, and reads the constant itself.

## A worker can't call a closure that comes from outside

```blood
fn each(mut xs: Vec<u32>, f: |mut [u32]| -> () from {}) needs { std.tasks.Tasks } {
    std.tasks.par_for_chunks_mut(mut xs, 10) { _, part => f(mut part) }
}
```

`rejected worker_violation: parallel callbacks can only read captures`, so nothing of our own can wrap `par_map` or
`par_for_chunks_mut` and take a callback. The other way round works: call the wrapper inside the callback, with a closure
written there. `Ast.merged` does it once for each column.

## A slice of a field can't go beside another field passed `mut` in a struct that holds a view

```blood
struct Store { up: Option<view Store>, names: Vec<u32> = [], index: Vec<u32> = [] }
fn fill(names: [u32], mut index: Vec<u32>) { index[0] = names[0] }
fn Store.put(mut a: Store) { fill(a.names, mut a.index) }
```

`BIR ownership rule LenderKilled: lender was overwritten or dropped while a loan was live`. It works without the view field, and
when `fill` takes `names: Vec<u32>`.

## `--db` of another checkout builds that checkout

A cache belongs to the checkout that made it. `blood --db /tmp/db build` in a second checkout prints `warning: --db '/tmp/db'
belongs to workspace '...'; using its checkout root`, compiles the first checkout's source, and writes the result into the second
one's `build/`. Tests then pass or fail for the wrong tree. Give each checkout a cache of its own.

## A release build of tsb needs more than 6 GB of memory

`blood build --symbols` with one job for each CPU is killed at an orb's limit of 6 GB for one command, and the log stays empty,
because the whole command is killed. No flag asks for fewer jobs, but the variable `BLOOD_JOBS` does: with `BLOOD_JOBS=2` and an empty
store (`--db`), the build peaks at 3.8 GB and takes 3.5 minutes on 4 CPUs. `--dev --opt 2` stays near 2.5 GB and is enough for
comparing output with tsc's, but not for timings.

The store has to be empty each time. With one from an earlier build, even one of the same tree with a few edits, `BLOOD_JOBS=2` went past
5.3 GB in five of five builds; with an empty one it peaked between 3.7 and 4.5 GB in four of four. `blood check` with the store
from before a pull of 17 commits was killed as well.

## `fork` lends out a slice of mutexes, but no vector or struct with several

```blood
struct Rows { rows: Vec<u32> }
linear struct Shards { all: Vec<Mutex<Rows>> }
fn work(s: view Shards) { s.all[0].with { mut r => r.rows.push(1) } }
// scope { .. fork { work(shards) } .. }
```

`rejected worker_violation: parallel callbacks can only read captures`, also with `view Vec<Mutex<Rows>>` as the parameter and with a
struct of two `Mutex` fields. A `[Mutex<Rows>]` parameter works, and so does a tuple of mutexes. `src/program/shared_files.blood` passes
the slice.

## `Tasks.Deterministic` runs a forked task at once, so one that waits never returns

```blood
fn wait_for_one() -> u64 needs { std.tasks.Tasks } {
    let c: std.sync.Channel<u64> = std.sync.Channel.unbounded()
    let got: u64 = 0
    scope {
        let t = fork { try { c.recv()? } catch { std.sync.ChannelClosed { .. } => 0 } }
        let _ = c.send(7)
        got = std.tasks.Task.join_ok(move t)
    }
    std.sync.Channel.release(move c)
    got
}
```

With `provide { std.tasks.PoolTasks }` it answers 7. With `std.tasks.Tasks.Deterministic` a built program stands still in `recv`, because the
layer has fibers only in the interpreter that `blood test --engine vm` uses. So `-b` with several builders can't run under that layer.

`PoolTasks` can only be provided in `main`, in a `test`, or where the function `needs` the service already. The `verify` package calls a
model's `step` without it, so it can't walk a program that needs threads. `tests/model/threads.blood` walks the states itself instead.

## `retain` inside `Mutex.with` passes `blood check` and fails `blood build`

```blood
struct Rows { rows: Map<str, str> }
fn forget(m: view Mutex<Rows>, owner: str) { m.with { mut s => s.rows.retain { _, r => r != owner } } }
```

`unsupported construct: malformed`, only from `blood build`. Put the inner call into a function that takes `mut s: Rows`.

## One refused function in the checker can use up the memory instead of being reported

`if c.len(c.get_index_infos_of_type(t)) != 0` is refused (`live_view`), because the inner call changes `c`. In a function that nothing
called yet, `blood check` said so at 3.4 GB. Once the functions of the checker that call each other called it too, `blood check` grew
until it was killed at 6 GB and printed nothing. Without that line it is back at 3.4 GB. When a check of a change dies like that, look for a
refused line in the new functions: check them before anything calls them.

A wrong type does it too. `1 << (x & 63)` with a `u32` count where a `u64` is expected is a `type_mismatch`, but in a function that the
control flow analysis calls, `blood check` ran for more than 200 s without an answer. `1u64 << (x & 63)` is right, and the check then takes
80 s. We have no small program that shows either: with 1,200 functions that call each other at random the error is reported in 1 s.

## A `move` parameter that can hold a view can't be returned inside another struct

```blood
struct Tree { up: Option<view Tree>, names: Vec<str> = [] }
struct Result { tree: Tree, count: u64 }
fn finish(move t: Tree) -> Result { let count = t.names.len(); Result { tree: move t, count } }
```

`BIR ownership rule BorrowedReturn: function returns a borrowed register as owned`, only from `blood build`, and a local in between
doesn't help. Lend the value to the function instead and put the two together where the value was made, as `compile` does with
the program and the `Compiled` of `emit_and_report`.

## A generic function can't pass a block to `Mutex.with`

```blood
fn add<T: Copy>(column: view Mutex<Vec<T>>, x: T) { column.with { mut all => all.push(x.clone()) } }
```

`rejected block_expand: a block that changes the caller's locals is blocked from expanding by the callee's callback escape ceiling`. With
`u32` in the place of `T` it works. Take the lock in the callers, as `SharedStore.add` does for each column.

## A call that leads back to its own `provide` compiles until the build is refused or killed

```blood
service Files { fn size(name: str) -> u64 }
layer Files.Plus(more: u64): Files needs { Files } { fn size(name: str) -> u64 { Files.size(name) + more } }
fn step(n: u64) -> u64 needs { Files } { Files.size("a") + answer(n - 1) }
fn answer(n: u64) -> u64 needs { Files } {
    if n == 0 { return 0 }
    provide { Files.Plus(n) } { step(n) }
}
```

A function is compiled once for each stack of layers that it can run under, and here each call adds a layer. `blood check` passes.
`blood build` says `unsupported construct: malformed` at the `provide`, but only after many rounds: with 200 functions in place of `step`
that takes 10.7 s, and 1.3 s without the recursion. In `tsb --api`, where almost every request can lead to any other, such a call took
the build from 4.2 GB to over 6 GB, where it was killed without a message.

Finish the work that needs the layer inside the `provide`, return its result, and make the call that leads back outside of it, as
`Session.mark_dirty` and `Session.note_changes` do in `src/apiserver/snapshot_changes.blood`. For the same reason, don't write a
`provide` in one branch and the same call without it in the other when the call reaches much code: both are compiled. Give the layer a
state in which it passes everything on, as `ClientFiles` has.

## `std.bytes.of_str` copies the text

```blood
fn has_colon(path: str) -> bool { for b in std.bytes.of_str(path) { if b == ':' { return true } }; false }
```

The name suggests a view, but `of_str` answers a `Vec<u8>`, so each call allocates and copies. A search of one byte in a short path
then costs more for the copy than for the search. `text.byte(i)` and `std.text.find_byte_in(text, from, to, byte)` read the text in place.

## A parameter that is a view of an atomic number is refused with `invalid_bir`

```blood
fn take(next: view std.sync.Atomic<u64>) -> u64 { next.fetch_add(1, .AcqRel) }
```

`blood check` says `unsupported construct: invalid_bir (rule 44)`, or `(rule 33)` for `load`, and in a longer function it points at a
loop or a result far from the call. Leave out `view`: parameters are borrowed anyway, so `next: std.sync.Atomic<u64>` counts on in the
caller's number.
