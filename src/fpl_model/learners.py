"""Three small learners in plain numpy: ridge regression, boosted trees and class chances.

`fit_*` is only called by scripts/train_model_v4.py. A forecast calls the
`*_predict` functions with stored numbers, so it never trains anything.
Missing inputs count as average in the regressions and as their own low value
in the trees.
"""
import numpy as np
from scipy.optimize import minimize

MISSING = -1e6


def sigmoid(x):
    return 1/(1+np.exp(-np.clip(x, -35, 35)))


def scale(x):
    return np.nanmean(x, axis=0), np.nanstd(x, axis=0)+1e-9


def design(x, centre, spread):
    return np.column_stack([np.ones(len(x)), np.nan_to_num((x-centre)/spread)])


def fit_linear(x, y, kind, *, ridge, offset=0.):
    """Logistic or Poisson regression; the constant is not shrunk."""
    centre, spread = scale(x)
    z, b = design(x, centre, spread), np.zeros(x.shape[1]+1)
    penalty = np.eye(len(b))*ridge
    penalty[0, 0] = 0
    if kind == 'poisson':
        b[0] = np.log(y.sum()/np.exp(offset+np.zeros(len(y))).sum())
    for _ in range(60):
        eta = z@b+offset
        p = sigmoid(eta) if kind == 'logit' else np.exp(np.clip(eta, -12, 6))
        v = p*(1-p) if kind == 'logit' else p
        step = np.linalg.solve((z*v[:, None]).T@z+penalty, z.T@(y-p)-penalty@b)
        b += step*min(1., 2/max(abs(step).max(), 1e-9))
        if abs(step).max() < 1e-8:
            return dict(centre=centre, spread=spread, weights=b)
    raise RuntimeError('Træningen konvergerede ikke.')


def linear_predict(model, x):
    return design(x, model['centre'], model['spread'])@model['weights']


def fit_trees(x, y, *, trees=140, depth=5, rate=.07, l2=30., smallest=30., bins=48, rows=.7, columns=.6, seed=0):
    """Boosted decision trees for a yes/no outcome (the idea behind LightGBM)."""
    x = np.nan_to_num(x, nan=MISSING).astype(np.float32)
    rng = np.random.default_rng(seed)
    n, width = x.shape
    cuts = [np.unique(np.quantile(c[rng.integers(0, n, min(n, 40000))], np.linspace(0, 1, bins+1)[1:-1])) for c in x.T]
    binned = np.column_stack([np.searchsorted(c, v, side='right') for c, v in zip(cuts, x.T)]).astype(np.uint8)
    base = float(np.log(y.mean()/(1-y.mean())))
    score = np.full(n, base)
    feature = np.full((trees, 2**depth-1), -1, np.int16)
    split = np.zeros((trees, 2**depth-1), np.int16)
    leaf = np.zeros((trees, 2**depth), np.float32)
    for t in range(trees):
        p = sigmoid(score)
        part = np.flatnonzero(rng.random(n) < rows)
        chosen = np.sort(rng.choice(width, max(1, int(width*columns)), replace=False))
        g, h, own, node = (y-p)[part], (p*(1-p))[part], binned[part], np.zeros(len(part), np.int32)
        for d in range(depth):
            k = 2**d
            total_g, total_h = np.bincount(node, g, k), np.bincount(node, h, k)
            best = np.full(k, 1e-9)
            for c in chosen:
                at = node*bins+own[:, c]
                left_g = np.bincount(at, g, k*bins).reshape(k, bins).cumsum(axis=1)
                left_h = np.bincount(at, h, k*bins).reshape(k, bins).cumsum(axis=1)
                right_g, right_h = total_g[:, None]-left_g, total_h[:, None]-left_h
                gain = np.where((left_h > smallest) & (right_h > smallest),
                                left_g**2/(left_h+l2)+right_g**2/(right_h+l2)-(total_g**2/(total_h+l2))[:, None], -1)
                j = gain.argmax(axis=1)
                value = gain[np.arange(k), j]
                better = value > best
                best[better] = value[better]
                feature[t, k-1:2*k-1][better] = c
                split[t, k-1:2*k-1][better] = j[better]
            f = feature[t, k-1+node]
            node = node*2+np.where(f >= 0, own[np.arange(len(part)), np.maximum(f, 0)] > split[t, k-1+node], False)
        leaf[t] = rate*np.bincount(node, g, 2**depth)/(np.bincount(node, h, 2**depth)+l2)
        score += _route(feature[t], split[t], leaf[t], binned)
    # Store the real threshold: "more than bin j" is the same as "at least cut j".
    threshold = np.full(split.shape, np.inf)
    for t, k in zip(*np.nonzero(feature >= 0)):
        threshold[t, k] = cuts[feature[t, k]][split[t, k]]
    return dict(base=np.array(base), feature=feature, threshold=threshold, leaf=leaf)


def _route(feature, limit, leaf, x, at_least=False):
    node, row = np.zeros(len(x), np.int64), np.arange(len(x))
    for d in range(int(np.log2(len(leaf)))):
        at = 2**d-1+node
        f = feature[at]
        value = x[row, np.maximum(f, 0)]
        right = value >= limit[at] if at_least else value > limit[at]
        node = node*2+(right & (f >= 0))
    return leaf[node].astype(float)


def trees_predict(model, x):
    x = np.nan_to_num(x, nan=MISSING).astype(np.float32)
    return float(model['base'])+sum(_route(f, s, v, x, at_least=True)
                                    for f, s, v in zip(model['feature'], model['threshold'], model['leaf']))


def fit_classes(x, y, *, ridge, classes=4):
    """Chance of 0, 1, 2 or 3 (multinomial regression against class 0)."""
    centre, spread = x.mean(axis=0), x.std(axis=0)+1e-9
    z, target = design(x, centre, spread), np.eye(classes)[y.astype(int)]

    def loss(b):
        b = b.reshape(classes-1, -1)
        p = _softmax(z@b.T)
        gradient = (p-target)[:, 1:].T@z
        gradient[:, 1:] += ridge*b[:, 1:]
        return -(target*np.log(p+1e-12)).sum()+.5*ridge*(b[:, 1:]**2).sum(), gradient.ravel()

    fit = minimize(loss, np.zeros((classes-1)*z.shape[1]), jac=True, method='L-BFGS-B', options=dict(maxiter=500))
    return dict(centre=centre, spread=spread, weights=fit.x.reshape(classes-1, -1))


def _softmax(e):
    e = np.column_stack([np.zeros(len(e)), e])
    e = np.exp(e-e.max(axis=1, keepdims=True))
    return e/e.sum(axis=1, keepdims=True)


def classes_predict(model, x):
    return _softmax(design(x, model['centre'], model['spread'])@model['weights'].T)
