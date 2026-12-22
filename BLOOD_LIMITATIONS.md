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
