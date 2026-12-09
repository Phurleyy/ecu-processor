"""
Phase 5 - Performance profiling with time.perf_counter() and tracemalloc.

1. Hash table vs. linear search as the calibration table grows
2. Heap push/pop cost as the event queue grows
3. Memory over a long dyno run: bounded CircularBuffer vs. an unbounded list

Run:  python3 perf_report.py
"""

import random
import time
import tracemalloc

from ecu_simulator import ECUSimulator
from event_queue import EventQueue, Priority


def elapsed(fn):
    start = time.perf_counter()
    fn()
    return time.perf_counter() - start


def bench_lookup(table_sizes=(65, 1_000, 10_000), queries=2_000):
    print("1) Calibration lookup: dict (hash) vs. list (linear scan)")
    print(f"   {'entries':>8} {'dict ns/op':>12} {'scan ns/op':>12}")
    rng = random.Random(1)
    for size in table_sizes:
        table = {(i, i % 5): 0.5 for i in range(size)}
        pairs = list(table.items())
        keys = [rng.choice(pairs)[0] for _ in range(queries)]

        def dict_lookup():
            for key in keys:
                table[key]

        def linear_scan():
            for key in keys:
                for k, _ in pairs:
                    if k == key:
                        break

        t_dict = elapsed(dict_lookup) / queries * 1e9
        t_scan = elapsed(linear_scan) / queries * 1e9
        print(f"   {size:>8} {t_dict:>12.0f} {t_scan:>12.0f}")
    print("   -> dict stays flat: O(1). Scan grows with the table: O(n).\n")


def bench_heap(sizes=(1_000, 10_000, 100_000)):
    print("2) EventQueue: push n events, then pop them all")
    print(f"   {'n':>8} {'us per push+pop':>16}")
    rng = random.Random(2)
    for n in sizes:
        priorities = [rng.choice(list(Priority)) for _ in range(n)]

        def run():
            queue = EventQueue()
            for t, priority in enumerate(priorities):
                queue.push(priority, float(t), "EVENT")
            while queue:
                queue.pop()

        print(f"   {n:>8} {elapsed(run) / n * 1e6:>16.2f}")
    print("   -> per-operation cost grows slowly with n: O(log n).\n")


def bench_memory(steps=50_000):
    print(f"3) Memory over {steps:,} simulation steps (tracemalloc)")
    sim = ECUSimulator(history_size=300, seed=3)
    tracemalloc.start()

    def run(k, keep=None):
        for _ in range(k):
            out = sim.step(0.2)
            sim.process_events()
            if keep is not None:
                keep.append(out)

    run(1_000)                                    # warm up: fill the buffers
    before = tracemalloc.get_traced_memory()[0]
    run(steps)
    after = tracemalloc.get_traced_memory()[0]
    print(f"   CircularBuffer history: {before / 1024:8.1f} KB -> {after / 1024:8.1f} KB")

    unbounded = []
    start = tracemalloc.get_traced_memory()[0]
    run(steps, keep=unbounded)
    grown = tracemalloc.get_traced_memory()[0]
    tracemalloc.stop()
    print(f"   Unbounded list history: {start / 1024:8.1f} KB -> {grown / 1024:8.1f} KB")
    print("   -> the ring buffer stays flat: O(capacity) space, no leak.\n")


if __name__ == "__main__":
    bench_lookup()
    bench_heap()
    bench_memory()