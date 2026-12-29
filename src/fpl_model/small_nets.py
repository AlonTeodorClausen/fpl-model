"""A small neural net for yes/no outcomes in plain numpy: one hidden layer, dropout and Adam.

`fit_net` is only called by scripts/train_model_v6.py; a forecast calls
`net_predict` with stored numbers. Missing inputs count as average.
"""
import numpy as np

from fpl_model.learners import scale, sigmoid

LIMIT = 5.


def _inputs(x, centre, spread):
    return np.clip(np.nan_to_num((x-centre)/spread), -LIMIT, LIMIT).astype(np.float32)


def fit_net(x, y, *, seed=0, hidden=128, epochs=14, shrink=1e-3, rate=2e-3, batch=512, drop=.15):
    rng = np.random.default_rng(seed)
    centre, spread = scale(x)
    x, y = _inputs(x, centre, spread), np.asarray(y, float)
    width = [x.shape[1], hidden, 1]
    values = [rng.normal(0, np.sqrt(2/a), (a, b)).astype(np.float32) for a, b in zip(width, width[1:])]
    values += [np.zeros(hidden, np.float32), np.full(1, np.log(y.mean()/(1-y.mean())), np.float32)]
    first, second, step = [np.zeros_like(v) for v in values], [np.zeros_like(v) for v in values], 0
    for epoch in range(epochs):
        order, speed = rng.permutation(len(x)), rate*.5*(1+np.cos(np.pi*epoch/epochs))+1e-5
        for start in range(0, len(x), batch):
            part = order[start:start+batch]
            own = x[part]
            middle = np.maximum(own@values[0]+values[2], 0)
            keep = (rng.random(middle.shape) > drop)/(1-drop)
            thinned = (middle*keep).astype(np.float32)
            miss = ((sigmoid((thinned@values[1]+values[3])[:, 0])-y[part])/len(part)).astype(np.float32)[:, None]
            back = (miss@values[1].T)*(middle > 0)*keep
            gradients = (own.T@back+shrink*values[0], thinned.T@miss+shrink*values[1], back.sum(axis=0), miss.sum(axis=0))
            step += 1
            for k, g in enumerate(gradients):
                first[k] = .9*first[k]+.1*g
                second[k] = .999*second[k]+.001*g*g
                values[k] -= (speed*(first[k]/(1-.9**step))/(np.sqrt(second[k]/(1-.999**step))+1e-8)).astype(np.float32)
    return dict(centre=centre, spread=spread, inner=values[0], outer=values[1], inner_shift=values[2], outer_shift=values[3])


def net_predict(model, x):
    middle = np.maximum(_inputs(x, model['centre'], model['spread'])@model['inner']+model['inner_shift'], 0)
    return sigmoid((middle@model['outer']+model['outer_shift'])[:, 0].astype(float))
