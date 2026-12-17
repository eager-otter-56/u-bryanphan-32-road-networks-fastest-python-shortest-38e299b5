"""Verification for main.py: brute-force comparison + example/timing checks.

Run: python3 verify.py [kit_examples_dir]
The optional argument points at a kit examples/ directory holding input/
and reference/ subdirectories; those cases are run end to end through
main.py exactly as the grader runs it (python3 -P -s, env dirs).
"""

import os
import random
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from main import parse_ints, solve

INF = float("inf")


def naive(n, hubs, edges):
    """O(N^2) Dijkstra with no heap: independent reference."""
    adj = [[] for _ in range(n)]
    for u, v, w in edges:
        adj[u].append((v, w))
    dist = [INF] * n
    for h in hubs:
        dist[h] = 0
    done = [False] * n
    for _ in range(n):
        u, best = -1, INF
        for i in range(n):
            if not done[i] and dist[i] < best:
                u, best = i, dist[i]
        if u < 0:
            break
        done[u] = True
        for v, w in adj[u]:
            if dist[u] + w < dist[v]:
                dist[v] = dist[u] + w
    reach = [d for d in dist if d != INF]
    return "%d %d" % (len(reach), sum(reach))


def encode(maps):
    lines = [str(len(maps))]
    for n, hubs, edges in maps:
        lines.append("%d %d %d" % (n, len(edges), len(hubs)))
        lines.append(" ".join(map(str, hubs)))
        lines += ["%d %d %d" % e for e in edges]
    return ("\n".join(lines) + "\n").encode()


def check_random(trials=400):
    rng = random.Random(20261217)
    for trial in range(trials):
        maps = []
        for _ in range(rng.randrange(1, 6)):
            n = rng.choice([1, 2, 3, 5, 10, 30, 80])
            s = rng.randrange(1, min(n, 10) + 1)
            hubs = rng.sample(range(n), s)
            style = rng.randrange(5)
            m = rng.choice([0, 1, n, 3 * n, 20 * n])  # incl. dense/dedupe path
            edges = []
            for _ in range(m):
                u, v = rng.randrange(n), rng.randrange(n)  # self-loops allowed
                if style == 0:
                    w = 0
                elif style == 1:
                    w = rng.randrange(0, 6)
                elif style == 2:
                    w = rng.randrange(700000, 1000001)
                else:
                    w = rng.randrange(0, 1000001)
                edges.append((u, v, w))
            maps.append((n, hubs, edges))
        data = encode(maps)
        expected = [naive(n, hubs, edges) for n, hubs, edges in maps]
        got = solve(parse_ints(data))
        assert got == expected, (trial, got, expected)
        # Fallback parse must agree with the fast parse (modulo dummy 0).
        assert parse_ints(data)[:-1] == list(map(int, data.split()))
    print("random brute-force: %d trials OK" % trials)


def check_edges():
    # Long chain: distances past 2^32, sum past 10^13 territory per node.
    n = 5000
    edges = [(i, i + 1, 1000000) for i in range(n - 1)]
    data = encode([(n, [0], edges)])
    expected = [naive(n, [0], edges)]
    assert solve(parse_ints(data)) == expected, expected
    assert int(expected[0].split()[1]) > 10**13
    # Every node a hub; no roads; single node.
    maps = [(5, [0, 1, 2, 3, 4], []), (3, [1], []), (1, [0], [(0, 0, 0)])]
    assert solve(parse_ints(encode(maps))) == ["5 0", "1 0", "1 0"]
    print("edge cases OK (long-chain sum %s)" % expected[0])


def check_examples(examples_dir):
    here = os.path.dirname(os.path.abspath(__file__))
    for name in sorted(os.listdir(os.path.join(examples_dir, "input"))):
        if not name.endswith(".in"):
            continue
        with tempfile.TemporaryDirectory() as td:
            in_dir, out_dir = os.path.join(td, "in"), os.path.join(td, "out")
            os.makedirs(in_dir)
            os.makedirs(out_dir)
            with open(os.path.join(examples_dir, "input", name), "rb") as f:
                payload = f.read()
            with open(os.path.join(in_dir, name), "wb") as f:
                f.write(payload)
            env = dict(os.environ, MAKEFUN_INPUT_DIR=in_dir,
                       MAKEFUN_OUTPUT_DIR=out_dir)
            t0 = time.perf_counter()
            subprocess.run([sys.executable, "-P", "-s",
                            os.path.join(here, "main.py")],
                           env=env, cwd=td, check=True)
            dt = time.perf_counter() - t0
            with open(os.path.join(out_dir, name[:-3] + ".out")) as f:
                got = f.read()
            with open(os.path.join(examples_dir, "reference",
                                   name[:-3] + ".out")) as f:
                want = f.read()
            assert got == want, (name, got, want)
            print("example %s OK (%.3fs wall incl. interpreter)" % (name, dt))


def time_large():
    """Synthetic near-hidden-max: 70k roads incl. two largest-size maps."""
    rng = random.Random(99)
    maps = []
    for n, m, s in [(5000, 25000, 10), (5000, 25000, 10), (3000, 20000, 5)]:
        hubs = rng.sample(range(n), s)
        edges = [(rng.randrange(n), rng.randrange(n),
                  rng.randrange(1000001)) for _ in range(m)]
        maps.append((n, hubs, edges))
    data = encode(maps)
    print("large synthetic: %d bytes, %d roads" % (len(data), 70000))
    for label, fn in [("parse fast", lambda: parse_ints(data)),
                      ("parse split/map", lambda: list(map(int, data.split())))]:
        best = min(_cpu(fn) for _ in range(5))
        print("  %s: %.1f ms CPU (best of 5)" % (label, best * 1000))
    a = parse_ints(data)
    best = min(_cpu(lambda: solve(a)) for _ in range(5))
    print("  solve: %.1f ms CPU (best of 5) -> %s" % (best * 1000, solve(a)))


def _cpu(fn):
    t0 = time.process_time()
    fn()
    return time.process_time() - t0


if __name__ == "__main__":
    check_random()
    check_edges()
    if len(sys.argv) > 1:
        check_examples(sys.argv[1])
    time_large()
