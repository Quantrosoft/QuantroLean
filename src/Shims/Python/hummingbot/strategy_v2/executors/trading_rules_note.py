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
"""[HB-NO-TRADING-RULES] The position, DCA, grid and TWAP executors read the exchange's trading rules while they are
constructed. hummingbot's mock paper exchange - the exchange of every QuantroLean hummingbot backtest - has no
trading rules, so in hummingbot the construction of these executors ends there with an AttributeError, and so it
does here. Their order logic is never reached in a backtest and is not modeled; a control loop that would run it
says so instead."""

NOT_MODELED = ("{name}: the order logic of this executor needs exchange trading rules, which the backtest exchange "
               "does not have; it is not modeled")


async def not_modeled(executor):
    raise NotImplementedError(NOT_MODELED.format(name=type(executor).__name__))
