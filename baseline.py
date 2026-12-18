import pandas as pd
import numpy as np

df = pd.read_csv("counts_clean.csv")
series = df["density"].values

split = int(len(series) * 0.8)
train = series[:split]
test = series[split:]

k = 3
pred_persist = series[split - 1:-1]
pred_ma = np.array([series[t - k:t].mean() for t in range(split, len(series))])

def mae(y, p):
    return np.mean(np.abs(y - p))

def rmse(y, p):
    return np.sqrt(np.mean((y - p) ** 2))

def mape(y, p):
    mask = y != 0
    return np.mean(np.abs((y[mask] - p[mask]) / y[mask])) * 100

print("persistence  MAE:", mae(test, pred_persist), "RMSE:", rmse(test, pred_persist), "MAPE:", mape(test, pred_persist))
print("moving avg   MAE:", mae(test, pred_ma), "RMSE:", rmse(test, pred_ma), "MAPE:", mape(test, pred_ma))