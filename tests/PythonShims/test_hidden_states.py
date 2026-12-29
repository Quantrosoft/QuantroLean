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
"""hidden_states.py (hmmlearn's GaussianHMM) against every path of a short series, a fit on a series whose states are known, and the bricks of
stocktrends' Renko. Run: python tests/PythonShims/test_hidden_states.py"""
import itertools
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"))
from quantrolean_shims import hidden_states, indicator_packages  # noqa: E402


def every_path(m, x):
    """the log likelihood, the share of each state at each row and the best path, by trying every path"""
    logs, k, n = m._logs(x), m.n_components, len(x)
    total, share, best = -np.inf, np.zeros((n, k)), (-np.inf, None)
    for p in itertools.product(range(k), repeat=n):
        said = np.log(m.startprob_[p[0]]) + sum(np.log(m.transmat_[a, b]) for a, b in zip(p, p[1:])) + sum(logs[t, s] for t, s in enumerate(p))
        total = np.logaddexp(total, said)
        for t, s in enumerate(p):
            share[t, s] += np.exp(said)
        best = max(best, (said, p))
    return total, share / np.exp(total), best


def main():
    hidden_states.install()
    indicator_packages.install()
    from hmmlearn.hmm import GaussianHMM
    from stocktrends import Renko
    bad, rng = [], np.random.default_rng(3)

    def check(name, ok, *said):
        print("ok " if ok else "BAD", name, *([] if ok else said))
        if not ok:
            bad.append(name)

    one = np.array([[1., .3], [.3, .5]])
    for kind, cov in dict(full=np.array([one, 2 * one, one / 2]), diag=np.array([[1., 2.], [.5, 1.], [1., 1.]]), spherical=np.array([1., 2., .5]), tied=one).items():
        m = GaussianHMM(3, kind)
        m.startprob_, m.transmat_ = np.array([.5, .3, .2]), np.array([[.8, .1, .1], [.2, .7, .1], [.1, .3, .6]])
        m.means_ = np.array([[0., 1.], [1., 0.], [-1., -1.]])
        m.covars_ = cov
        x = rng.normal(size=(8, 2))
        total, share, (said, path) = every_path(m, x)
        got, states = m.decode(x)
        check(kind, np.isclose(m.score(x), total) and np.allclose(m.predict_proba(x), share) and np.isclose(got, said) and tuple(states) == path)
    true = np.repeat(np.arange(10) % 2, 300)
    x = (np.where(true == 1, .02, .006) * rng.normal(size=3000) + np.where(true == 1, -.004, .004))[:, None]
    m = GaussianHMM(n_components=2, covariance_type="full", n_iter=200, tol=1e-4, random_state=1).fit(x)
    states = m.predict(x)
    check("fit", max((states == true).mean(), (states != true).mean()) > .97 and (np.diff(m.monitor_.history) > -.1).all() and np.diag(m.transmat_).min() > .97, m.transmat_, m.means_)
    c = [10.4, 11.2, 13.1, 12.5, 11.9, 11.0, 10.9, 13.0]
    r = Renko(pd.DataFrame(dict(date=range(8), open=c, high=c, low=c, close=c)))
    r.brick_size = 1
    b = r.get_ohlc_data()
    check("bricks", [tuple(v) for v in b[["date", "open", "close", "uptrend"]].itertuples(index=False)] ==
          [(1, 10, 11, True), (2, 11, 12, True), (2, 12, 13, True), (5, 12, 11, False), (7, 12, 13, True)], b)
    print("all good" if not bad else f"{len(bad)} BAD: {bad}")
    raise SystemExit(bool(bad))


if __name__ == "__main__":
    main()
