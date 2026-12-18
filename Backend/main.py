import asyncio
import math
import os
import threading
import time
import warnings
from collections import Counter
from datetime import datetime
from urllib.parse import unquote

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Request, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from statsmodels.tsa.arima.model import ARIMA

warnings.filterwarnings("ignore")

app = FastAPI(title="Traffic Density API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
UPLOAD_DIR = os.path.join(ROOT, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

CLASSES = [0, 2, 3, 5, 7]
HORIZONS = [2, 5, 15, 30, 60]
LIVE_NAME = "Live camera"
LEVEL = {"Low": "Low", "Medium": "Moderate", "High": "High", "Critical": "Critical"}

SOURCES = {}
JOB = {"status": "idle", "progress": 0, "message": "", "name": ""}
LIVE = {"running": False, "stop": False, "rows_v": [], "rows_p": [], "error": "", "started": 0.0, "bin": 10}


def find_file(name):
    for folder in (BASE, ROOT):
        path = os.path.join(folder, name)
        if os.path.exists(path):
            return path
    return None


def clock(sec):
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def thresholds(values):
    v = np.asarray(values, dtype=float)
    if len(v) < 4:
        return None
    p25, p75, p90 = np.quantile(v, [0.25, 0.75, 0.9]).tolist()
    return p25, p75, p90


def state_of(x, th):
    if th is None:
        return "Low"
    p25, p75, p90 = th
    if p90 <= p25:
        return "Low"
    if x < p25:
        return "Low"
    if x < p75:
        return "Medium"
    if x < p90:
        return "High"
    return "Critical"


def fc_naive(y, steps):
    s1 = float(np.std(np.diff(y))) if len(y) > 2 else 0.0
    h = np.arange(1, steps + 1)
    return np.full(steps, float(y[-1])), s1 * np.sqrt(h)


def fc_mean(y, steps):
    return np.full(steps, float(np.mean(y))), np.full(steps, float(np.std(y)))


def fc_arima(order, trend):
    def run(y, steps):
        res = ARIMA(y, order=order, trend=trend).fit()
        f = res.get_forecast(steps)
        return np.asarray(f.predicted_mean), np.asarray(f.se_mean)
    return run


MODELS = {
    "Last value": fc_naive,
    "Historical mean": fc_mean,
    "ARIMA(0,1,1)": fc_arima((0, 1, 1), "n"),
    "ARMA(1,1) mean-reverting": fc_arima((1, 0, 1), "c"),
}


def group_series(vals, times, b):
    n = len(vals)
    span = n * b
    if span >= 1200:
        target = 60
    elif span >= 300:
        target = 30
    else:
        target = 10
    group = max(1, int(round(target / b)))
    m = n // group
    if m < 6:
        return None
    use = np.asarray(vals[n - m * group:], dtype=float)
    y = use.reshape(m, group).mean(axis=1)
    return y, group * b, int(times[-1])


def forecast_future(y, steps):
    m = len(y)
    n_test = max(3, min(steps, int(m * 0.3)))
    scores = {}
    if m - n_test >= 6:
        train, test = y[: m - n_test], y[m - n_test:]
        for name, fn in MODELS.items():
            try:
                mean, _ = fn(train, n_test)
                if np.all(np.isfinite(mean)):
                    scores[name] = float(np.mean(np.abs(test - mean)))
            except Exception:
                continue

    mean, sd, chosen = None, None, None
    for name in sorted(scores, key=scores.get):
        try:
            mean, sd = MODELS[name](y, steps)
            if np.all(np.isfinite(mean)) and np.all(np.isfinite(sd)):
                chosen = name
                break
        except Exception:
            continue
    if chosen is None:
        mean, sd = fc_naive(y, steps)
        chosen = "Last value"

    mean = np.clip(np.asarray(mean, dtype=float), 0, None)
    sd = np.asarray(sd, dtype=float)
    lo = np.clip(mean - 1.28 * sd, 0, None)
    hi = mean + 1.28 * sd
    return {"mean": mean, "lo": lo, "hi": hi, "model": chosen, "scores": scores, "n_test": n_test}


def build_future(times, vals, b, horizon_min, th):
    n = len(vals)
    span_min = n * b / 60
    out = {
        "future": None,
        "note": "",
        "horizons": [{"minutes": h, "allowed": h <= span_min} for h in HORIZONS],
    }
    if horizon_min not in HORIZONS:
        horizon_min = 15
    if horizon_min > span_min:
        out["note"] = f"Need at least {horizon_min} min of history to forecast {horizon_min} min ahead (current history: {span_min:.1f} min)."
        return out
    g = group_series(vals, times, b)
    if g is None:
        out["note"] = "Not enough data points yet for a forecast."
        return out
    y, fb, t_last = g
    steps = int(math.ceil(horizon_min * 60 / fb))
    res = forecast_future(y, steps)

    points = []
    for k in range(steps):
        t = t_last + (k + 1) * fb
        points.append({
            "t": int(t),
            "time": clock(t),
            "forecast": round(float(res["mean"][k]), 2),
            "lo": round(float(res["lo"][k]), 2),
            "hi": round(float(res["hi"][k]), 2),
        })
    end = points[-1]
    peak = max(points, key=lambda p: p["forecast"])
    out["future"] = {
        "horizon_min": horizon_min,
        "step_sec": int(fb),
        "model": res["model"],
        "confidence": "low" if horizon_min > 0.5 * span_min else "ok",
        "history_min": round(span_min, 1),
        "backtest_min": round(res["n_test"] * fb / 60, 1),
        "backtest_mae": {k: round(v, 3) for k, v in res["scores"].items()},
        "end_value": end["forecast"],
        "end_state": state_of(end["forecast"], th),
        "peak_value": peak["forecast"],
        "peak_state": state_of(peak["forecast"], th),
        "peak_time": peak["time"],
        "points": points,
    }
    return out


def level_block(hist, th, fut, horizon_min, label=None, unit=None):
    row = hist.iloc[-1]
    prev = hist.iloc[-2] if len(hist) > 1 else row
    change = 0.0
    if float(prev["density"]) > 0:
        change = (float(row["density"]) - float(prev["density"])) / float(prev["density"]) * 100
    block = {
        "count": round(float(row["density"]), 1),
        "level": LEVEL[state_of(float(row["density"]), th)],
        "change_pct": round(change, 1),
        "forecast_count": None,
        "forecast_level": None,
        "forecast_horizon_minutes": horizon_min,
    }
    if fut:
        block["forecast_count"] = fut["end_value"]
        block["forecast_level"] = LEVEL[fut["end_state"]]
    if label:
        block["label"] = label
        block["unit"] = unit
    return block


def make_alerts(hist, th, fut):
    alerts = []
    if fut and fut["peak_state"] in ("High", "Critical"):
        alerts.append({
            "id": -2,
            "type": "traffic",
            "level": LEVEL[fut["peak_state"]],
            "message": f"Forecast: {fut['peak_state']} level expected around {fut['peak_time']} (within the next {fut['horizon_min']} min).",
            "time": clock(hist.iloc[-1]["time_sec"]),
        })
    count = 0
    tail = hist.iloc[-300:]
    for k in range(len(tail) - 1, -1, -1):
        r = tail.iloc[k]
        st = state_of(float(r["density"]), th)
        if st in ("High", "Critical"):
            alerts.append({
                "id": int(r["time_sec"]),
                "type": "traffic",
                "level": LEVEL[st],
                "message": f"Density reached {float(r['density']):.1f} ({st} level).",
                "time": clock(r["time_sec"]),
            })
            count += 1
        if count == 3:
            break
    alerts.append({
        "id": -1,
        "type": "system",
        "level": "Info",
        "message": "Forecast is recalculated from all history seen so far.",
        "time": clock(hist.iloc[-1]["time_sec"]),
    })
    return alerts


def make_view(name, hist_v, hist_p, b, horizon, label, unit, th_v=None, th_p=None, kind="recorded"):
    th_v = th_v or thresholds(hist_v["density"].values)
    times = hist_v["time_sec"].astype(int).tolist()
    fv = build_future(times, hist_v["density"].values, b, horizon, th_v)

    series = [{"time": clock(t), "t": t, "traffic": round(float(d), 2)} for t, d in zip(times, hist_v["density"].tolist())]

    if hist_p is not None:
        th_p = th_p or thresholds(hist_p["density"].values)
        fp = build_future(times, hist_p["density"].values, b, horizon, th_p)
        crowd = level_block(hist_p, th_p, fp["future"], horizon)
        for item, d in zip(series, hist_p["density"].tolist()):
            item["crowd"] = round(float(d), 2)
    else:
        crowd = {"count": None, "level": "No data", "change_pct": 0, "forecast_count": None, "forecast_level": None, "forecast_horizon_minutes": horizon}

    return {
        "source_name": name,
        "source_status": "connected",
        "kind": kind,
        "last_updated": datetime.now().isoformat(),
        "bin_seconds": b,
        "history_minutes": round(len(times) * b / 60, 1),
        "traffic": level_block(hist_v, th_v, fv["future"], horizon, label, unit),
        "crowd": crowd,
        "series": series,
        "future": fv["future"],
        "note": fv["note"],
        "horizons": fv["horizons"],
        "alerts": make_alerts(hist_v, th_v, fv["future"]),
    }


def register(name, df_v, df_p, b, label, unit):
    df_v = df_v[["time_sec", "density", "flow"]].reset_index(drop=True)
    if df_p is not None:
        df_p = df_p[["time_sec", "density", "flow"]].reset_index(drop=True)
    SOURCES[name] = {
        "df": df_v,
        "crowd": df_p,
        "bin": b,
        "label": label,
        "unit": unit,
        "th_v": thresholds(df_v["density"].values),
        "th_p": thresholds(df_p["density"].values) if df_p is not None else None,
    }


def load_defaults():
    items = [
        ("Road traffic video (34 min)", "counts_clean.csv", False, 10, "Vehicles in view", "vehicles"),
        ("Short test clip (2.5 min)", "counts.csv", True, 2, "Objects in view", "objects"),
    ]
    for name, fname, drop_last, b, label, unit in items:
        path = find_file(fname)
        if not path:
            continue
        raw = pd.read_csv(path)
        if drop_last and len(raw) > 5:
            raw = raw.iloc[:-1]
        register(name, raw, None, b, label, unit)


def pick_source(name):
    if not SOURCES:
        raise HTTPException(status_code=503, detail="No data files found")
    if name in SOURCES:
        return name
    return next(iter(SOURCES))


def build(name, i, horizon):
    src = SOURCES[name]
    n = len(src["df"])
    i = min(max(i, 0), n - 1)
    hist_v = src["df"].iloc[: i + 1]
    hist_p = src["crowd"].iloc[: i + 1] if src["crowd"] is not None else None
    return make_view(name, hist_v, hist_p, src["bin"], horizon, src["label"], src["unit"], src["th_v"], src["th_p"])


def build_live(horizon):
    rows_v = list(LIVE["rows_v"])
    rows_p = list(LIVE["rows_p"])
    if not rows_v:
        return {
            "source_name": LIVE_NAME,
            "source_status": "connected",
            "kind": "live",
            "last_updated": datetime.now().isoformat(),
            "bin_seconds": LIVE["bin"],
            "history_minutes": 0,
            "traffic": {"count": None, "level": "No data", "change_pct": 0, "forecast_count": None, "forecast_level": None, "forecast_horizon_minutes": horizon, "label": "Vehicles in view", "unit": "vehicles"},
            "crowd": {"count": None, "level": "No data", "change_pct": 0, "forecast_count": None, "forecast_level": None, "forecast_horizon_minutes": horizon},
            "series": [],
            "future": None,
            "note": LIVE["error"] or "Camera connected. Waiting for the first interval...",
            "horizons": [{"minutes": h, "allowed": False} for h in HORIZONS],
            "alerts": [{"id": -1, "type": "system", "level": "Info", "message": "Live camera started.", "time": "00:00"}],
        }
    hist_v = pd.DataFrame(rows_v)
    hist_p = pd.DataFrame(rows_p)
    has_people = float(hist_p["density"].max()) > 0
    return make_view(LIVE_NAME, hist_v, hist_p if has_people else None, LIVE["bin"], horizon, "Vehicles in view", "vehicles", kind="live")


def process_video(path, display_name):
    try:
        import cv2
        from ultralytics import YOLO

        JOB.update(status="processing", progress=0, message="Reading video")
        cap = cv2.VideoCapture(path)
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        total = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
        cap.release()
        if total <= 0:
            raise ValueError("Could not read this video file")

        duration = total / fps
        bin_seconds = 2 if duration <= 300 else 10
        stride = max(1, round(fps / 5))
        processed_fps = fps / stride

        model = YOLO(find_file("yolov8n.pt") or "yolov8n.pt")
        results = model.track(
            source=path,
            tracker="bytetrack.yaml",
            classes=CLASSES,
            vid_stride=stride,
            stream=True,
            verbose=False,
        )

        bins = {}
        id_frames = Counter()
        n = 0
        for r in results:
            b = int((n / processed_fps) // bin_seconds)
            d = bins.setdefault(b, {"v": [], "p": [], "v_ids": set(), "p_ids": set()})
            clss = r.boxes.cls.int().tolist() if len(r.boxes) else []
            people = sum(1 for c in clss if c == 0)
            d["p"].append(people)
            d["v"].append(len(clss) - people)
            if r.boxes.id is not None:
                for tid, c in zip(r.boxes.id.int().tolist(), clss):
                    id_frames[tid] += 1
                    d["p_ids" if c == 0 else "v_ids"].add(tid)
            n += 1
            if n % 10 == 0:
                JOB["progress"] = min(95, int(n * stride / total * 100))
                JOB["message"] = "Detecting and tracking"

        stable = {i for i, c in id_frames.items() if c >= 3}
        rows_v, rows_p = [], []
        for b, d in sorted(bins.items()):
            rows_v.append({"time_sec": b * bin_seconds, "density": sum(d["v"]) / len(d["v"]), "flow": len(d["v_ids"] & stable)})
            rows_p.append({"time_sec": b * bin_seconds, "density": sum(d["p"]) / len(d["p"]), "flow": len(d["p_ids"] & stable)})
        rows_v, rows_p = rows_v[:-1], rows_p[:-1]
        if len(rows_v) < 12:
            raise ValueError("Video is too short. Use at least 30 seconds.")

        df_v = pd.DataFrame(rows_v)
        df_p = pd.DataFrame(rows_p)
        has_people = float(df_p["density"].max()) > 0
        has_vehicles = float(df_v["density"].max()) > 0
        register(
            display_name,
            df_v,
            df_p if has_people else None,
            bin_seconds,
            "Vehicles in view" if has_vehicles else "Objects in view",
            "vehicles" if has_vehicles else "objects",
        )
        JOB.update(status="done", progress=100, message="Ready", name=display_name)
    except Exception as e:
        JOB.update(status="error", message=str(e))


def live_worker(source, bin_seconds):
    try:
        from ultralytics import YOLO

        model = YOLO(find_file("yolov8n.pt") or "yolov8n.pt")
        src = int(source) if str(source).isdigit() else source
        results = model.track(
            source=src,
            tracker="bytetrack.yaml",
            classes=CLASSES,
            stream=True,
            verbose=False,
        )

        t0 = time.time()
        cur = 0
        cur_v, cur_p = [], []
        v_ids, p_ids = set(), set()
        id_frames = Counter()

        def finalize(index):
            if not cur_v:
                return
            stable = {i for i, c in id_frames.items() if c >= 3}
            LIVE["rows_v"].append({"time_sec": index * bin_seconds, "density": sum(cur_v) / len(cur_v), "flow": len(v_ids & stable)})
            LIVE["rows_p"].append({"time_sec": index * bin_seconds, "density": sum(cur_p) / len(cur_p), "flow": len(p_ids & stable)})

        for r in results:
            if LIVE["stop"]:
                break
            b = int((time.time() - t0) // bin_seconds)
            if b > cur:
                finalize(cur)
                cur = b
                cur_v, cur_p = [], []
                v_ids, p_ids = set(), set()
            clss = r.boxes.cls.int().tolist() if len(r.boxes) else []
            people = sum(1 for c in clss if c == 0)
            cur_p.append(people)
            cur_v.append(len(clss) - people)
            if r.boxes.id is not None:
                for tid, c in zip(r.boxes.id.int().tolist(), clss):
                    id_frames[tid] += 1
                    (p_ids if c == 0 else v_ids).add(tid)
    except Exception as e:
        LIVE["error"] = f"Live camera error: {e}"
    finally:
        LIVE["running"] = False


load_defaults()


@app.get("/api/sources")
def get_sources():
    names = list(SOURCES)
    if LIVE["running"] or LIVE["rows_v"]:
        names.append(LIVE_NAME)
    return {"sources": names, "default": next(iter(SOURCES), ""), "horizons": HORIZONS}


@app.get("/api/dashboard")
def dashboard(source: str = "", horizon: int = 15):
    if source == LIVE_NAME:
        return build_live(horizon)
    name = pick_source(source)
    return build(name, len(SOURCES[name]["df"]) - 1, horizon)


@app.post("/api/monitoring/start")
def start():
    return {"status": "started"}


@app.websocket("/ws/live")
async def live(ws: WebSocket, source: str = "", horizon: int = 15):
    await ws.accept()
    opts = {"horizon": horizon}

    async def reader():
        try:
            while True:
                msg = await ws.receive_json()
                h = int(msg.get("horizon", opts["horizon"]))
                if h in HORIZONS:
                    opts["horizon"] = h
        except Exception:
            pass

    task = asyncio.create_task(reader())
    try:
        if source == LIVE_NAME:
            while True:
                await ws.send_json(await asyncio.to_thread(build_live, opts["horizon"]))
                if not LIVE["running"]:
                    break
                await asyncio.sleep(1)
        else:
            name = pick_source(source)
            for i in range(len(SOURCES[name]["df"])):
                await ws.send_json(await asyncio.to_thread(build, name, i, opts["horizon"]))
                await asyncio.sleep(1)
    except Exception:
        pass
    finally:
        task.cancel()


@app.post("/api/upload")
async def upload(request: Request):
    if JOB["status"] == "processing":
        raise HTTPException(status_code=409, detail="Another video is still being processed")
    filename = os.path.basename(unquote(request.headers.get("x-filename", "video.mp4"))) or "video.mp4"
    data = await request.body()
    if not data:
        raise HTTPException(status_code=400, detail="Empty upload")
    path = os.path.join(UPLOAD_DIR, f"{int(time.time())}_{filename}")
    with open(path, "wb") as f:
        f.write(data)
    name = f"Uploaded: {filename}"
    JOB.update(status="processing", progress=0, message="Starting", name=name)
    threading.Thread(target=process_video, args=(path, name), daemon=True).start()
    return {"status": "processing", "name": name}


@app.get("/api/upload/status")
def upload_status():
    return JOB


@app.post("/api/live/start")
async def live_start(request: Request):
    if LIVE["running"]:
        raise HTTPException(status_code=409, detail="Live camera is already running")
    data = await request.json()
    source = str(data.get("source", "")).strip()
    ok = source.isdigit() or source.lower().startswith(("rtsp://", "rtmp://", "http://", "https://"))
    if not ok:
        raise HTTPException(status_code=400, detail="Use a camera number like 0, or an rtsp:// or http:// stream URL")
    bin_seconds = int(data.get("bin_seconds", 10))
    LIVE.update(running=True, stop=False, rows_v=[], rows_p=[], error="", started=time.time(), bin=bin_seconds)
    threading.Thread(target=live_worker, args=(source, bin_seconds), daemon=True).start()
    return {"status": "started", "name": LIVE_NAME}


@app.post("/api/live/stop")
def live_stop():
    LIVE["stop"] = True
    return {"status": "stopping"}


@app.get("/api/live/status")
def live_status():
    return {
        "running": LIVE["running"],
        "intervals": len(LIVE["rows_v"]),
        "elapsed_sec": int(time.time() - LIVE["started"]) if LIVE["started"] else 0,
        "error": LIVE["error"],
    }