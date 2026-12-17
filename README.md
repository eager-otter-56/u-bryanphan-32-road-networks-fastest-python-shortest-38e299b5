[![make.fun · u-bryanphan-32-road-networks-fastest-python-shortest-38e299b5](https://make.fun/badge/u-bryanphan-32-road-networks-fastest-python-shortest-38e299b5.svg)](https://make.fun/bounty/u-bryanphan-32-road-networks-fastest-python-shortest-38e299b5?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-32-road-networks-fastest-python-shortest-38e299b5)
[![rank](https://make.fun/badge/u-bryanphan-32-road-networks-fastest-python-shortest-38e299b5/eager-otter-56/u-bryanphan-32-road-networks-fastest-python-shortest-38e299b5/rank.svg)](https://make.fun/bounty/u-bryanphan-32-road-networks-fastest-python-shortest-38e299b5/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-32-road-networks-fastest-python-shortest-38e299b5)
[![reward](https://make.fun/badge/u-bryanphan-32-road-networks-fastest-python-shortest-38e299b5/eager-otter-56/u-bryanphan-32-road-networks-fastest-python-shortest-38e299b5/reward.svg)](https://make.fun/bounty/u-bryanphan-32-road-networks-fastest-python-shortest-38e299b5?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-32-road-networks-fastest-python-shortest-38e299b5)

# 32 Road Networks: Fastest Python Shortest Paths

Entry for make.fun bounty
`u-bryanphan-32-road-networks-fastest-python-shortest-38e299b5`.
Least CPU wins among entries passing every hidden test (0.75 s cap each,
roughly 30k-80k roads per test, up to 32 maps, N <= 5000, M <= 25000 per
map, weights 0..1,000,000, 1-10 hubs per map).

`main.py` reads the only `<id>.in` in `$MAKEFUN_INPUT_DIR` (default
`/input`) and writes `<id>.out` in `$MAKEFUN_OUTPUT_DIR` (default
`/output`): one line per map, `<reachable_count> <distance_sum>`, from a
single multi-source Dijkstra seeded with all hubs at distance 0.
Standard library only, single file, runs as `python3 -P -s main.py`.

## Where the time goes, and what is done about it

1. **Parsing dominates.** `list(map(int, data.split()))` first builds a
   `bytes` object per number. The input format is strict (plain decimal
   integers, single-space and LF separators, nothing else), so translating
   both separators to commas turns the file into a JSON array (a dummy
   trailing `0` absorbs the final LF). The C scanner behind `json.loads`
   (`_json.make_scanner`, imported directly so the `json` package is never
   compiled) builds the int list straight from the buffer. Measured on the
   practice example (133k ints), interleaved `process_time`: **~17 ms vs
   ~34 ms** for split/map. Any scanner failure falls back to split/map, so
   correctness does not depend on the fast path.
2. **Heap without `heapq`.** `_heapq` is the C accelerator `heapq` wraps;
   importing it directly avoids compiling `heapq.py` every run (the rules
   put that at ~0.01 s). Entries are packed ints `distance << 13 | node`
   (N <= 5000 < 8192): no tuples, comparisons are int compares.
3. **Packed adjacency.** Per-node lists of `weight << 13 | target` ints,
   built from strided slices of the flat int list. Count and distance sum
   accumulate as nodes settle, and the loop breaks when all N nodes have
   settled instead of draining stale heap entries.
4. **Dense maps** (M > 2*N*N, i.e. mostly parallel roads) collapse each
   ordered pair to its lightest road in a flat N*N list indexed by
   `u*N+v` first (a list index beats a dict hash per road; adjacency is
   rebuilt row by row, no divmod), so Dijkstra relaxes at most N*N
   roads. Measured ~25-40% faster than the earlier dict collapse on
   dense shapes (N=20..100, M=11k..25k). The trigger stays at
   M > 2*N*N: below it the N*N rebuild scan costs more than the
   parallel roads it removes (re-measured with the flat list).
5. **Small-weight maps** (every road <= 16; sampled check, then a full
   C-speed `max`) use Dial's bucket queue keyed by exact distance instead
   of the heap. Queued distances span at most 17 distinct values, so the
   `min()` over bucket keys stays trivial. This covers the
   zero-length-roads shape and other small-weight maps; measured
   ~6-18% faster than the heap on grid/chain/random shapes with
   weights <= 16 (one layered shape ~2% slower). A cap of 32+ was
   measured slower on grids. Every other map takes the heap path.

Alternatives measured and rejected (interleaved `process_time` totals on
synthetic cases shaped like the hidden tests — largest, dense, chain with
shortcuts, zero-weight, grid, 32 sparse maps): CSR flat arrays with
counting sort (slower in the relax loop), C-packed edge lists via
`map(mul/add)` (build win eaten by list materialisation), tuple adjacency,
precomputed `append` bound methods, sorting adjacency by weight, lowering
the dedupe threshold, and a circular-array Dial queue (dict buckets won).

## Verification (`verify.py`)

- 400 random multi-map trials (N up to 80, zero/small/huge weights,
  self-loops, parallel roads, M = 0, dense dedupe path, all-hub maps)
  against an independent O(N^2) no-heap Dijkstra: all match. The fallback
  parse is checked against the fast parse on every trial.
- Long chain of 5,000 nodes at weight 1,000,000: sum 12,497,500,000,000
  (> 10^13), exact.
- All three kit examples (`ex1-brief`, `ex2-edges`, `p1-practice`) run
  end to end as the grader runs them (`python3 -P -s`, env dirs, neutral
  cwd) and byte-match the reference outputs.

## Timings (local, indicative only)

Local machine: Python 3.12 (grader pins 3.13), shared/throttled CPU, so
treat these as relative, not absolute.

- Practice example end to end: ~0.19 s wall including interpreter start
  (best observed; the rules quote the reference at 0.06-0.21 s on the
  graders for public examples).
- Synthetic near-max test (two 5,000-node/25,000-road/10-hub maps plus a
  3,000/20,000 map, 70,000 roads, 1.15 MB input): parse ~31 ms CPU
  (split/map ~58 ms), solve ~61-76 ms CPU, best of 5.

## Risks

- `_json` and `_heapq` are private-but-standard CPython C modules; both
  ship with every CPython 3.13 build. `_json` failure falls back to
  split/map parsing. `_heapq` has no fallback (it is what `heapq` itself
  imports; if it were missing, `heapq` would be broken too).
- The JSON-array parse relies on the documented strict input layout; the
  fallback covers any deviation that makes the scanner raise.
