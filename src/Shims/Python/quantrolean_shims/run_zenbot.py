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
"""Worker: one Zenbot strategy (Node.js), run on the bars of the shims.

  python -B run_zenbot.py --file extensions/strategies/x/strategy.js --run-dir out [--bars <folder>] [--data <folder>]
      [--markets BTCUSD,XAUUSD] [--timeframes own,1h,4h] [--trades] [--equity] [--time-limit 120]

js/zenbot.js holds what a strategy finds; everything else is run_gekko.py: the folder of repository files (--data), the walls
around the file, one run for every pair of market and timeframe, "spot" and "both sides", the form of the result. "own" is the
period_length the strategy's getOptions() gives, built from the minutes; options keep the strategy's defaults.

Costs are not part of the result: fee 0 in every row of trade_list."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from quantrolean_shims.run_gekko import main  # noqa: E402

if __name__ == "__main__":
    main("zenbot", __doc__.split("\n")[0], "own,1h,4h")
