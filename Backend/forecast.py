import os
import pandas as pd
import numpy as np
from statsmodels.tsa.arima.model import ARIMA

path = "counts_clean.csv" if os.path.exists("counts_clean.csv") else "../counts_clean.csv"
df = pd.read_csv(path)
series = df["density"].values
split = int(len(series) * 0.8)

res = ARIMA(series[:split], order=(0, 1, 1)).fit()
res_full = res.append(series[split:], refit=False)
pred = res_full.get_prediction(start=1, end=len(series)).predicted_mean

df["forecast_next"] = np.round(np.asarray(pred), 2)

p25 = df["density"].quantile(0.25)
p75 = df["density"].quantile(0.75)
p90 = df["density"].quantile(0.90)

def get_state(x):
    if x < p25:
        return "Low"
    elif x < p75:
        return "Medium"
    elif x < p90:
        return "High"
    else:
        return "Critical"

df["state"] = df["density"].apply(get_state)
df["density"] = df["density"].round(2)
df = df.fillna(0)
df.to_csv("dashboard_data.csv", index=False)

print(df.head())
print(len(df))