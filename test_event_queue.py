"""Phase 5 - Unit tests for the heap-based EventQueue."""

import unittest

from event_queue import EventQueue, Priority


class TestEventQueue(unittest.TestCase):
    def setUp(self):
        self.queue = EventQueue()

    def test_pops_most_urgent_first(self):
        self.queue.push(Priority.INFO, 1.0, "SWEEP_COMPLETE")
        self.queue.push(Priority.CRITICAL, 2.0, "DTC", {"code": "P0217"})
        self.queue.push(Priority.WARNING, 3.0, "COOLANT_HIGH")
        order = [self.queue.pop().priority for _ in range(3)]
        self.assertEqual(order, [Priority.CRITICAL, Priority.WARNING, Priority.INFO])

    def test_equal_priority_pops_oldest_first(self):
        self.queue.push(Priority.WARNING, 5.0, "LATER")
        self.queue.push(Priority.WARNING, 1.0, "EARLIER")
        self.assertEqual(self.queue.pop().event_type, "EARLIER")

    def test_full_ties_keep_insertion_order_without_comparing_payloads(self):
        # Same priority, timestamp and type: without the sequence tie-breaker,
        # heapq would compare the dicts and raise TypeError.
        self.queue.push(Priority.CRITICAL, 0.0, "DTC", {"code": "P0217"})
        self.queue.push(Priority.CRITICAL, 0.0, "DTC", {"code": "P0219"})
        self.assertEqual(self.queue.pop().payload["code"], "P0217")
        self.assertEqual(self.queue.pop().payload["code"], "P0219")

    def test_peek_does_not_remove(self):
        self.queue.push(Priority.INFO, 0.0, "RESUME")
        self.assertEqual(self.queue.peek().event_type, "RESUME")
        self.assertEqual(len(self.queue), 1)

    def test_len_and_truthiness(self):
        self.assertFalse(self.queue)
        self.queue.push(Priority.INFO, 0.0, "RESUME")
        self.assertTrue(self.queue)
        self.assertEqual(len(self.queue), 1)

    def test_pop_empty_raises(self):
        with self.assertRaises(IndexError):
            self.queue.pop()


if __name__ == "__main__":
    unittest.main()