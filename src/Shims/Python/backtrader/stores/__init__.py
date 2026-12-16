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
"""Live-broker stores cannot connect in QuantroLean. VisualChart's live store (VCStore) exists so scripts import, and
it raises when asked for live data or a live broker; its file store (VChartFile) makes data feeds as in backtrader.
Interactive Brokers' and Oanda's are missing, as in backtrader without ibpy and oandapy (bt.stores.IBStore is an
AttributeError there)."""


class Store:
    BrokerCls = None
    DataCls = None

    def __init__(self, *args, **kwargs):
        self.kwargs = kwargs

    def getdata(self, *args, **kwargs):
        raise RuntimeError("live data stores are not available in QuantroLean")

    def getbroker(self, *args, **kwargs):
        raise RuntimeError("live broker stores are not available in QuantroLean")

    @classmethod
    def getdata_cls(cls, *args, **kwargs):
        return cls().getdata(*args, **kwargs)


class VCStore(Store):
    pass


class VChartFile(Store):
    """Visual Chart's on-disk files: not a live store - getdata makes a VChartFile data feed, as in backtrader (its
    path is the `path` keyword; backtrader looks it up in the Windows registry when it is missing)"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._path = kwargs.get("path") or ""

    def get_datapath(self):
        return self._path

    def getdata(self, *args, **kwargs):
        from ..feeds import VChartFile as _VChartFileData
        data = _VChartFileData(*args, **kwargs)
        data._store = self
        return data
