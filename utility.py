class CircularBuffer:
  def __init__(self, capacity: int): 
  self.capacity = capacity 
  self.buffer = [None] * capacity 
  self.head = 0 
  self.count = 0
