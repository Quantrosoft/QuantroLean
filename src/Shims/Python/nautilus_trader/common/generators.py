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
"""nautilus_trader.common.generators: identifier generators.

[ID-FORMAT] measured on the original: <prefix>-<YYYYMMDD>-<HHMMSS>-<trader tag>-<strategy tag>-<count> with the
clock's UTC time at generation (O for client orders, OL for order lists, P for positions, a flipped position id
ends in F); without hyphens the parts are joined directly; with uuids a client order id is a new UUID4."""
from nautilus_trader.core.datetime import unix_nanos_to_dt
from nautilus_trader.core.uuid import UUID4
from nautilus_trader.model.identifiers import ClientOrderId, OrderListId, PositionId


def _stamp(clock, hyphens: bool) -> str:
    dt = unix_nanos_to_dt(clock.timestamp_ns())
    return dt.strftime("%Y%m%d-%H%M%S" if hyphens else "%Y%m%d%H%M%S")


class IdentifierGenerator:
    def __init__(self, trader_id, clock):
        self._clock = clock
        self._id_tag_trader = trader_id.get_tag()


class ClientOrderIdGenerator(IdentifierGenerator):
    def __init__(self, trader_id, strategy_id, clock, initial_count: int = 0, use_uuids: bool = False,
                 use_hyphens: bool = True):
        super().__init__(trader_id, clock)
        self._id_tag_strategy = strategy_id.get_tag()
        self.count = int(initial_count)
        self.use_uuids = bool(use_uuids)
        self.use_hyphens = bool(use_hyphens)

    def set_count(self, count: int):
        self.count = int(count)

    def generate(self):
        if self.use_uuids:
            return ClientOrderId(str(UUID4()))
        self.count += 1
        if self.use_hyphens:
            return ClientOrderId(f"O-{_stamp(self._clock, True)}-{self._id_tag_trader}-{self._id_tag_strategy}-"
                                 f"{self.count}")
        return ClientOrderId(f"O{_stamp(self._clock, False)}{self._id_tag_trader}{self._id_tag_strategy}"
                             f"{self.count}")

    def reset(self):
        self.count = 0


class OrderListIdGenerator(IdentifierGenerator):
    def __init__(self, trader_id, strategy_id, clock, initial_count: int = 0):
        super().__init__(trader_id, clock)
        self._id_tag_strategy = strategy_id.get_tag()
        self.count = int(initial_count)

    def set_count(self, count: int):
        self.count = int(count)

    def generate(self):
        self.count += 1
        return OrderListId(f"OL-{_stamp(self._clock, True)}-{self._id_tag_trader}-{self._id_tag_strategy}-"
                           f"{self.count}")

    def reset(self):
        self.count = 0


class PositionIdGenerator(IdentifierGenerator):
    def __init__(self, trader_id, clock):
        super().__init__(trader_id, clock)
        self._counts = {}

    def set_count(self, strategy_id, count: int):
        self._counts[strategy_id] = int(count)

    def get_count(self, strategy_id) -> int:
        return self._counts.get(strategy_id, 0)

    def generate(self, strategy_id, flipped: bool = False):
        n = self._counts.get(strategy_id, 0) + 1
        self._counts[strategy_id] = n
        return PositionId(f"P-{_stamp(self._clock, True)}-{self._id_tag_trader}-{strategy_id.get_tag()}-{n}"
                          f"{'F' if flipped else ''}")

    def reset(self):
        self._counts.clear()


__all__ = ["ClientOrderIdGenerator", "IdentifierGenerator", "OrderListIdGenerator", "PositionIdGenerator"]
