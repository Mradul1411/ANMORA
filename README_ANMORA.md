# Anmora: Traffic and Crowd Density Predictor

Video goes in (recorded, uploaded, or a live camera), vehicle and people counts come out, then a density level (Low / Medium / High / Critical) and a forecast several minutes ahead, shown on a React dashboard.

## Pipeline

Video or camera -> YOLOv8n (detect) -> ByteTrack (track IDs) -> counts per interval -> percentile density states -> multi-step forecast (best of 4 models by backtest) -> FastAPI + WebSocket -> React dashboard

## What was built

- Detection and tracking with YOLOv8n and ByteTrack (pre-trained weights, no extra training)
- 34 minute road video processed into 204 intervals of 10 seconds, used for the model comparison
- Density states from the 25th, 75th and 90th percentiles
- Short-horizon (one interval ahead) comparison: persistence, moving average, ARIMA, LSTM
- Multi-step forecast for any video length: horizons of 2, 5, 15, 30 and 60 minutes, allowed only when the history is at least as long as the horizon, with an 80 percent uncertainty band
- Forecast model chosen by a backtest on the most recent part of the history (last value, historical mean, ARIMA(0,1,1), ARMA(1,1))
- FastAPI backend: REST, WebSocket replay, video upload and processing, live camera (webcam or RTSP) processing
- React dashboard with forecast chart, density badges, alerts, horizon selector, source selector, upload and live camera panel

## Results (one interval ahead, 10 s, test set = last 20 percent)

| Model | MAE | RMSE |
|---|---|---|
| ARIMA (0,1,1) | 0.909 | 1.115 |
| Persistence | 0.912 | 1.134 |
| Moving average (k=3) | 0.983 | 1.267 |
| LSTM | 1.012 | 1.223 |
| ARIMA (2,0,2) | 1.192 | 1.551 |

ARIMA and persistence are almost equal. The data is smooth and the training set is small (about 160 points), so LSTM did not beat the simple models. Error for longer horizons: run horizon_eval.py.

## Run

1. `pip install -r requirements.txt`, and `npm install` inside Frontend
2. Backend: `cd Backend` then `uvicorn main:app`
3. Frontend: `cd Frontend` then `npm run dev`
4. Open the link Vite prints, choose a source, pick a forecast horizon, press Start monitoring

## Limitations

- A forecast can only be as long as the history: a 60 minute forecast needs 60 minutes of history, and a horizon longer than half the history is marked low confidence
- A 34 minute video cannot be used to evaluate 30 or 60 minute forecasts (not enough data for a test set)
- No time-of-day features, Prophet, or region-of-interest masking
- Detection and tracking were not evaluated with ground truth labels (no mAP, HOTA or ID switch numbers of our own)
- Live camera mode was tested with a video file as the stream, not with a real RTSP camera
- Processing runs on CPU, so uploading a long video takes about as long as the video itself
- Video source: add channel name and link here