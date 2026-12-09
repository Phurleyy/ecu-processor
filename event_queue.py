"""
Phase 3 - Safety priority queue built on a binary min-heap (heapq).

Events are stored in the heap as tuples:

    (priority, timestamp, sequence, event_type, payload)

Python compares tuples left to right, so the heap orders events by priority
first (0 = most urgent), then by timestamp (older first). The sequence number
is a tie-breaker: without it, two events with the same priority, timestamp and
type would fall through to comparing their payload dicts, which raises
TypeError. It also guarantees first-in, first-out order for exact ties.
"""

import heapq
import itertools
from enum import IntEnum
from typing import NamedTuple


class Priority(IntEnum):
    CRITICAL = 0   # triggers an emergency stop
    WARNING = 1    # alert the operator
    INFO = 2       # routine log message


class Event(NamedTuple):
    priority: Priority
    timestamp: float
    event_type: str
    payload: dict


class EventQueue:
    """Min-heap priority queue: the most urgent event is always at index 0."""

    def __init__(self):
        self._heap = []
        self._sequence = itertools.count()

    def push(self, priority, timestamp, event_type, payload=None):
        """O(log n): append to the end of the array, then sift up."""
        entry = (int(priority), timestamp, next(self._sequence), event_type,
                 payload if payload is not None else {})
        heapq.heappush(self._heap, entry)

    def pop(self):
        """O(log n): remove the root (most urgent event), then sift down."""
        if not self._heap:
            raise IndexError("pop from empty EventQueue")
        priority, timestamp, _, event_type, payload = heapq.heappop(self._heap)
        return Event(Priority(priority), timestamp, event_type, payload)

    def peek(self):
        """O(1): the root of a min-heap is always the smallest item."""
        if not self._heap:
            raise IndexError("peek at empty EventQueue")
        priority, timestamp, _, event_type, payload = self._heap[0]
        return Event(Priority(priority), timestamp, event_type, payload)

    def __len__(self):
        return len(self._heap)