import pandas as pd
import numpy as np
from statsmodels.tsa.arima.model import ARIMA

df = pd.read_csv("counts_clean.csv")
series = df["density"].values

split = int(len(series) * 0.8)
train = series[:split]
test = series[split:]

def mae(y, p):
    return np.mean(np.abs(y - p))

def rmse(y, p):
    return np.sqrt(np.mean((y - p) ** 2))

def mape(y, p):
    mask = y != 0
    return np.mean(np.abs((y[mask] - p[mask]) / y[mask])) * 100

best = None
for p in [0, 1, 2]:
    for d in [1]:
        for q in [0, 1, 2]:
            try:
                res = ARIMA(train, order=(p, d, q)).fit()
            except Exception:
                continue
            if best is None or res.aic < best[0]:
                best = (res.aic, (p, d, q), res)

print("best order:", best[1], "AIC:", best[0])

res = best[2]
res_full = res.append(test, refit=False)
pred = res_full.get_prediction(start=split, end=len(series) - 1).predicted_mean

print("arima  MAE:", mae(test, pred), "RMSE:", rmse(test, pred), "MAPE:", mape(test, np.asarray(pred)))