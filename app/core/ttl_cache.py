from collections import OrderedDict
from threading import RLock
from time import monotonic
from concurrent.futures import Future


class TTLCache:
    """Bounded, process-local cache. A single lock also coalesces identical in-flight requests."""

    def __init__(self, capacity: int = 256, ttl_seconds: int = 300):
        self.capacity = capacity
        self.ttl_seconds = ttl_seconds
        self.values = OrderedDict()
        self.lock = RLock()
        self.pending = {}

    def get_or_create(self, key, create):
        with self.lock:
            record = self.values.get(key)
            if record is not None and record[0] > monotonic():
                self.values.move_to_end(key)
                return record[1], True
            self.values.pop(key, None)
            future = self.pending.get(key)
            owner = future is None
            if owner:
                future = Future()
                self.pending[key] = future
        if not owner:
            return future.result(), True
        try:
            value = create()
        except BaseException as error:
            with self.lock:
                self.pending.pop(key, None)
                future.set_exception(error)
            raise
        with self.lock:
            self.values[key] = (monotonic() + self.ttl_seconds, value)
            while len(self.values) > self.capacity:
                self.values.popitem(last=False)
            self.pending.pop(key, None)
            future.set_result(value)
            return value, False
