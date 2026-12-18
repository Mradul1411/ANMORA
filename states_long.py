import pandas as pd
import matplotlib.pyplot as plt

df = pd.read_csv("counts_clean.csv")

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
df.to_csv("counts_long_with_state.csv", index=False)

print(df["state"].value_counts())
print("p25:", p25, "p75:", p75, "p90:", p90)

plt.figure(figsize=(12, 4))
plt.plot(df["time_sec"] / 60, df["density"])
plt.axhline(p25, linestyle="--", label="p25")
plt.axhline(p75, linestyle="--", label="p75")
plt.axhline(p90, linestyle="--", label="p90")
plt.xlabel("time (min)")
plt.ylabel("density")
plt.legend()
plt.tight_layout()
plt.savefig("density_plot_long.png")