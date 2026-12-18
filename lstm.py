import pandas as pd
import numpy as np
import torch
import torch.nn as nn

torch.manual_seed(42)
np.random.seed(42)

df = pd.read_csv("counts_clean.csv")
series = df["density"].values.astype(np.float32)

split = int(len(series) * 0.8)
mean = series[:split].mean()
std = series[:split].std()
scaled = (series - mean) / std

window = 6

def make_windows(arr, window):
    X, y = [], []
    for i in range(window, len(arr)):
        X.append(arr[i - window:i])
        y.append(arr[i])
    return np.array(X), np.array(y)

X_all, y_all = make_windows(scaled, window)
n_train = split - window

X_train = torch.tensor(X_all[:n_train]).unsqueeze(-1)
y_train = torch.tensor(y_all[:n_train])
X_test = torch.tensor(X_all[n_train:]).unsqueeze(-1)
y_test = series[split:]

class Net(nn.Module):
    def __init__(self, hidden=16):
        super().__init__()
        self.lstm = nn.LSTM(input_size=1, hidden_size=hidden, batch_first=True)
        self.fc = nn.Linear(hidden, 1)

    def forward(self, x):
        out, _ = self.lstm(x)
        return self.fc(out[:, -1, :]).squeeze(-1)

model = Net()
loss_fn = nn.MSELoss()
optimizer = torch.optim.Adam(model.parameters(), lr=0.01)
epochs = 150

for epoch in range(epochs):
    model.train()
    optimizer.zero_grad()
    pred = model(X_train)
    loss = loss_fn(pred, y_train)
    loss.backward()
    optimizer.step()
    if epoch % 20 == 0:
        print(epoch, loss.item())

model.eval()
with torch.no_grad():
    pred_scaled = model(X_test).numpy()

pred = pred_scaled * std + mean

def mae(y, p):
    return np.mean(np.abs(y - p))

def rmse(y, p):
    return np.sqrt(np.mean((y - p) ** 2))

def mape(y, p):
    mask = y != 0
    return np.mean(np.abs((y[mask] - p[mask]) / y[mask])) * 100

print("lstm  MAE:", mae(y_test, pred), "RMSE:", rmse(y_test, pred), "MAPE:", mape(y_test, pred))