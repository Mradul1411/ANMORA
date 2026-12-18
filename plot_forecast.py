import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from statsmodels.tsa.arima.model import ARIMA

df = pd.read_csv("counts_clean.csv")
series = df["density"].values
split = int(len(series) * 0.8)

res = ARIMA(series[:split], order=(0, 1, 1)).fit()
res_full = res.append(series[split:], refit=False)
pred = res_full.get_prediction(start=split, end=len(series) - 1).predicted_mean

t = df["time_sec"].values / 60

plt.figure(figsize=(12, 4))
plt.plot(t[split:], series[split:], label="Actual")
plt.plot(t[split:], np.asarray(pred), linestyle="--", label="ARIMA forecast")
plt.xlabel("time (min)")
plt.ylabel("density")
plt.legend()
plt.tight_layout()
plt.savefig("forecast_plot.png")