# Why tsrs checks in fewer instructions

[tsrs](https://github.com/oxc-project/tsrs) is a Rust port of the same Go checker. On zod it needs 6.0 billion instructions where
tsb needed 13.5. **Less than a fifth of that gap is work tsrs leaves out. The rest is the same work, which costs tsb 1.84 times as much.**
trpc shows the same factor, but there tsrs leaves out only 6% of the gap.

Measured on 23 December 2026 with callgrind, one thread, plain release builds without a profile: tsb at bcf4a34, tsrs at 514f4ae.
tsrs publishes profile-guided builds, which by its own notes need 13 to 14% fewer. Both create the same types, within 0.3%, and the same
instantiations, within 0.02%.

## At 4d115b7, in millions of instructions

Most of the gap has been closed since: tsb is at 1.07 times tsrs's instructions on zod, at 1.19 times on trpc and at 1.18 times on effect.
The types and instantiations equal tsc's. This is one count of each program, sorted by the gap on zod:

| part | zod: tsb | tsrs | gap | trpc: tsb | tsrs | gap | effect: tsb | tsrs | gap |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| unions, intersections | 382 | 170 | 212 | 259 | 109 | 150 | 1899 | 721 | 1178 |
| symbols, names | 608 | 455 | 153 | 400 | 260 | 140 | 2247 | 1769 | 478 |
| parse | 517 | 405 | 112 | 1190 | 912 | 278 | 1685 | 1433 | 252 |
| relations | 912 | 803 | 109 | 396 | 326 | 70 | 3133 | 2127 | 1006 |
| startup, files, output | 131 | 51 | 80 | 508 | 257 | 251 | 362 | 145 | 217 |
| sorting, comparing | 92 | 63 | 29 | 68 | 45 | 23 | 490 | 314 | 176 |
| signatures | 99 | 75 | 24 | 49 | 37 | 12 | 354 | 303 | 51 |
| inference | 198 | 177 | 21 | 96 | 85 | 11 | 1313 | 1038 | 275 |
| statements, declarations | 95 | 87 | 8 | 61 | 50 | 11 | 585 | 486 | 99 |
| printing, errors, services | 54 | 48 | 6 | 52 | 50 | 2 | 106 | 100 | 6 |
| expressions | 204 | 199 | 5 | 131 | 113 | 18 | 831 | 717 | 114 |
| contextual types | 122 | 125 | -3 | 65 | 58 | 7 | 339 | 267 | 72 |
| calls, overloads | 163 | 174 | -11 | 72 | 76 | -4 | 445 | 480 | -35 |
| bind | 243 | 259 | -16 | 431 | 496 | -65 | 776 | 815 | -39 |
| indexed and property access | 161 | 178 | -17 | 97 | 96 | 1 | 614 | 619 | -5 |
| conditional types | 117 | 137 | -20 | 72 | 77 | -5 | 437 | 410 | 27 |
| control flow | 152 | 172 | -20 | 75 | 94 | -19 | 866 | 1044 | -178 |
| type nodes, declared types | 198 | 237 | -39 | 114 | 117 | -3 | 720 | 681 | 39 |
| other checker functions | 64 | 111 | -47 | 52 | 74 | -22 | 201 | 364 | -163 |
| instantiation | 980 | 1048 | -68 | 517 | 561 | -44 | 3382 | 3116 | 266 |
| member resolution | 966 | 1037 | -71 | 569 | 529 | 40 | 3196 | 3457 | -261 |
| total | 6458 | 6013 | 445 | 5276 | 4420 | 856 | 23981 | 20406 | 3575 |

**On effect, unions and relations are 2,184 of the 3,575 million.** Instantiation is below tsrs on zod and trpc, and above it on effect:
there `some_property_reduces_to_never` takes 452 million where tsrs takes 136.

**Sorting and comparing is below tsrs since types have sort keys**: 58 to 63 on zod, 40 to 45 on trpc and 311 to 314 on effect, counted
on 729232e. A key is one number that decides most comparisons of a type; tsrs has none. The keys take memory: 8 bytes for each type and up
to half as much again to spare, which was 7 MB on zod and 23 MB on effect.

## What only shows on effect

effect has 1.9 times the types of zod and 2.8 times the instantiations, and took 3.6 times the instructions at ae9b41f. **It is work that zod
hardly has, and not memory that gets slower.** The lookups that wait for memory take a smaller share of the time than on zod:

| share of the samples | zod | effect |
|---|---:|---:|
| `U64Map.get` | 8.9% | 6.5% |
| `ListPool.settle` | 5.9% | 5.0% |
| `KeyTable.intern` | 2.1% | 1.4% |

That is one run each with `perf record -e cpu-clock:u -F 2000`, one thread, 4,002 and 12,846 samples, on an orb with 4 CPUs (Xeon, 2.6 GHz).
In a simulated second-level cache of 1.25 MB, tsb misses 41 million times on effect and tsrs 34 million.

These functions grew much faster than the project. In millions of instructions at ae9b41f:

| function | zod | effect | tsrs on effect |
|---|---:|---:|---:|
| `infer_from_literal_parts_to_template_literal`: a string literal is compared with each template of a union | 0 | 501 | 24 |
| `some_property_reduces_to_never`: names that several types of an intersection have | 98 | 456 | 136 |
| `compare_types`, to sort unions | 41 | 363 | 87 |

The second takes 237 since 88f799a. A smaller one: the caches of active mappers take 732,000 entries past the 16 that they keep in a list,
on zod 9,000.

**Placing new lists side by side in the table of `ListPool` gained too little to keep.** Their largest item chose the place, because it is
mostly new too. In one sampled run of effect each, the table's own time fell from about 345 to 263 ms. But of the whole checks, only zod
with four checkers was faster in both rounds. Change of the median of 8 to 30 alternating pairs in each round, against 672bd86, where
runs vary by about 5%:

| wall time | one checker | four checkers |
|---|---|---|
| zod | -0.7%, +2.7% | -3.0%, -5.1% |
| trpc | -1.3%, -0.4% | -1.1%, 0% |
| effect | 0%, -4.4% | +3.0%, 0% |

zod needed 1.3% more instructions, and in a benchmark of lists that share their largest item, interning took about 20% longer.

The rest of this page is about bcf4a34.

## Memory at 6acb776

**With four checkers, tsb peaks 3% above tsrs on effect, 24% on trpc and 31% on zod.** Median of 9 runs on an orb with 4 CPUs, runs
interleaved, in MB. tsrs is 7.1.0 from npm, tsb a release build without a profile:

| | loading alone (`--noCheck`): tsb, tsrs | one thread: tsb, tsrs | four checkers: tsb, tsrs |
|---|---:|---:|---:|
| zod | 116, 74 | 295, 203 | 351, 267 |
| trpc | 209, 177 | 296, 219 | 333, 268 |
| effect | 287, 224 | 640, 550 | 652, 632 |

Finding the rows of sparse link tables by hash, which 6acb776 brought, takes no more time on 16 CPUs. Four checkers, tsb alone, against
its parent c2a7045, medians of interleaved runs (41 each on zod and trpc, 15 on effect):

| | c2a7045 | 6acb776 |
|---|---:|---:|
| zod | 0.59 s, 407 MB | 0.59 s, 399 MB |
| trpc | 0.51 s, 392 MB | 0.51 s, 375 MB |
| effect | 2.01 s, 746 MB | 1.93 s, 697 MB |

The 0.08 s on effect count as noise, because the best runs took 1.80 and 1.83 s. The times on 4 CPUs are in `research/blood.md`, under
"Sparse tables by hash".

What tsb's memory holds when malloc's blocks take the most, with four checkers, in MB. Each number is the median of three runs of
`tools/profile/blocks.py`, so a column doesn't add up to its total. Runs differ: the holes on zod took 37, 40 and 83.

| | zod | trpc | effect |
|---|---:|---:|---:|
| types, signatures, mappers, inferences | 89 | 41 | 128 |
| loading, and other threads | 64 | 112 | 180 |
| holes in malloc's arenas, stacks | 40 | 62 | 55 |
| `ListPool`, `KeyTable` | 24 | 14 | 53 |
| `U64Map` | 21 | 12 | 31 |
| the binary and libraries | 21 | 21 | 21 |
| `PagedMap`, `DenseMap`, `PagedBytes` | 18 | 16 | 47 |
| rows of link tables | 18 | 14 | 41 |
| blocks below 64 KiB | 16 | 31 | 34 |
| symbols and their tables | 12 | 11 | 18 |
| lazy members | 8 | 3 | 10 |
| other tables of the checkers | 4 | 2 | 18 |
| `HandleMap`, and what finds the rows of link tables | 2 | 1 | 8 |
| total | 341 | 333 | 646 |

The same count for tsrs isn't possible from its binary. It has no symbols, and `MIMALLOC_SHOW_STATS=1` prints sizes instead of tables:
on zod 36 MiB go through mimalloc, while 256 MiB are resident. The rest is in large mappings that tsrs makes itself.

## Memory on VS Code

**With four checkers tsb peaks at 4,085 MiB and tsrs at 2,655. But 680 MiB of that gap is memory that tsrs gives back early: with
`TSRS_FREE_LEAVES=0` it peaks at 3,336.** Those are the trees and symbols of 3,670 test files that no other file imports. tsrs
frees them once they are checked, if nothing gets written. Measured on 4 CPUs: tsb at f26f48b, median of 14 runs; tsrs built from
source, two runs of each kind.

Before 6acb776 tsb peaked at 4,587 MiB. Its four checkers reserved 3,320 MB and used 2,375, about 420 bytes for each type. The largest part
was maps from nodes and symbols to rows, with 1,238 MB. `signature_links` filled 8% of its slots, `type_node_links` 7% and `node_links` 2%.

### Giving back the pages of checked test files doesn't pay

The rows of a file lie side by side in the columns of the store, so `madvise(MADV_DONTNEED)` can give whole pages back while the columns
stay as they are. We tried that at 49ea4fa for these 3,670 files and 43 others that nobody imports. They have 782 MB of rows. **Small pages
save 614 to 664 MiB but make the check 4 to 6% slower. Huge pages cost no measurable time, but save only 132 MiB. So tsb keeps the rows.**
Mean differences over pairs of runs with and without it, with their standard errors, release builds, four checkers on 4 CPUs. All runs
printed the same errors:

| pages | order of loading | rows in whole pages | peak | time | CPU time | pairs |
|---|---|---:|---:|---:|---:|---:|
| 4 KiB | as it is | 756 MB | -614 ± 9 MiB | +5.7 ± 1.7% | +5.3 ± 1.5% | 9 |
| 4 KiB | tests last | 774 MB | -664 ± 12 MiB | +4.2 ± 1.3% | +4.3 ± 0.9% | 9 |
| 2 MiB | as it is | 123 MB | -100 ± 30 MiB | +3.7 ± 5.8% | +7.3 ± 3.9% | 3 |
| 2 MiB | tests last | 146 MB | -132 ± 24 MiB | +0.4 ± 2.3% | +0.5 ± 2.2% | 9 |

Loading the tests last does put them side by side: 96% of the nodes in the second half of the store are theirs. But a page of 2 MiB has the
nodes of about 70 files, and what only tests import is loaded between them. In the last 30% of the store, 85 such files have 1.5% of the
nodes, and each of them keeps the pages it lies in. A place of their own for these files would change that, but it's a second kind of
store.

It also takes more than a small change in one place:

- Each file has to remember its rows in every column, the record types need a fixed layout, and the checkers' threads need access to the
  system call.
- The checker can still ask for a freed file. To name a type in an error, `get_alternative_containing_modules` goes through all modules.
  With freed pages locked instead of empty, a small project made for this crashed there. VS Code didn't, and the test suite wasn't run this
  way. tsrs has a check in such places (`is_unreadable_check_leaf`).

## zod at bcf4a34, in millions of instructions

"Skipped" is what tsrs needs more when its shortcuts are off. "Price" is the rest of the gap: what the same work costs tsb extra.

| part | tsb | tsrs | gap | skipped | price | price ratio |
|---|---:|---:|---:|---:|---:|---:|
| member resolution | 2793 | 1058 | 1736 | 796 | 939 | 1.51 |
| symbols, names | 1440 | 315 | 1125 | 60 | 1065 | 3.84 |
| instantiation | 1907 | 981 | 926 | 56 | 871 | 1.84 |
| unions, intersections | 684 | 192 | 491 | 10 | 481 | 3.37 |
| relations | 1372 | 884 | 488 | 142 | 346 | 1.34 |
| expressions | 566 | 207 | 359 | 26 | 332 | 2.42 |
| indexed and property access | 493 | 184 | 309 | 90 | 219 | 1.80 |
| parse | 705 | 405 | 300 | 0 | 300 | 1.74 |
| sorting, comparing | 379 | 83 | 296 | 32 | 264 | 3.29 |
| inference | 453 | 189 | 264 | 114 | 150 | 1.49 |
| other checker functions | 324 | 82 | 241 | 0 | 241 | 3.90 |
| startup, files, output | 275 | 51 | 224 | 0 | 224 | 5.37 |
| control flow | 351 | 175 | 176 | 0 | 176 | 2.01 |
| conditional types | 274 | 142 | 132 | 1 | 131 | 1.92 |
| bind | 384 | 259 | 125 | 0 | 125 | 1.48 |
| type nodes, declared types | 321 | 197 | 124 | 30 | 94 | 1.41 |
| contextual types | 231 | 139 | 92 | 3 | 89 | 1.63 |
| statements, declarations | 174 | 93 | 81 | 0 | 81 | 1.88 |
| signatures | 115 | 86 | 29 | 3 | 26 | 1.29 |
| printing, errors, services | 64 | 50 | 14 | 0 | 14 | 1.28 |
| calls, overloads | 242 | 239 | 2 | 1 | 1 | 1.00 |
| total | 13545 | 6013 | 7532 | 1364 | 6168 | 1.84 |

The totals for trpc: tsb 8,566, tsrs 4,424, gap 4,142, of which 237 are skipped and 3,904 are price.

A helper's cost counts for the functions that call it, so a row has its share of allocation, hashing and copying. The totals are
exact. A row can be off by some 70 million, because the ports split functions differently and share names such as `add`.

**Compare rows only after `tools/profile/inlined.py`, and check a gain against the total.** A count charges inlined code to the
function it ended up in. Marking a function `@inline` then empties its own row and fills those of its callers: one change took
389 million from the row of member resolution, but only 109 from the check. The script gives each instruction back to the function
it was written in, in both compilers. Without it, rows of this table were off by up to 282 million.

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

## What makes the same function cost more

Three causes repeat everywhere. **Reading a field through a handle costs tsb about 6 instructions, where tsrs follows a pointer with
one. A field of a node or a symbol costs 6 or 7 more, to find out which store has it. And tsb makes twice as many calls.** Copying
records costs nothing measurable, and looking up `Links` at most 2% of the check.

Ten functions that both compilers call about equally often and that do the same work, in instructions of one call. The columns after
the totals say what tsb's extra instructions are for; a negative number is one that tsrs spends more.

| function | calls, tsb and tsrs | tsb | tsrs | bounds | address | which store | registers, call | read before a loop | asserts | moves, stack | rest |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `get_conditional_flow_type_of_type` | 267,452, 267,098 | 266 | 176 | 29 | 5 | 50 | 0 | 0 | -13 | 13 | 7 |
| `get_type_arguments` | 878,888, 717,484 | 52 | 31 | 12 | 7 | 0 | 1 | 0 | 4 | 2 | -5 |
| `get_type_facts_worker` | 540,740, 507,631 | 67 | 46 | 5 | 1 | 0 | 9 | 0 | 0 | 2 | 3 |
| `get_generic_object_flags` | 733,565, 723,805 | 48 | 35 | 6 | 1 | 0 | 2 | 0 | -1 | 5 | 0 |
| `compare_signatures_related` | 109,834, 109,834 | 317 | 258 | 27 | 4 | 6 | 3 | -2 | -1 | 4 | 16 |
| `find_resolution_cycle_start_index` | 266,895, 266,867 | 114 | 47 | 3 | -2 | 0 | 1 | 58 | 0 | 1 | 7 |
| `is_weak_type` | 308,154, 308,004 | 88 | 36 | 18 | 9 | 3 | 3 | 1 | 3 | 10 | 6 |
| `get_contextual_type` | 293,110, 293,514 | 84 | 54 | 5 | 2 | 10 | 1 | 0 | -1 | 10 | 4 |
| `get_actual_type_variable` | 486,368, 441,200 | 47 | 31 | 9 | 3 | 0 | 3 | 0 | 0 | 1 | 0 |
| `get_assignment_target` | 347,704, 279,210 | 64 | 18 | 7 | 0 | 9 | 15 | 0 | 0 | 11 | 4 |
| sum | | 1148 | 731 | 119 | 31 | 78 | 39 | 58 | -9 | 59 | 42 |

- "Bounds" is the compare and the branch, and the load of the length.
- "Address" loads the list's pointer and multiplies the index.
- "Which store" is the test of `lo` and `up` in `Ast`.
- "Registers, call" is saving registers, making the stack frame, the call and the return. It is the same in both, about 15.
- "Read before a loop" is one function's problem: when `c` can't change in a loop, LLVM loads the pointer and length of every list that
  the loop might read before it starts, and keeps them on the stack. `find_resolution_cycle_start_index` pays 58 for that and
  uses few of them.

The whole check of zod, sorted the same way, in millions, with tsb after the reuse of layouts:

| what for | tsb | tsrs | gap |
|---|---:|---:|---:|
| registers, call | 2602 | 1054 | 1548 |
| bounds | 1424 | 52 | 1372 |
| which store | 601 | 0 | 601 |
| address | 654 | 214 | 440 |
| moves, stack | 1882 | 1070 | 812 |
| asserts, overflow checks | 297 | 193 | 104 |
| read before a loop | 28 | 7 | 21 |
| rest: comparing, jumping, reading and writing fields, arithmetic | 4310 | 3292 | 1018 |
| total | 11799 | 5883 | 5916 |

Bounds, address and which store are the price of handles, and 41% of the gap. Registers and calls are 26%.

- **Calls:** 204 million in tsb, 99 in tsrs, for about 11 to 13 instructions each. 875 million of tsb's 2,214 for registers are in
  functions that usually return without calling anything (tsrs: 272). There a rare long path was inlined into a short one, and
  `@inline(never)` on the long path removes most of it. `Links.at`, `U64Map.get`, `Ast.table_find` and `structured_row_mut` are helpers
  where one change helps every caller.
  `tools/profile/frames.py` lists such functions. On zod it finds 342 that spend 1,058 of 11,848 million instructions this way.
- **Bounds:** 513 million checks. `types` has 90 million of them, node kinds 51, symbols 33, the list pool 25, `objects` 15. About a
  quarter check a list that the same call has checked before, because a call or a join of two branches came in between.
- **Which store:** 91 million tests, 50 for nodes and lists and 41 for symbols and their tables. All of them are in the accessors of
  `src/ast/ast.blood` and `node_gen.blood`. A checker's store could keep the shared columns itself, without the test of `up`, for
  about 2 to 3 instructions less each. Blood 0.0.19 refused both forms we tried: with a slice for each column, 35 functions that call
  a closure with `mut c` no longer check, and a `view Vec` with an empty constant as its default isn't lowered (`invalid_bir`).
- **`Links`:** 12 million lookups of 13 instructions, and the frames of `Links.at`: 260 million at most, 2% of the check.

These are instructions, not time. A check that never fails is predicted well, so it costs less time than its share here.

## Small programs: huge pages buy time with memory

Pages of 2 MiB make loading faster, but in a small program each thread and each table leaves most of its last page unused. **tsb uses them
from 0.5 MiB of text on, lib files included. Waiting for 8 MiB would bring all small projects below the memory of `tsc`, but costs 11 to 23%
of their time, where tsrs is ahead already.**

Measured on 23 December 2026 on 4 logical CPUs. Each value is the median of 40 interleaved runs. The change in time is the median of the
paired differences.

| | from the start | after 8 MiB | time | peak of `tsc` |
|---|---:|---:|---:|---:|
| modules | 106 ms, 75 MiB | 113 ms, 53 MiB | +11% | 65 MiB |
| types-node | 68 ms, 75 MiB | 80 ms, 54 MiB | +23% | 83 MiB |
| types-react | 112 ms, 94 MiB | 132 ms, 71 MiB | +15% | 104 MiB |
| openapi-types | 173 ms, 118 MiB | 211 ms, 92 MiB | +22% | 109 MiB |

Peaks grow with the number of threads. With a preloaded library that reports 16 CPUs, the four took 103, 111, 127 and 159 MiB from the
start, and 57, 65, 79 and 104 MiB after 8 MiB. No times were taken that way.

The variant never landed. It was measured on an older `main`, with malloc's settings after loading as they are now. It counts only the
program's own files, and gives huge pages from the start to programs whose config names 32 files or more, so that zod and larger ones lose
nothing. Its shared store also starts small, which saves 1 to 4 MiB.

What tsb does now, against huge pages from the start, in 40 runs of one binary: "hello" 17.6 to 14.4 ms and 45 to 21 MiB, "errors" 18.7 to
17.1 ms and 50 to 24 MiB. types-node takes 4% longer and 74 to 67 MiB, because it reads its lib files before it gets such pages. The other
small projects save 5 to 9 MiB, and their time changes by less than 2%.

Asking the system for 4 to 256 small pages at once saves only about a quarter of what a first touch costs. A page of 2 MiB saves about 60%.
So only touching less memory would help both: types-node takes 10,500 page faults with small pages, and tsrs 4,700.

### Tables in mappings of their own save memory and cost time

With huge pages, the checkers' tables grow in malloc's arenas, and each size that a table had before leaves a hole. After loading, we gave
blocks from 1 MiB on a mapping of their own, which the system moves without a copy and takes back at once. **That saves 7 to 19% of the
memory, but zod takes 5% longer on 16 CPUs, trpc 2% and effect 3%, so the tables stay in the arenas.** So does a limit of 4 MiB, also with
arenas that grow by 4 MiB instead of 256 KiB.

Whole checks with four checkers, plain builds of 9af7c35 with and without the change. On 16 logical CPUs, medians of 31 interleaved rounds,
15 for effect:

| | in the arenas | from 1 MiB | from 4 MiB | from 4 MiB, arenas by 4 MiB |
|---|---:|---:|---:|---:|
| zod | 0.60 s, 408 MB | 0.63 s, 330 MB | 0.63 s, 365 MB | 0.62 s, 388 MB |
| trpc | 0.53 s, 392 MB | 0.54 s, 327 MB | 0.53 s, 352 MB | 0.52 s, 371 MB |
| effect | 1.91 s, 742 MB | 1.96 s, 642 MB | 2.01 s, 711 MB | 2.02 s, 727 MB |

On 4 logical CPUs, medians of 40 interleaved rounds, 15 for effect, whose single runs vary by more than the difference:

| | in the arenas | from 1 MiB | page faults |
|---|---:|---:|---:|
| zod | 0.551 s, 337 MiB | 0.564 s, 297 MiB | 11,800 to 38,200 |
| trpc | 0.549 s, 334 MiB | 0.556 s, 310 MiB | 11,700 to 24,800 |
| effect | 1.97 s, 664 MiB | 2.07 s, 609 MiB | 58,900 to 91,000 |

A mapping below 2 MiB gets small pages, which explains the page faults. The variants with 4 MiB don't have the extra ones and are no faster, so
page faults can't be the whole reason. We didn't look further. With one thread the times on 16 CPUs were equal within the noise.

## Sharing small functions saves cache misses, and little time

Functions like `Ast.field` were copied into hundreds of callers, and the copies push each other out of the instruction cache. We made
some of them one function each, one group at a time. **Two groups stay: `Ast.field`, and the lookups in `U64Map` and `ListPool`. The
other two saved few misses and mostly took longer, so they are inlined again.**

Measured on 24 December 2026 with `tools/release.sh`'s build on 4 logical CPUs. Each row is compared with the row above it, and the first
with f2b5331. The misses are from valgrind's simulation. The times are wall times of 16 rounds, with each build linked at four addresses,
because the place of the code alone moves a time by about 1.5%; the ± is the standard error from that spread.

| shared | misses, zod and trpc | instructions, zod and trpc | | zod | trpc | effect |
|---|---:|---:|---|---:|---:|---:|
| `Ast.field` (kept) | -3.8%, -3.3% | +0.6%, +0.7% | 1 checker | -1.3% ±0.9 | -1.1% ±0.9 | -1.1% ±0.6 |
| | | | 4 checkers | +0.2% ±1.1 | -2.3% ±1.0 | -0.2% ±1.0 |
| `sym_declarations`, `sym_value_declaration` | -1.6%, -1.7% | +0.2%, +0.2% | 1 checker | +1.5% ±1.2 | -1.4% ±1.4 | +0.6% ±0.7 |
| | | | 4 checkers | +0.5% ±1.4 | +1.6% ±0.6 | +0.1% ±0.6 |
| `U64Map.get`, `U64Map.set`, `ListPool.settle` (kept) | -4.7%, -4.0% | +0.4%, +0.2% | 1 checker | -1.7% ±1.9 | -0.1% ±1.3 | -0.7% ±0.9 |
| | | | 4 checkers | -0.2% ±0.6 | -0.9% ±0.8 | -0.8% ±0.8 |
| `Ast.get`, `Parser.take_identifier` | -1.1%, -1.9% | +0.3%, +0.4% | 1 checker | +2.3% ±2.4 | +1.6% ±1.3 | -0.4% ±0.7 |
| | | | 4 checkers | +0.9% ±2.3 | +3.1% ±2.4 | -1.7% ±2.3 |

Most of these times are within their error, so the misses and the direction of all six times decided. The machine was slower and less even
during the last group. The two groups that stay were not measured together without the second one.

What is left is spread thin. The functions with the most copies, such as `type_flags`, `row_of` and `ListPool.len`, cost 130 to 350 misses
for 1,000 runs, where `Ast.field` cost 840, so a call for each run would cost more than it saves.

## BOLT doesn't pay for tsb

tsrs runs its Linux binaries through BOLT, which moves the code that runs often together after linking. By its notes that saves 1 to 4%
of the time. **For tsb it saves 1 to 2% with one checker and nothing with four, so `tools/release.sh` leaves it out.** The limit for
keeping it was 2% on zod and trpc, with one checker and with four, and no loss anywhere.

Measured on 23 December 2026 at 0f839ec with BOLT 19, on 4 logical CPUs. Each value is the median of 150 paired rounds, with its 95% range.
The control is the release build linked with the flags that BOLT needs, but not rewritten.

| | BOLT / release build | BOLT / control |
|---|---:|---:|
| zod, one checker, CPU time | 0.977 (0.966 to 0.987) | 0.990 (0.981 to 1.001) |
| trpc, one checker, CPU time | 0.984 (0.975 to 0.993) | 0.983 (0.978 to 0.991) |
| zod, four checkers, wall time | 1.015 (1.001 to 1.031) | not compared |
| trpc, four checkers, wall time | 1.004 (0.983 to 1.023) | not compared |

The control has the same machine code at other addresses. In 40 rounds it took 1.6% less time than the release build on zod and 1.4% more on
trpc, so a difference of that size says nothing about BOLT.

BOLT finds little left to improve, probably because the build's second profile already orders the code by how it runs. In valgrind's
simulation:

| | instruction cache misses | mispredicted branches | instructions |
|---|---:|---:|---:|
| zod | 121.6 to 118.3 M | 74.3 to 69.2 M | 4,977 to 4,970 M |
| trpc | 82.9 to 80.2 M | 60.8 to 57.7 M | 3,985 to 3,978 M |

The binary grows from 25 to 37 MB. The rewritten tsb was only timed, and never ran the test suite.

To try it again, link with `-Wl,--emit-relocs -Wl,-z,separate-loadable-segments`. Without the second flag, BOLT 19 writes `.init_array` and
`.fini_array` to the wrong place in the file, and tsb crashes when it starts. Call `/usr/lib/llvm-19/bin/llvm-bolt` by that path, or it doesn't
find its runtime library. Record with `--instrument` on the programs of `tools/release.sh`, and rewrite with `--reorder-blocks=ext-tsp
--reorder-functions=cdsort --split-functions --split-all-cold --split-eh --icf=1 --use-gnu-stack`, the main options of tsrs.

## Second-level cache misses come from tables that grow, and cost little time

tsb misses a second-level cache of 1.25 MB more often than tsrs: 7.05 million times against 5.02 on query-core, 10.02 against 7.34 on
hono-spec, 12.09 against 10.33 on zod. **Growing tables cause more misses than the whole difference, but removing 1.2 of query-core's 7.05
million made no whole check measurably faster.** Simulated with callgrind at 9b65708, one thread, plain builds, tsb with huge pages, in
thousands. The first number of each pair is for reading and writing rows, the second for copying and clearing tables that grow:

| | query-core | hono-spec | zod |
|---|---:|---:|---:|
| loading: tree and symbols | 540 + 1181 | 420 + 1173 | 384 + 1090 |
| loading: the rest | 516 + 162 | 498 + 236 | 365 + 113 |
| checking: rows of types, signatures, mappers | 459 + 1095 | 1122 + 1520 | 1439 + 1505 |
| checking: tree and symbols | 533 + 229 | 850 + 276 | 1096 + 402 |
| checking: `U64Map` | 411 + 304 | 643 + 444 | 1178 + 883 |
| checking: from a number to its row in a link table | 150 + 339 | 342 + 432 | 418 + 586 |
| checking: `ListPool` | 295 + 154 | 720 + 157 | 816 + 158 |
| checking: rows of link tables | 71 + 2 | 122 + 4 | 221 + 4 |
| checking: `KeyTable` | 39 + 20 | 108 + 46 | 122 + 47 |
| checking: the rest | 420 + 126 | 792 + 107 | 1072 + 184 |

The nearly empty link tables were the first suspect. Since 6acb776 they cause 7 to 8% of the misses, and more than half of those come from
growing. In samples of real runs, all of `memcpy` takes about 3% of the time on query-core and hono-spec.

Two trials gave each table room for 64 MiB from the start, which takes addresses and no memory. Both were dropped.

**Room for the columns that a single loading thread fills makes loading faster, but not the whole check.** On query-core, 0.54 million misses
go away. Loading alone (`--noCheck`) takes 2 to 6% less time on query-core, hono-spec, hono, zod and trpc. That is mostly system time:
query-core has 1,400 page faults instead of 6,500. Whole checks with one checker don't keep that gain. These are
plain builds of f2b5331 with and without the change on 4 CPUs, interleaved, with 95% intervals of the median ratio:

| | runs | time with room, compared to without | system time | user time |
|---|---:|---:|---:|---:|
| query-core | 150 | 0.990 (0.979 to 1.005) | 48 to 40 ms | 570 to 568 ms |
| hono | 150 | 0.990 (0.976 to 1.000) | 28 to 20 ms | 263 to 268 ms |
| hono-spec | 100 | 1.005 (0.997 to 1.012) | 72 to 68 ms | 1058 to 1064 ms |
| zod | 150 | 1.011 (1.000 to 1.020) | 92 to 80 ms | 1345 to 1364 ms |

Another 80 runs of zod gave 1.007 (0.999 to 1.018). We don't know why zod takes more user time.

**Room for the checker's types, objects, structured types, signatures and lists as well gains nothing sure.** Another 0.62 million misses
go away on query-core. In 40 interleaved runs against 9b65708, whole checks took 0.99 to 1.00 of the time with one checker. With four they
took 0.99 on query-core, 0.97 on hono-spec and 1.01 on zod, and every interval includes 1. query-core peaked 20 MB higher with four.

## hono-spec on one thread: many small parts

Checking hono-spec with one thread takes tsb longer than tsrs, 1.12 times as long at e49164e on 16 CPUs. **No single part explains it. A
quarter of the gap is time in the kernel, two fifths are instantiation, and our trials to save cache misses in its tables gained nothing.**
Plain builds of both on 16 CPUs, 25 interleaved runs of each with `perf`, in ms, and valgrind's instructions in millions:

| | tsb | tsrs | gap | instructions: tsb, tsrs |
|---|---:|---:|---:|---:|
| instantiation | 240 | 197 | 43 | 867, 776 |
| kernel | 104 | 77 | 27 | |
| unions, intersections | 78 | 62 | 17 | 256, 207 |
| member resolution | 143 | 128 | 14 | 527, 456 |
| parsing | 106 | 93 | 13 | 467, 458 |
| expressions, statements, calls, inference | 224 | 194 | 30 | 667, 590 |
| binding | 50 | 67 | -17 | 254, 282 |
| type nodes | 58 | 69 | -11 | 151, 158 |
| symbols, names | 100 | 108 | -9 | 328, 303 |
| relations | 122 | 124 | -3 | 466, 405 |
| the rest | 266 | 263 | 3 | 818, 823 |
| total | 1,490 | 1,383 | 106 | 4,800, 4,458 |

In instantiation, tsb gives equal lists one handle, which tsrs doesn't. `ListPool` is asked for 747,000 lists, and 37% of them are new. The
lists that it has already were nearly all made shortly before: 59 of the 63% are among the last 1,024 by their hash. So their memory is
still in the cache, and what costs time are the new ones, whose place in the table can be anywhere.

These trials changed no output and gained nothing. Each time is that of a whole check compared with the build before it, as the median of
pairs of runs with its 95% interval:

| | pairs | time |
|---|---:|---:|
| 64,000 lists of symbols, inferences and nodes that nobody looks up stay out of the table | 121 | 1.012 (0.998 to 1.026) |
| malloc gives blocks from 4 MiB on, instead of 1, their own mapping, which takes 29 MB more | 41 | 1.004 (0.984 to 1.026) |

Keeping the first instantiation with a list in the list's own words would save the search for at most 64,000 of 181,000 new ones, so we
didn't build it.

## Loading with four threads

Loading trpc with four threads takes tsb 113 ms and tsrs 84. **Both gain about the same from the threads now: tsb is 3.0 times as fast as
with one, tsrs 3.2 times.** Measured at de1635e on 4 CPUs, medians of 11 `--noCheck` runs in ms. This tsb is a plain build and tsrs its
published one, which has a profile, so compare the gain and not the times:

| | tsb, 1 thread | tsb, 4 threads | gain | tsrs, 1 thread | tsrs, 4 threads | gain |
|---|---:|---:|---:|---:|---:|---:|
| trpc | 337 | 113 | 3.0x | 267 | 84 | 3.2x |
| effect | 485 | 165 | 2.9x | 415 | 123 | 3.4x |
| zod | 145 | 53 | 2.7x | 123 | 44 | 2.8x |
| query-core | 156 | 61 | 2.6x | 115 | 38 | 3.0x |

Two things make up the 29 ms on trpc:

- **The same work takes more time on each thread.** With one thread the difference is 70 ms, which four threads share: about 17 ms
  of loading. A profile makes that smaller: at 976fde0 the release build was 30 ms behind with one thread, so about 8 ms.
- **tsb copies the trees, and tsrs doesn't.** Each thread fills a small store and copies it to the program's (`SharedStore.add`). Moving
  the handles, copying, and waiting for the locks take 58 ms of the four threads' time on trpc, or about 14 ms of loading, and 118 on
  effect, or about 29. perf was running for these, which makes loading take longer. tsrs reserves 32 GiB of addresses at a fixed place,
  and its threads put nodes there directly, so no handle ever changes. The columns of an `Ast` are vectors, which one thread can't write
  while another makes them grow.

The rest is small. One thread runs alone for 16 ms in tsb and for 15 in tsrs. Apart from page faults, the kernel takes 37 ms of the
threads' time in tsb and 21 in tsrs, though both make about 22,100 file system calls. We don't know why.

### Room for the small stores makes loading slower

The store that each thread fills starts empty and grows while it parses. With four threads, growing blocks copy 37 MB while query-core loads
and 74 while trpc loads, and on trpc `Parser.new` and `bind_source_file` make 24 MB of that. **We gave each of these stores room for 32,768
nodes at the start, about 1.6 MB, and loading took 6 to 18% longer.** Plain builds on 4 CPUs, medians of 60 interleaved `--noCheck` runs:

| | f2b5331 | with room | page faults |
|---|---:|---:|---:|
| zod | 58 ms | 68 ms | 2,400 to 4,200 |
| hono | 75 ms | 86 ms | 2,500 to 4,600 |
| query-core | 91 ms | 102 ms | 2,600 to 4,200 |
| effect | 164 ms | 182 ms | 3,000 to 5,700 |
| trpc | 218 ms | 231 ms | 6,400 to 7,700 |

There was little to gain: copying 24 MB takes 4.5 ms of processor time, which four threads share. And only 5 MB of the copies went away,
because `realloc` copies a whole block, used or not, when a large file needs more than the room. The time went up by 19 ms in the system and
16 in tsb on zod, over all threads. That fits memory that is touched for the first time, where small blocks are used again while the
processor's cache still has them, but we didn't prove it.

This says nothing about one thread, which keeps all trees in one store.

### Moving field slots without a branch gains nothing

`shift_slots` branches on the class of every slot, which a processor can't predict. We tried a version without that branch: it writes
down what to add to the slots of 256 nodes, adds that in one vectorized loop, and renumbers the names after that. By itself it is 2.1 to
2.5 times as fast: 11 ms instead of 28 for all trees of effect. In a whole run nothing of that shows. Loading with four threads in ms, plain
builds, medians of 19 interleaved runs on 4 CPUs:

| | before de1635e | de1635e | and the new `shift_slots` |
|---|---:|---:|---:|
| effect | 152 | 143 | 142 |
| trpc | 121 | 117 | 117 |
| zod | 48 | 45 | 44 |
| query-core | 56 | 54 | 53 |

And on 16 CPUs, medians of 25 runs in random order:

| | before de1635e | de1635e | and the new `shift_slots` |
|---|---:|---:|---:|
| effect | 95 | 85 | 87 |
| trpc | 81 | 77 | 75 |
| zod | 49 | 48 | 47 |
| query-core | 50 | 49 | 51 |

It gave the right handles in all 19,262 conformance cases and on 15 projects, but 60 more lines aren't worth 1 ms, so it was dropped.

## `--incremental` after an edited body

**tsb is ahead of tsrs on trpc and level with it on query-core since it skims what the edit can't reach, see below.** Before that it was as
fast as tsrs with one thread, but took 1.15 times as long on trpc and 1.19 on query-core with four, because only then does it copy the trees.
The times before, of 24 December 2026 at e49164e on 4 CPUs, release build against tsrs 7.1.0 from npm, four checkers, medians of
21 interleaved runs in ms, tsrs / tsb. Both report the same errors and write the same `.tsbuildinfo`:

| | first run | edited body | edited export |
|---|---:|---:|---:|
| trpc | 503 / 567 | 146 / 168 | 544 / 560 |
| zod | 597 / 574 | 83 / 81 | 561 / 533 |
| hono | 176 / 188 | 67 / 57 | 158 / 160 |
| query-core | 265 / 273 | 70 / 83 | 214 / 208 |
| typescript-5.9 | 508 / 481 | 115 / 115 | 426 / 416 |

The machine was noisy, and times on it differ by 20% between hours, so compare within a cell. An earlier series of 5 runs has hono's first
run at 0.96 times tsrs, not 1.07.

After an edited body, with one thread, tsrs takes 382 ms on trpc and tsb 370, and on query-core 166 and 167 (medians of 9). By phase, with
four checkers, medians of 15, tsrs / tsb:

| | loading | reading `.tsbuildinfo`, meanwhile | finding changes | checking | writing |
|---|---:|---:|---:|---:|---:|
| trpc | 110 / 137 | 24 / 14 | 14 / 9 | 3 / 5 | 14 / 10 |
| query-core | 43 / 57 | 5 / 4 | 5 / 3 | 5 / 6 | 6 / 4 |

### Looking up names in batches gains nothing

A fifth of the time in `SharedStore.add` goes to one load, the slot of a name in the program's table, which is seldom in the cache. We read
the slots and spans of 32 names in loops of their own before comparing them, so that the processor waits for all at once, and moved field
slots by one packed word for each kind. Plain builds, medians of 81 interleaved runs of an edited body: query-core 75.9 to 76.0 ms, trpc 147.2
to 144.9. It was dropped.

### Skimming what an edit can't reach closes the gap

After an edit to one file, tsb takes from the last `.tsbuildinfo` what that file can reach, and parses and binds only this, the libs and the
files with global names. It skims the others for the modules that they name (`src/program/partial_program.blood`). On trpc it loads 473 of 1,805
files in full, and on query-core 135 of 482. Plain builds on df08755, 4 CPUs, four checkers, medians of 21 interleaved runs in ms, tsrs 7.1.0
from npm / tsb before / tsb after. All three report the same errors and write the same `.tsbuildinfo`:

| | first run | edited body | edited export |
|---|---:|---:|---:|
| trpc | 468 / 560 / 562 | 142 / 171 / **127** | 488 / 585 / 570 |
| zod | 520 / 591 / 593 | 78 / 88 / 82 | 502 / 568 / 557 |
| hono | 166 / 187 / 178 | 61 / 56 / 55 | 140 / 147 / 152 |
| query-core | 203 / 238 / 240 | 68 / 86 / **66** | 183 / 221 / 215 |
| typescript-5.9 | 433 / 502 / 513 | 107 / 118 / 117 | 422 / 508 / 527 |

Where the new tsb looks slower, more runs without tsrs in between show less: hono's edited export goes from 129.8 to 130.5 ms (80 runs), and on
typescript-5.9 the first run goes from 497 to 489 and the edited export from 483 to 494 (50 runs).

The code that landed also decides by names and sizes first, see below. Its edited body, medians of 41 runs in the same order: trpc 128 / 155 /
122, query-core 61 / 78 / 61. Without tsrs in between, zod goes from 77 to 78, hono stays at 51 and typescript-5.9 goes from 117 to 119.
Over four series, trpc takes 0.90 to 0.96 times as long as tsrs and query-core 0.97 to 1.02. Nobody has timed a release build with it yet.

- It is only tried when it would leave out 1 MB of declaration files or more. Finding out whether it can takes time too: 4 ms on
  typescript-5.9, whose edited file has 104 KB. So names and sizes decide first. Without `@types` and the packages in `types`, trpc has 14.0 MB of
  declaration files and query-core 4.5, but the other three have less than 0.5, and load everything as before.
- An edited export needs the files after all. So tsb first prints the declarations of the edited file without the rest of the program, while it
  reads the last `.tsbuildinfo`, and loads everything when they are different. Without that, an edited export took 7% longer on trpc.
- The first edit of a file after a new build gains nothing without `declaration`: its signature isn't in `.tsbuildinfo` yet.
- When the checker asks for a file that was only skimmed, or for every module of the program (`build_external_module_container_index`), tsb
  adds the missing trees and starts the check again. Nothing was written until then.
- Following the imports of every file with global names, as `@types/node` has them, brings in 778 files on trpc. Few sources use the names of
  packages that the project doesn't ask for, so tsb binds those files but not what they import.
- `-b` and `--watch` don't do it.

## Four checkers cost CPU time because of their threads, not because of the CPUs

**With four checkers on 4 CPUs, trpc takes tsb 1.09 times as long as tsrs.** Measured on 24 December 2026 at e49164e, release builds,
medians of 150 interleaved runs: 461 ms against 415, and the median ratio is 1.094 (95% interval 1.084 to 1.119). At 9b65708 it was 1.110 in
the same runs. tsb uses 1,363 ms of CPU time and tsrs 1,223.

tsb's CPU time seemed to grow with the CPUs, by 9 to 14% from one to four, and that of tsrs by at most 4%. **That comparison misleads,
because on one CPU tsb has a single thread and runs the four checkers one after another.** tsrs switches between four checker threads there
and pays for them on any number of CPUs. With a preloaded library that reports four CPUs, tsb has its four threads on one CPU too. Medians
of 30 rounds:

| | CPU ms | peak MiB |
|---|---:|---:|
| tsb, one CPU, one thread | 1,269 | 214 |
| tsb, one CPU, four threads | 1,456 | 327 |
| tsb, four CPUs | 1,387 | 317 |
| tsrs, one CPU | 1,276 | 256 |
| tsrs, four CPUs | 1,341 | 256 |

The four threads cost 1.12 times the CPU time on the same CPU (1.105 to 1.170). Four CPUs instead of one then add nothing: 0.97 (0.949 to
1.000), with the library in both.

What grows from one thread on one CPU to four CPUs, in ms of CPU time, by samples of 30 runs each. perf makes both slower, from 1,546 ms to
1,781 in total:

| | growth |
|---|---:|
| loading: copying each thread's trees to the program's store (see "Loading with four threads") | 58 |
| loading: the kernel | 20 |
| loading: the rest | 24 |
| checking: the kernel, 27 of it for clearing pages | 55 |
| checking: the rest, 7% spread over about 1,000 functions | 77 |

### One thread reuses the memory of each finished checker

**That explains the page clearing, but hardly any of the 77 ms.** On one thread the first checker gets 20 pages of 2 MiB, the next two none
and the last one 7. With four threads each gets 16 or more, over 70 in all. To test it, we let one thread keep every checker until the end:
a preloaded library made the function that frees an `EmitContext` return at once, in the same release build. All on one CPU. The samples are
of 22 alternating runs each, in ms while checking:

| | one thread | one thread, no checker freed | four threads |
|---|---:|---:|---:|
| peak memory, MiB | 214 | 321 | 327 |
| pages of 2 MiB for the checkers | 27 | 81 | 74 |
| kernel | 16 | 67 | 74 |
| other code | 1,089 | 1,103 | 1,217 |

Keeping the checkers costs 51 of the 58 ms that four threads add in the kernel, but only 14 of the 128 ms that they add elsewhere. The
library without its change made no measurable difference, and against that run the other code grew by 0.7%.

We don't know what causes the rest. It needs no CPUs that run at the same time, because four threads that take turns on one CPU show it too.
One guess is that the checkers push each other's data out of a core's caches, and samples at 9b65708 fit it. Compared with one thread on one
CPU, the time outside the kernel changed by -1% with two threads on two cores, by +2% with two on the two logical CPUs of one core, and by
+5% with four on two such cores.

### Clearing the file caches in parallel gains nothing

After loading, the main thread clears the module and file system caches (8539494), and the first check waits for that. Clearing them in four
parallel parts didn't make trpc faster: 519.4 ms with it and 518.6 without, plain builds, 198 pairs, median ratio 1.002 without to with
(0.991 to 1.013). It was dropped.

Clearing them on another thread while the checkers run gained nothing we could measure either: 61 pairs on 16 CPUs with four checkers gave
0.975 on trpc (0.912 to 1.034), 1.009 on hono-spec, 0.992 on hono, 0.995 on zod and 0.982 on react-query, and every interval includes 1. The
peak rose by 1 to 11 MB, because the checkers start before that memory is free. It was dropped too.

## Printing on free threads, and what moving the transforms would take

Since 9f17707 a thread that no checker needs prints JavaScript and its map, as in tsrs. The transforms still run on the thread of the
file's checker. **We decided against moving them: it would save about 80 ms of a build on typescript-5.9, 20 on trpc and less than 10
elsewhere, and it could change the numbers of types.** Those figures come from a simulation on one recorded run of each project, at
2700fab with four checkers on 4 CPUs.

The transforms ask the checker 14 kinds of questions, through `EmitContext`: which imports are used and which of them stand for values,
the values of enum members and of accesses to const enums, what an identifier refers to, the names of the JSX factories, and how to write
types into decorator metadata. To run them on another thread:

- The checker has to answer all of them before the file leaves, as plain data: Blood 0.0.19 lets nothing that has a view of the program
  go to another thread, and the text of a constant is in the checker's own store.
- It has to ask in the order of today and only about what is asked today. Constants are looked up after types are erased and modules are
  transformed, so a walk over the source would ask about more accesses. Each question can make types, and `Types` and `Instantiations` are to
  stay equal to tsc's.
- Files with decorators have to stay. Their declarations take over what the transforms noted about decorated parameters, and the metadata
  asks for types.

Marking the used imports would stay on the checker's thread. It's most of what the transforms ask: 156 of 180 ms of CPU, over four
threads, on typescript-5.9.

### Handing over files one at a time woke too many threads

The checkers hand transformed files to the printing threads through a channel, and Blood's channel wakes every thread that waits for it on
each send. On 16 CPUs up to 12 threads waited, and `print_file` spent 56 ms of CPU time on that over the four checkers of trpc, 28 of them in
the checker that takes longest. **Since 146c8fb a checker sends 8 files or 64 KiB of source at once**, there are only as many printing threads
as checkers, and a checker that finds four groups waiting prints its group itself.

Building with four checkers on 16 CPUs, plain builds, 41 pairs, after to before: trpc 0.933 (0.918 to 0.956), hono 0.944 (0.919 to 0.971), zod
0.965 (0.943 to 0.988), typescript-5.9 0.983 (0.968 to 1.004), query-core 0.991 (0.932 to 1.063). Memory didn't change.

Little is left to gain in building itself. Of the 520 ms that the longest checker of trpc works, checking takes 391, all output 40, and
printing declarations 5 of those.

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
for b in tsb-calls tsrs-calls; do $count ~/prof/$b zod ~/prof/$b-zod.cg; done

# The parts, with inlined code counted for the function it was written in. Needs llvm-symbolizer (apt-get install llvm).
export VALGRIND_OPTS=--dump-instr=yes
for b in tsb tsrs; do $count ~/prof/$b zod ~/prof/ins-$b.cg; done
AB_LAYOUT=1 AB_EXPORTS=1 TSRS_FLOW_MEMO=0 TSRS_INFER_MEMO=0 TSRS_UNION_CACHE=0 TSRS_IA_MEMO=0 \
  $count ~/prof/tsrs-switches zod ~/prof/ins-tsrs-switches.cg
for b in tsb tsrs tsrs-switches; do python3 -I tools/profile/inlined.py ~/prof/ins-$b.cg ~/prof/$b ~/prof/in-$b.cg; done
unset VALGRIND_OPTS

compare="python3 -I tools/profile/compare.py"
$compare parts ~/prof/in-tsb.cg ~/prof/in-tsrs.cg ~/prof/in-tsrs-switches.cg
$compare calls ~/prof/tsb-calls-zod.cg ~/prof/tsrs-calls-zod.cg 40
$compare callers ~/prof/tsb-calls-zod.cg ~/prof/tsrs-calls-zod.cg get_members_of_symbol

# What the instructions are for: of one call of some functions, of everything, and of each instruction of one function
python3 -I tools/profile/causes.py compare ~/prof/ins-tsb.cg ~/prof/tsb ~/prof/ins-tsrs.cg ~/prof/tsrs get_type_arguments is_weak_type
python3 -I tools/profile/causes.py all ~/prof/ins-tsb.cg ~/prof/tsb
python3 -I tools/profile/causes.py show ~/prof/ins-tsb.cg ~/prof/tsb get_type_arguments
```
