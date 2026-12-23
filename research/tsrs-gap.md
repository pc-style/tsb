# Why tsrs checks in fewer instructions

[tsrs](https://github.com/oxc-project/tsrs) is a Rust port of the same Go checker. On zod it needs 6.0 billion instructions where
tsb needed 13.5. **Less than a fifth of that gap is work tsrs leaves out. The rest is the same work, which costs tsb 1.84 times as much.**
trpc shows the same factor, but there tsrs leaves out only 6% of the gap.

Measured on 23 December 2026 with callgrind, one thread, plain release builds without a profile: tsb at bcf4a34, tsrs at 514f4ae.
tsrs publishes profile-guided builds, which by its own notes need 13 to 14% fewer. Both create the same types, within 0.3%, and the same
instantiations, within 0.02%.

## zod, in millions of instructions

"Skipped" is what tsrs needs more when its shortcuts are off. "Price" is the rest of the gap: what the same work costs tsb extra.

| part | tsb | tsrs | gap | skipped | price | price ratio |
|---|---:|---:|---:|---:|---:|---:|
| member resolution | 2999 | 1030 | 1969 | 786 | 1183 | 1.65 |
| symbols, names | 1351 | 321 | 1030 | 65 | 966 | 3.51 |
| instantiation | 2024 | 1018 | 1006 | 63 | 943 | 1.87 |
| relations | 1418 | 889 | 529 | 141 | 387 | 1.38 |
| unions, intersections | 612 | 188 | 424 | 10 | 414 | 3.09 |
| indexed and property access | 543 | 190 | 353 | 91 | 262 | 1.93 |
| expressions | 545 | 218 | 327 | 26 | 301 | 2.23 |
| inference | 503 | 180 | 323 | 106 | 217 | 1.76 |
| parse | 705 | 405 | 300 | 0 | 300 | 1.74 |
| sorting, comparing | 363 | 79 | 284 | 32 | 252 | 3.27 |
| startup, files, output | 277 | 51 | 225 | 0 | 225 | 5.40 |
| control flow | 351 | 175 | 176 | 0 | 177 | 2.01 |
| conditional types | 279 | 140 | 140 | 1 | 139 | 1.99 |
| bind | 384 | 259 | 125 | 0 | 125 | 1.48 |
| contextual types | 246 | 133 | 113 | 2 | 110 | 1.81 |
| statements, declarations | 198 | 91 | 106 | 0 | 106 | 2.16 |
| signatures | 136 | 85 | 52 | 3 | 48 | 1.55 |
| calls, overloads | 268 | 224 | 45 | 1 | 44 | 1.19 |
| type nodes, declared types | 231 | 208 | 23 | 32 | -9 | 0.96 |
| printing, errors, services | 69 | 51 | 19 | 0 | 19 | 1.36 |
| other checker functions | 42 | 78 | -36 | 3 | -39 | 0.52 |
| total | 13547 | 6013 | 7534 | 1364 | 6170 | 1.84 |

The totals for trpc: tsb 8,566, tsrs 4,424, gap 4,142, of which 237 are skipped and 3,904 are price.

A helper's cost counts for the functions that call it, so a row has its share of allocation, hashing and copying. The totals are
exact. A row can be off by some 70 million, because the ports split functions differently and share names such as `add`.

## What tsrs leaves out

| Shortcut | zod | trpc |
|---|---:|---:|
| The layout of an interface that extends a mapped type is reused for other type arguments | 948 | 180 |
| Remembered flow types, inference walks, unions and indexed accesses | 397 | not measured alone |
| Remembered `export *` modules | 24 | not measured alone |
| All of them off | 1,364 | 237 |

The first is vitest's `interface Assertion<T> extends VitestAssertion<Chai.Assertion, T>`. The reference makes every member of the
mapped type again for each `T`. tsb now reuses them too, in its own way (`find_layout_model` in `src/check/members.blood`), and also
when such a mapped type is resolved for another reason. That took zod from 13,547 to 12,187 million and trpc from 8,566 to 8,308.

## Functions that tsb calls much more often

Counted on zod before that change, in builds without inlining. The change removes some of these calls, and tsrs answers some in
functions with other names.

| function | tsb | tsrs | part |
|---|---:|---:|---|
| `resolve_structured_type_members` | 6,524,081 | 1,465,299 | member resolution |
| `get_property_of_type_ex` | 2,274,177 | 660,565 | member resolution |
| `get_recursion_identity_from_target` | 1,748,428 | 509,846 | relations |
| `get_declaration_modifier_flags_from_symbol_ex` | 1,727,972 | 625,086 | symbols, names |
| `get_type_of_instantiated_symbol` | 1,279,995 | 276,141 | symbols, names |
| `is_empty_anonymous_object_type` | 1,130,164 | 239,239 | unions, intersections |
| `is_deeply_nested_type` | 822,576 | 2,044 | relations |
| `is_type_reference_with_generic_arguments` | 1,312,520 | 602,254 | instantiation |
| `compare_symbols` | 642,536 | 29,387 | sorting, comparing |
| `new_symbol` | 741,986 | 163,046 | other checker functions |
| `is_static_private_identifier_property` | 954,622 | 397,695 | symbols, names |
| `get_layout_properties_of_type` | 483,181 | 42,853 | member resolution |
| `get_value_member_of_resolved_object_type` | 656,734 | 228,068 | member resolution |
| `get_members_of_symbol` | 448,895 | 36,894 | symbols, names |

Three have a cause that is easy to see:

- `is_empty_anonymous_object_type` asks for the members of a symbol 423,914 times, tsrs about 12,000 times.
- Sorting symbols takes 618,403 comparisons. tsrs sorts by a key it makes once for each symbol.
- `resolve_structured_type_members` mostly runs on types that are resolved already. tsrs tests that before some of its calls.

## How to repeat it

`tools/profile/compare.py` reads the counts. It needs `~/ref/ts` and the source of tsrs.

```sh
# tsb: with names, and once more without inlining for the calls
blood --db /tmp/reldb build --release --lto thin --symbols -o ~/prof/tsb
blood --db /tmp/o0db build --release --opt 1 --lto off --symbols -o ~/prof/tsb-calls

# tsrs: needs cmake and the Rust version it pins
git clone https://github.com/oxc-project/tsrs ~/ref/tsrs-src/tsrs && cd ~/ref/tsrs-src/tsrs && git checkout 514f4ae
export CARGO_PROFILE_RELEASE_STRIP=none CARGO_PROFILE_RELEASE_DEBUG=line-tables-only
cargo build --release --locked -p tsrs_cli && cp target/release/tsrs ~/prof/tsrs

# tsrs with switches for the two shortcuts that have none, in a copy
cp -r . ../switches && cd ../switches/crates/tsrs_checker/src
sed -i 's/c.export_star_cache_enabled = true;/c.export_star_cache_enabled = std::env::var_os("AB_EXPORTS").is_none();/' checker.rs
sed -i 's/let layout = if base_types/let layout = if std::env::var_os("AB_LAYOUT").is_none() \&\& base_types/' checker_09.rs
cd ../../.. && cargo build --release --locked -p tsrs_cli && cp target/release/tsrs ~/prof/tsrs-switches

# tsrs without inlining, in another copy. Counting with it takes over 10 minutes.
cp -r ../tsrs ../calls && cd ../calls
rg -l inline --type rust crates/tsrs_{checker,ast,core,binder}/src | xargs sed -i -E 's/#\[inline(\(always\))?\]/#[inline(never)]/'
CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16 CARGO_PROFILE_RELEASE_OPT_LEVEL=1 RUSTC_BOOTSTRAP=1 \
  RUSTFLAGS="-Zinline-mir=no -Cllvm-args=-inline-threshold=-100000 -Cllvm-args=-inlinehint-threshold=-100000" \
  cargo build --release --locked -p tsrs_cli && cp target/release/tsrs ~/prof/tsrs-calls

# Counts, from the root of tsb
count=tools/profile/count.sh
for b in tsb tsrs tsb-calls tsrs-calls; do $count ~/prof/$b zod ~/prof/$b-zod.cg; done
AB_LAYOUT=1 AB_EXPORTS=1 TSRS_FLOW_MEMO=0 TSRS_INFER_MEMO=0 TSRS_UNION_CACHE=0 TSRS_IA_MEMO=0 \
  $count ~/prof/tsrs-switches zod ~/prof/tsrs-off-zod.cg

compare="python3 -I tools/profile/compare.py"
$compare parts ~/prof/tsb-zod.cg ~/prof/tsrs-zod.cg ~/prof/tsrs-off-zod.cg
$compare calls ~/prof/tsb-calls-zod.cg ~/prof/tsrs-calls-zod.cg 40
$compare callers ~/prof/tsb-calls-zod.cg ~/prof/tsrs-calls-zod.cg get_members_of_symbol
```
