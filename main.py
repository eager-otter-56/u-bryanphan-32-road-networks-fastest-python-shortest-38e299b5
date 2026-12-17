"""Fastest multi-source Dijkstra over up to 32 directed weighted maps.

Input contract (see RULES.txt): the only file in $MAKEFUN_INPUT_DIR
(default /input) is <id>.in; answers go to $MAKEFUN_OUTPUT_DIR/<id>.out
(default /output), one line per map: "<reachable_count> <distance_sum>".

Speed notes:
- Parsing: the input is plain decimal integers separated by single spaces
  and LFs, so translating both separators to commas yields a JSON array
  (plus a dummy trailing 0 for the final LF). The C scanner behind
  json.loads (_json.make_scanner) then builds the int list directly from
  the buffer, with no intermediate bytes objects per number -- measured
  roughly 2.5-3x faster than list(map(int, data.split())) on the practice
  example. Importing _json directly avoids compiling the json package.
  If _json is unavailable or rejects the input, we fall back to the
  split/map parse, so correctness never depends on the fast path.
- Heap: _heapq is the C accelerator heapq itself wraps; importing it
  directly avoids compiling heapq.py on every run. Heap entries are single
  packed ints (distance << 13 | node; N <= 5000 < 8192), so comparisons
  and unpacking are plain int ops, no tuples.
- Adjacency: per-node lists of packed ints (weight << 13 | target;
  target <= 4999 < 8192), built from strided slices of the flat int list.
- One Dijkstra per map seeded with all hubs at distance 0. Count and sum
  accumulate as nodes settle; the loop breaks once every node has settled
  instead of draining stale heap entries.
- Very dense maps (many parallel roads, M > 2*N*N) first collapse
  parallel roads to their minimum weight in a flat N*N list indexed by
  u*N+v, so Dijkstra relaxes at most N*N roads instead of M. A list
  index beats a dict hash per road: measured ~25-40% faster than the
  dict collapse on dense shapes (N=20..100, M=11k..25k). The trigger
  stays at M > 2*N*N -- below it the N*N scan to rebuild adjacency
  costs more than the parallel roads it removes (measured).
- Small-weight maps (every road <= 16, detected by sampling then a full
  C-speed max) use Dial's bucket queue instead of the heap: buckets keyed
  by exact distance in a dict, always draining the smallest pending
  distance. Queued distances then span at most 17 distinct values, so the
  min() scan over bucket keys stays trivial, and pushes/pops are list
  ops. This covers the zero-length-roads shape and other small-weight
  maps; it measured ~6-18% faster than the heap on grid/chain/random
  shapes with weights <= 16 (one layered shape ~2% slower). Raising the
  cap to 32+ was measured slower on grids, where many distinct distances
  make the bucket-key min() scan dominate. All other maps take the heap
  path.
"""

import os
from _heapq import heapify, heappop, heappush

INF = 1 << 62
_SEP_TO_COMMA = bytes.maketrans(b" \n", b",,")


class _ScannerContext:
    """Minimal context object _json.make_scanner reads its hooks from."""

    object_hook = None
    object_pairs_hook = None
    parse_int = int
    parse_float = float
    strict = True

    def __init__(self):
        self.memo = {}

    @staticmethod
    def parse_constant(name):
        return name


def parse_ints(data):
    try:
        from _json import make_scanner

        text = (b"[" + data.translate(_SEP_TO_COMMA) + b"0]").decode()
        return make_scanner(_ScannerContext())(text, 0)[0]
    except Exception:
        return list(map(int, data.split()))


def solve(a):
    out = []
    p = 1
    for _ in range(a[0]):
        n, m, s = a[p], a[p + 1], a[p + 2]
        p += 3
        hubs = a[p : p + s]
        p += s
        us = a[p : p + 3 * m : 3]
        vs = a[p + 1 : p + 3 * m : 3]
        ws = a[p + 2 : p + 3 * m : 3]
        p += 3 * m
        adj = [[] for _ in range(n)]
        if m > 2 * n * n:
            # Dense map: keep only the lightest road per ordered pair,
            # in a flat list indexed by u*n+v (cheaper than a dict).
            best = [INF] * (n * n)
            for u, v, w in zip(us, vs, ws):
                i = u * n + v
                if w < best[i]:
                    best[i] = w
            # Rebuild adjacency row by row: the row slice is a C copy and
            # enumerate gives the target directly, no divmod per road.
            for u in range(n):
                au = adj[u]
                base = u * n
                for v, w in enumerate(best[base : base + n]):
                    if w < INF:
                        au.append((w << 13) | v)
        else:
            for u, v, w in zip(us, vs, ws):
                adj[u].append((w << 13) | v)
        dist = [INF] * n
        for h in hubs:
            dist[h] = 0
        count = 0
        total = 0
        if ws and max(ws[::97]) <= 16 and max(ws) <= 16:
            # Dial's algorithm: bucket queue keyed by exact distance.
            buckets = {0: list(hubs)}
            d = 0
            while buckets:
                bucket = buckets.pop(d, None)
                if bucket is None:
                    d = min(buckets)
                    continue
                while bucket:
                    u = bucket.pop()
                    if dist[u] != d:
                        continue
                    count += 1
                    total += d
                    for x in adj[u]:
                        v = x & 8191
                        nd = d + (x >> 13)
                        if nd < dist[v]:
                            dist[v] = nd
                            lst = buckets.get(nd)
                            if lst is None:
                                buckets[nd] = [v]
                            else:
                                lst.append(v)
                if count == n:
                    break
        else:
            heap = list(hubs)  # packed entries: (0 << 13) | hub
            if s > 1:
                heapify(heap)
            push = heappush
            pop = heappop
            while heap:
                e = pop(heap)
                u = e & 8191
                d = e >> 13
                if d != dist[u]:
                    continue
                count += 1
                total += d
                if count == n:
                    break
                for x in adj[u]:
                    v = x & 8191
                    nd = d + (x >> 13)
                    if nd < dist[v]:
                        dist[v] = nd
                        push(heap, (nd << 13) | v)
        out.append("%d %d" % (count, total))
    return out


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    name = None
    for entry in os.listdir(in_dir):
        if entry.endswith(".in"):
            name = entry
            break
    if name is None:
        raise FileNotFoundError("no .in file in %r" % in_dir)
    with open(os.path.join(in_dir, name), "rb") as f:
        data = f.read()
    lines = solve(parse_ints(data))
    out_path = os.path.join(out_dir, name[:-3] + ".out")
    try:
        f = open(out_path, "w", encoding="utf-8", newline="\n")
    except FileNotFoundError:
        os.makedirs(out_dir, exist_ok=True)
        f = open(out_path, "w", encoding="utf-8", newline="\n")
    with f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
