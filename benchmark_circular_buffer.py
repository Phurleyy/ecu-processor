import time 
import tracemalloc 
from collections import deque 
from circular_buffer import CircularBuffer

N = 100000
CAPACITY = 1000

# 1. Benchmark Custom CircularBuffer
tracemalloc.start()
t0 = time.perf_counter()

cb = CircularBuffer(capacity=CAPACITY)
for i in range(N):
    cb.append(i)

t1 = time.perf_counter()
_, cb_peak = tracemalloc.get_traced_memory()
tracemalloc.stop()
cb_time = t1 - t0

# 2. Benchmark collections.deque
tracemalloc.start()
t0 = time.perf_counter()

dq = deque(maxlen=CAPACITY)
for i in range(N):
    dq.append(i)

t1 = time.perf_counter()
_, dq_peak = tracemalloc.get_traced_memory()
tracemalloc.stop()
dq_time = t1 - t0

# Print results
print(f"Custom CircularBuffer: Time = {cb_time:.4f}s | Peak Memory = {cb_peak / 1024:.2f} KB")
print(f"collections.deque: Time = {dq_time:.4f}s | Peak Memory = {dq_peak / 1024:.2f} KB")