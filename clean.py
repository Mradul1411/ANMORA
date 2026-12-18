import pandas as pd

df = pd.read_csv("counts_long.csv")
print(df.tail(3))

df = df.iloc[:-1]
df.to_csv("counts_clean.csv", index=False)
print(len(df))