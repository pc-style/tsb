# Blood 0.0.19: what we measured

Measured on an Amp orb with 4 vCPUs (2 cores of a Xeon at 2.6 GHz), 7 GB, Linux 6.1. Unless noted, a figure is from one to
three runs, so read differences under 20% as noise. `BLOOD_LIMITATIONS.md` has the bugs with their reproductions.

## Borrowing in a checker that holds a view

`c` is a `mut` parameter whose struct holds a `view` and some `Vec`s. The forms that work were built and run, not only checked.

| Code | Result |
|---|---|
| `c.links[i].inner.b = v`, `c.links[i].flags \|= 8` | works |
| `c.links[i].ty = c.go(n).id`, `c.go(Node { id: c.go(n).id })`, `c.types.push(c.go(n))` | works, the inner call runs first |
| `bump(mut c.links[i])`, `bump(mut c.tables)` | works |
| `let r = c.links[i]` with a `Copy` element, then `c.go(n)`, then `r.flags` | works: `r` is a copy |
| the same with an element that isn't `Copy` | refused; copy the field out first |
| `for x in c.members[i] { c.go(x) }` | refused; loop by index |
| `let l = std.mem.take(mut c.members[i])`, loop over `l`, `c.members[i] = move l` | works, if nothing reads that list meanwhile |
| `c.some(t, C.pred)`, `fn(mut C, T) -> bool` in a struct or a `Vec` | works; bind it to a local to call it |
| `c.each(n) { c, k => c.go(k).id > 3 }` | works |
| the same closure using a local of the caller | refused; pass the local as a context parameter |
| `p.each(n) { k => sum += c.go(p, k).id }`, where `p` is a separate parameter | works |

## Speed

- A bounds check is a compare and a branch the CPU predicts: 0.5 ns per random read, with or without it. A loop over
  `0..v.len()` has none and is vectorized: 0.04 ns per element.
- A `Vec` or slice parameter travels as pointer and length in registers. A `match` over a 400-variant enum that returns the
  variant's number compiles to one instruction.
- Hashing and packing need `@overflow(wrap)` or `wrapping_*`; every other `+ - *` has an overflow branch.
- `par_map` scales for work that doesn't allocate: 133 ms for one checker, 153 ms for four at once.

## Reading files

5,594 `.ts` and `.go` files, 38 MB, already in the page cache; two rounds:

| Method | Time |
|---|---|
| `Fs.read`, one after another | 27 to 31 ms |
| `Fs.read_text`, one after another | 23 to 26 ms |
| `Fs.mmap_ro_os` and touching each byte | 39 to 50 ms |
| `par_map` with `read` | 9 to 12 ms |
| `par_map_dynamic(paths, 8)` with `read_text` | 6 to 13 ms |
| `par_map_dynamic(paths, 8)` with `mmap_ro_os` | 193 to 214 ms |

Mapping takes a lock on the address space, so threads that map wait for each other. Reading from a cold disk and listing
directories in parallel are not measured.

## Containers

`blood bench benchmarks/core`, 100,000 operations per step, medians of two or three runs:

| | tsb | `std.Map` |
|---|---|---|
| Fill a side table from `u32` to `u32` | `PagedMap` 3.3 to 3.6 ns | 16 to 18 ns |
| Read it, half the keys present | `PagedMap` 2.0 to 2.1 ns | 5.4 to 5.7 ns |
| Intern lists of 1 to 8 handles, 4 requests per list | `ListPool` 30 to 31 ns | `Map<Vec<u32>, u32>` 32 to 34 ns |

`ListPool` gains with size and threads: with 500,000 distinct lists per worker, 49 to 53 ns against 63 to 68 with one worker, and
95 to 98 against 140 to 142 with four.

`U64Map` is `std.Map` underneath. Nanoseconds per operation, half the reads present; the first two tables ran three times and the
last once:

| Entries | Two arrays, three quarters full: fill, read | `std.Map`: fill, read | One array, half full, growing by 4: fill, read |
|---|---|---|---|
| 1,000 | 14 to 16, 5.0 | 8.0 to 8.4, 7.4 to 8.2 | 8.4, 6.1 |
| 10,000 | 35 to 37, 23 to 24 | 9.5 to 11, 9.7 to 10 | 24, 8.0 |
| 50,000 | 52 to 53, 18 to 20 | 10 to 11, 15 to 18 | 29, 15 |
| 200,000 | 53 to 56, 21 to 23 | 14 to 15, 21 to 24 | 35, 19 |

The last one makes up for its slower fill after 4 to 8 reads per entry, but takes 32 to 128 bytes per entry. That gain doesn't show in
the checker. With four checkers on 16 CPUs (9 runs, nothing else running), the single array took 1.24 s on zod against 1.17 s with
`std.Map`, and 0.95 against 0.94 s on trpc, although it ran about 1.5% fewer instructions on zod. An earlier run showed the same.

### Page size of `PagedMap`

It stays at 64. Smaller pages change neither the time nor the peak memory of the checker by anything measurable.

A checker has 71 of these maps. Smaller pages waste less room beside the keys, but the index covers every key up to the largest one,
and it doubles with each step down. Index and values of all maps when checking ends, in MB:

| | 64 | 32 | 16 | 8 | The best size for each map |
|---|---|---|---|---|---|
| effect, 4 checkers | 102.4 | 95.4 | 101.8 | 133.3 | 86.6 |
| effect, 1 checker | 72.9 | 64.5 | 60.6 | 65.7 | 52.3 |
| trpc, 4 checkers | 29.0 | 30.8 | 39.9 | 63.0 | 26.9 |
| zod, 4 checkers | 31.7 | 30.2 | 33.8 | 45.6 | 28.1 |

`value_symbol_links` has 50 keys in a page of 64 and takes the same at every size. Maps by node with few keys, such as
`assertion_links` and `source_file_links`, grow with every step down. `deferred_nodes_seen`, `signature_links` and `node_links` shrink.

The 7 MB that pages of 32 save on effect don't lower the peak of the process. Median of 9 runs each on 4 CPUs, in MiB:

| | 4 checkers: 64, 32 | 1 checker: 64, 32 |
|---|---|---|
| effect | 701, 701 | 778, 764 |
| trpc | 379, 376 | 342, 333 |
| zod | 385, 388 | 329, 337 |

Runs of one binary differ by 20 to 100 MiB.

Pages of 32 were tried with an index that grows by 256 entries at a time instead of to the exact length. Without that, they cost 0.5 to
2.3% more instructions. With it, one checker ran as many as before (-0.05 to +0.01%), and effect had 4% fewer last-level cache misses.
Pages of 16 cost 0.06% more than 32 on zod, 0.13% on trpc and 0.17% on effect. Wall time with four checkers on 4 CPUs, runs interleaved, in ms:

| | Runs | Median: 64, 32 | Mean of the paired differences |
|---|---|---|---|
| zod | 80 | 1002, 989 | +1.8% (standard error 1.5) |
| trpc | 80 | 902, 878 | +2.0% (2.2) |
| effect | 40 | 3549, 3483 | +1.2% (1.5) |

The medians say a little faster and the means a little slower, so there is no difference to see. In 15 runs, pages of 16 didn't differ
either.
