# Blood limitations

What tsb ran into in Blood 0.0.19, each with the smallest program that shows it and what tsb does instead.

## `@derive(Eq)` fails on an enum of about 2,200 variants

```blood
@derive(Copy, Eq)
pub enum E { V0, V1, V2 }  // and so on to V2199
```

`rejected derive_attr: step_budget_exceeded: after 500001 steps`, although the variants have no fields. 1,800 variants
pass. The hint to raise `@budget(max_steps: ..)` doesn't say where a derive would take it. `Msg` implements `Eq` by
comparing indexes.

## No conversion between an enum and its tag

`@repr(u16)` fixes an enum's tag, but there is no way to read it or to build a variant from a number. `Msg.ix` and `Msg.at` are
generated matches with 2,248 arms.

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
