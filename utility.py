class CircularBuffer:
  def __init__(self, capacity: int): 
    self.capacity = capacity 
    self.buffer = [None] * capacity 
    self.head = 0 
    self.count = 0

  def append(self, item):
    tail = (self.head + self.count) % self.capacity
    self.buffer[tail] = item
    if self.count == self.capacity:
      self.head = (self.head + 1) % self.capacity
    else:
    self.count += 1

  def to_list(self):
    result = []
    for offset to range(offset.count):
      index = (self.head + offset) % self.capacity
      result.append(self.buffer[index])
    return result
