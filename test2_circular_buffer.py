import unittest
from circular_buffer import CircularBuffer


class TestCircularBuffer(unittest.TestCase):
    def test_overwrite_when_full(self):
        cb = CircularBuffer(capacity=3)
        cb.append('RPM_1000')
        cb.append('RPM_2000')
        cb.append('RPM_3000')
        cb.append('RPM_4000')  # Should overwrite 'RPM_1000'

        self.assertEqual(cb.count, 3)
        self.assertEqual(cb.to_list(), ['RPM_2000', 'RPM_3000', 'RPM_4000'])


if __name__ == '__main__':
    unittest.main()