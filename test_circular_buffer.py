import unittest
from circular_buffer import Circularbuffer

class testCircularBuffer(unittest.TestCase):
  def test_append_and_to_list(self):
    cb = CircularBuffer(capacity = 3)
    cb.append('RPM_1000')
    cb.append('RPM_2000')
    self.assertEqual(cb.count, 2)
    self.assertEqual(cb.to_list(), ['RPM_1000', 'RPM_2000'])

if __name__ == '__main__':
  unittest.main()


















