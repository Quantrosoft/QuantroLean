# MIT License
# Copyright (c) 2026 Quantrosoft Pte. Ltd.
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
"""QuantroLean jesse shim: DynamicNumpyArray - rows 0..index of a numpy buffer that doubles when full.

Reads hand out views of the current buffer (a slice is buffer[start:min(stop, index + 1)]), so a strategy that keeps
self.candles keeps the rows it saw while later appends land in a new buffer once the old one is full - as in jesse."""
import numpy as np


def _shift_up(arr: np.ndarray, num: int) -> np.ndarray:
    out = np.zeros_like(arr)
    out[:-num] = arr[num:]
    return out


class DynamicNumpyArray:
    def __init__(self, shape: tuple, drop_at: int = None):
        self.shape = shape
        self.bucket_size = shape[0]
        self.drop_at = drop_at
        self._state = (np.zeros(shape), -1)

    @property
    def array(self) -> np.ndarray:
        return self._state[0]

    @array.setter
    def array(self, value: np.ndarray) -> None:
        self._state = (value, self._state[1])

    @property
    def index(self) -> int:
        return self._state[1]

    @index.setter
    def index(self, value: int) -> None:
        self._state = (self._state[0], value)

    def snapshot(self) -> tuple:
        return self._state

    def __str__(self) -> str:
        arr, idx = self._state
        return str(arr[:idx + 1])

    def __len__(self) -> int:
        return self._state[1] + 1

    def __getitem__(self, i):
        arr, idx = self._state
        n = idx + 1
        if isinstance(i, slice):
            start = i.start or 0
            stop = n if i.stop is None else i.stop
            if stop < 0:
                stop += n
            return arr[start:min(stop, n)]
        if i < 0:
            i += n
        if idx == -1 or i > idx or i < 0:
            raise IndexError(f'list assignment index out of range. self.index={idx}, i={i}')
        return arr[i]

    def __setitem__(self, i, item) -> None:
        arr, idx = self._state
        n = idx + 1
        if isinstance(i, slice):
            start, stop = i.start, i.stop
            if start is not None and start < 0:
                start = n - abs(start)
            if stop is None:
                stop = start + len(item)
            if stop < 0:
                stop = n - abs(stop)
            arr[slice(start, stop, i.step)] = item
            return
        if i < 0:
            i += n
        if i > idx or i < 0:
            raise IndexError('list assignment index out of range')
        arr[i] = item

    def _grow(self, arr: np.ndarray, idx: int, need: int) -> np.ndarray:
        if need <= len(arr):
            return arr
        size = max(need, len(arr) * 2, max(self.bucket_size, 1))
        bigger = np.zeros((size,) + tuple(arr.shape[1:]), dtype=arr.dtype)
        if idx >= 0:
            bigger[:idx + 1] = arr[:idx + 1]
        return bigger

    def _drop(self, arr: np.ndarray, new_idx: int):
        if self.drop_at is not None and new_idx != 0 and (new_idx + 1) % self.drop_at == 0:
            k = int(self.drop_at / 2)
            return _shift_up(arr, k), new_idx - k
        return arr, new_idx

    def append(self, item) -> None:
        arr, idx = self._state
        arr = self._grow(arr, idx, idx + 2)
        arr, new_idx = self._drop(arr, idx + 1)
        arr[new_idx] = item
        self._state = (arr, new_idx)

    def append_multiple(self, items) -> None:
        k = len(items)
        arr, idx = self._state
        arr = self._grow(arr, idx, idx + k + 1)
        arr, new_idx = self._drop(arr, idx + k)
        arr[new_idx - k + 1:new_idx + 1] = items
        self._state = (arr, new_idx)

    def get_last_item(self):
        arr, idx = self._state
        if idx == -1:
            raise IndexError('list assignment index out of range. array is empty which means no past item exists')
        return arr[idx]

    def get_past_item(self, past_index):
        arr, idx = self._state
        if idx == -1:
            raise IndexError('list assignment index out of range. array is empty which means no past item exists')
        if idx - past_index < 0:
            raise IndexError(f'list assignment index out of range. Max allowed is self.index={idx}, '
                             f'past_index={past_index}')
        return arr[idx - past_index]

    def flush(self) -> None:
        self._state = (np.zeros(self.shape), -1)
        self.bucket_size = self.shape[0]

    def delete(self, index: int, axis=None) -> None:
        arr, idx = self._state
        arr = np.delete(arr, index, axis=axis)
        if arr.shape[0] <= self.shape[0]:
            arr = np.concatenate((arr, np.zeros(self.shape)), axis=0)
        self._state = (arr, idx - 1)
