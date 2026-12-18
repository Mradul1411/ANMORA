import warnings
import numpy as np
import pandas as pd
from statsmodels.tsa.arima.model import ARIMA

warnings.filterwarnings("ignore")

df = pd.read_csv("counts_clean.csv")
vals = df["density"].values

group = 6
m = len(vals) // group
y = vals[len(vals) - m * group:].reshape(m, group).mean(axis=1)
print("points (1 minute each):", m)

def last_value(train, steps):
    return np.full(steps, train[-1])

def hist_mean(train, steps):
    return np.full(steps, train.mean())

def arima011(train, steps):
    return np.asarray(ARIMA(train, order=(0, 1, 1)).fit().forecast(steps))

def arma11(train, steps):
    return np.asarray(ARIMA(train, order=(1, 0, 1), trend="c").fit().forecast(steps))

models = {
    "last_value": last_value,
    "hist_mean": hist_mean,
    "arima011": arima011,
    "arma11": arma11,
}

horizons = [2, 5, 10, 15]
start = 15
rows = []
for h in horizons:
    errs = {name: [] for name in models}
    for t in range(start, m - h + 1):
        train = y[:t]
        actual = y[t:t + h]
        for name, fn in models.items():
            try:
                p = fn(train, h)
            except Exception:
                continue
            errs[name].append(np.mean(np.abs(actual - p)))
    row = {"horizon_min": h, "origins": len(errs["last_value"])}
    for name in models:
        row[name] = round(float(np.mean(errs[name])), 3)
    rows.append(row)

print(pd.DataFrame(rows).to_string(index=False))