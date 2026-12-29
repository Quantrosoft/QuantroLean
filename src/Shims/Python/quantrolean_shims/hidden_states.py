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
"""hmmlearn as far as strategies use it, written from its public guide and the textbook formulas (Baum-Welch, Viterbi): GaussianHMM with the
covariance types full, diag, spherical and tied. The passes along the bars go in blocks [BLOCKS], so that a fit over years of bars takes a second."""
from __future__ import annotations

import sys
import types
from math import isqrt

import numpy as np

TINY = 1e-300


def _times(a, b, best: bool) -> np.ndarray:
    """matrix products; best: the largest term in place of the sum of all"""
    return (a[..., :, :, None] * b[..., None, :, :]).max(-2) if best else a @ b


def _along(start: np.ndarray, steps: np.ndarray, best: bool = False) -> tuple:
    """start, start @ steps[0], start @ steps[0] @ steps[1] ... each scaled to a sum of 1, and the logs of the scales [BLOCKS]: the products within
    every block are made for all blocks at once, then the blocks are joined"""
    n, k = len(steps), len(start)
    total = max(start.sum(), TINY)
    out, logs = np.empty((n + 1, k)), np.zeros(n + 1)
    out[0], logs[0] = start / total, np.log(total)
    if not n:
        return out, logs
    size = max(isqrt(n), 1)
    blocks = -(-n // size)
    m = np.concatenate([steps, np.broadcast_to(np.eye(k), (blocks * size - n, k, k))]).reshape(blocks, size, k, k)
    p, scale = np.empty_like(m), np.zeros((blocks, size))
    p[:, 0] = m[:, 0]
    for i in range(size):
        if i:
            p[:, i] = _times(p[:, i - 1], m[:, i], best)
        s = np.maximum(p[:, i].max((1, 2)), TINY)
        p[:, i] /= s[:, None, None]
        scale[:, i] = np.log(s) + (scale[:, i - 1] if i else 0.0)
    v, seen = out[0], np.empty((blocks, size, k))
    for b in range(blocks):
        seen[b] = (v[None, :, None] * p[b]).max(1) if best else v @ p[b]
        v = seen[b, -1] / max(seen[b, -1].sum(), TINY)
    sums = np.maximum(seen.sum(-1), TINY)
    out[1:] = (seen / sums[..., None]).reshape(-1, k)[:n]
    ends = np.r_[0.0, np.cumsum(np.log(sums[:, -1]) + scale[:, -1])[:-1]]
    logs[1:] = logs[0] + (ends[:, None] + np.log(sums) + scale).reshape(-1)[:n]
    return out, logs


class ConvergenceMonitor:
    def __init__(self, tol, n_iter, verbose=False):
        self.tol, self.n_iter, self.verbose, self.history, self.iter = tol, n_iter, verbose, [], 0

    @property
    def converged(self) -> bool:
        h = self.history
        return self.iter == self.n_iter or len(h) >= 2 and h[-1] - h[-2] < self.tol


class GaussianHMM:
    def __init__(self, n_components=1, covariance_type="diag", min_covar=1e-3, startprob_prior=1.0, transmat_prior=1.0, means_prior=0, means_weight=0,
                 covars_prior=1e-2, covars_weight=1, algorithm="viterbi", random_state=None, n_iter=10, tol=1e-2, verbose=False, params="stmc",
                 init_params="stmc", implementation="log"):
        if covariance_type not in ("full", "diag", "spherical", "tied"):
            raise ValueError("covariance_type must be one of spherical, diag, full, tied")
        self._options = {k: v for k, v in locals().items() if k != "self"}
        self.__dict__.update(self._options)
        self.monitor_ = ConvergenceMonitor(tol, n_iter, verbose)

    def get_params(self, deep=True) -> dict:
        return {k: getattr(self, k) for k in self._options}

    def set_params(self, **params):
        self.__dict__.update(params)
        return self

    # --- the densities
    @property
    def covars_(self) -> np.ndarray:
        """a matrix for each state, as the guide's examples read them (np.diag(model.covars_[i])); tied: the one of all"""
        return self._cov[0] if self.covariance_type == "tied" else self._cov

    @covars_.setter
    def covars_(self, value):
        v, k = np.asarray(value, float), self.n_components
        f = self.means_.shape[1] if hasattr(self, "means_") else v.shape[-1]
        if self.covariance_type == "tied" and v.ndim == 2:
            v = np.broadcast_to(v, (k, f, f))
        elif v.ndim < 3:
            v = np.eye(f)[None] * (v.reshape(k, 1, 1) if v.size == k and self.covariance_type == "spherical" else v.reshape(k, 1, f))
        self._cov = np.array(v)

    def _table(self, X) -> np.ndarray:
        X = np.asarray(X, float)
        if X.ndim != 2:
            raise ValueError(f"Expected 2D array, got {X.ndim}D array instead")
        if not np.isfinite(X).all():
            raise ValueError("Input X contains NaN or infinity.")
        return X

    def _logs(self, X) -> np.ndarray:
        """the log density of each row in each state"""
        out = np.empty((len(X), self.n_components))
        for i, (mean, cov) in enumerate(zip(self.means_, self._cov)):
            low = np.linalg.cholesky(cov)
            z = np.linalg.solve(low, (X - mean).T)
            out[:, i] = -0.5 * (len(mean) * np.log(2 * np.pi) + (z * z).sum(0)) - np.log(np.diag(low)).sum()
        return out

    def _parts(self, X, lengths):
        at = 0
        for n in [len(X)] if lengths is None else lengths:
            yield at, at + n
            at += n

    def _pass(self, logs, best=False) -> tuple:
        """(log likelihood, what each state has of each row, the steps and both passes)"""
        top = logs.max(1)
        b = np.exp(logs - top[:, None])
        steps = self.transmat_[None] * b[1:, None, :]
        ahead, scale = _along(self.startprob_ * b[0], steps, best)
        back = _along(np.ones(self.n_components), steps[::-1].transpose(0, 2, 1), best)[0][::-1]
        g = ahead * back
        return scale[-1] + top.sum(), g / np.maximum(g.sum(1, keepdims=True), TINY), steps, ahead, back

    # --- the fit
    def _begin(self, X):
        k, f = self.n_components, X.shape[1]
        if len(X) < k:
            raise ValueError(f"n_samples={len(X)} should be >= n_clusters={k}.")
        if "s" in self.init_params or not hasattr(self, "startprob_"):
            self.startprob_ = np.full(k, 1.0 / k)
        if "t" in self.init_params or not hasattr(self, "transmat_"):
            self.transmat_ = np.full((k, k), 1.0 / k)
        if "m" in self.init_params or not hasattr(self, "means_"):
            from sklearn.cluster import KMeans
            seed = self.random_state if isinstance(self.random_state, (int, np.integer)) else 0
            self.means_ = KMeans(n_clusters=k, random_state=int(seed), n_init=10).fit(X).cluster_centers_
        if "c" in self.init_params or not hasattr(self, "_cov"):
            whole = np.atleast_2d(np.cov(X.T)) + self.min_covar * np.eye(f)
            if self.covariance_type == "spherical":
                whole = np.eye(f) * np.diag(whole).mean()
            elif self.covariance_type == "diag":
                whole = np.diag(np.diag(whole))
            self._cov = np.repeat(whole[None], k, 0)

    def fit(self, X, lengths=None):
        X = self._table(X)
        self._begin(X)
        self.n_features = X.shape[1]
        self.monitor_ = ConvergenceMonitor(self.tol, self.n_iter, self.verbose)
        for _ in range(self.n_iter):
            logs, total = self._logs(X), 0.0
            first, moves, share = np.zeros(self.n_components), np.zeros((self.n_components,) * 2), np.empty((len(X), self.n_components))
            for a, z in self._parts(X, lengths):
                said, g, steps, ahead, back = self._pass(logs[a:z])
                total, share[a:z] = total + said, g
                first += g[0]
                if z - a > 1:
                    both = ahead[:-1, :, None] * steps * back[1:, None, :]
                    moves += (both / np.maximum(both.sum((1, 2), keepdims=True), TINY)).sum(0)
            self._learn(X, share, first, moves)
            self.monitor_.history.append(total)
            self.monitor_.iter += 1
            if len(self.monitor_.history) > 1 and self.monitor_.history[-1] - self.monitor_.history[-2] < self.tol:
                break
        return self

    def _learn(self, X, share, first, moves):
        k, f = self.n_components, X.shape[1]
        if "s" in self.params:
            first = np.maximum(self.startprob_prior - 1.0 + first, 0.0)
            self.startprob_ = first / max(first.sum(), TINY)
        if "t" in self.params:
            moves = np.maximum(self.transmat_prior - 1.0 + moves, 0.0)
            sums = moves.sum(1, keepdims=True)
            self.transmat_ = np.where(sums > 0, moves / np.maximum(sums, TINY), self.transmat_)
        held = share.sum(0)
        if "m" in self.params:
            self.means_ = (self.means_weight * np.broadcast_to(self.means_prior, (k, f)) + share.T @ X) / np.maximum(self.means_weight + held, 1e-10)[:, None]
        if "c" in self.params:
            away = X[None] - self.means_[:, None]
            spread = np.einsum("ti,itf,itg->ifg", share, away, away, optimize=True)
            if self.covariance_type == "tied":
                spread = np.repeat(spread.sum(0)[None], k, 0)
                held = np.full(k, held.sum())
            cov = (self.covars_prior * np.eye(f) + spread) / (max(self.covars_weight - 1.0, 0.0) + np.maximum(held, 1e-10))[:, None, None]
            if self.covariance_type == "diag":
                cov = cov * np.eye(f)
            elif self.covariance_type == "spherical":
                cov = np.eye(f)[None] * np.trace(cov, axis1=1, axis2=2)[:, None, None] / f
            self._cov = cov

    # --- what it says
    def score_samples(self, X, lengths=None) -> tuple:
        X = self._table(X)
        got = [self._pass(self._logs(X[a:z]))[:2] for a, z in self._parts(X, lengths)]
        return sum(g[0] for g in got), np.concatenate([g[1] for g in got])

    def score(self, X, lengths=None) -> float:
        return float(self.score_samples(X, lengths)[0])

    def predict_proba(self, X, lengths=None) -> np.ndarray:
        return self.score_samples(X, lengths)[1]

    def decode(self, X, lengths=None, algorithm=None) -> tuple:
        """the most likely path (viterbi: at every bar the state of the best path through it) or the most likely state of each bar (map)"""
        X = self._table(X)
        best = (algorithm or self.algorithm) != "map"
        total, states = 0.0, []
        for a, z in self._parts(X, lengths):
            logs = self._logs(X[a:z])
            _, g, *_ = self._pass(logs, best)
            path = g.argmax(1)
            with np.errstate(divide="ignore"):
                total += (np.log(self.startprob_[path[0]]) + np.log(self.transmat_[path[:-1], path[1:]]).sum() + logs[np.arange(len(path)), path].sum()
                          if best else np.log(g.max(1)).sum())
            states.append(path)
        return float(total), np.concatenate(states)

    def predict(self, X, lengths=None) -> np.ndarray:
        return self.decode(X, lengths)[1]

    def fit_predict(self, X, lengths=None) -> np.ndarray:
        return self.fit(X, lengths).predict(X, lengths)

    def _numbers(self) -> int:
        k, f = self.n_components, self.means_.shape[1]
        return k - 1 + k * (k - 1) + k * f + {"spherical": k, "diag": k * f, "full": k * f * (f + 1) // 2, "tied": f * (f + 1) // 2}[self.covariance_type]

    def aic(self, X, lengths=None) -> float:
        return -2 * self.score(X, lengths) + 2 * self._numbers()

    def bic(self, X, lengths=None) -> float:
        return -2 * self.score(X, lengths) + self._numbers() * np.log(len(X))

    def get_stationary_distribution(self) -> np.ndarray:
        values, vectors = np.linalg.eig(self.transmat_.T)
        v = np.real(vectors[:, np.argmax(np.real(values))])
        return v / v.sum()

    def sample(self, n_samples=1, random_state=None, currstate=None) -> tuple:
        rng = np.random.default_rng(self.random_state if random_state is None else random_state)
        states = [int(rng.choice(self.n_components, p=self.startprob_)) if currstate is None else int(currstate)]
        while len(states) < n_samples:
            states.append(int(rng.choice(self.n_components, p=self.transmat_[states[-1]])))
        return np.array([rng.multivariate_normal(self.means_[s], self._cov[s]) for s in states]), np.array(states)


def install():
    top, hmm, base = (types.ModuleType(n) for n in ("hmmlearn", "hmmlearn.hmm", "hmmlearn.base"))
    hmm.GaussianHMM, base.ConvergenceMonitor = GaussianHMM, ConvergenceMonitor
    top.hmm, top.base, top.__path__, top.__version__ = hmm, base, [], "0.3.3"
    for m in (top, hmm, base):
        m.__file__ = "quantrolean_shims"
        sys.modules[m.__name__] = m
