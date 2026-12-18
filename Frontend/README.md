# Anmora — Traffic & Crowd Density Frontend

A clean React dashboard for the **road traffic** and **crowd density** parts of the project. It includes a light/dark theme toggle, current counts and levels, a 15-minute forecast slot, activity chart, camera/source selector, alerts, and a FastAPI connection indicator. The ML model is intentionally not included; the frontend expects your separate ML module to feed metrics through FastAPI.

## Run locally

Requirements: Node.js 18+ recommended.

```bash
npm install
cp .env.example .env
npm run dev
```

Open the local address printed by Vite. To make a production build:

```bash
npm run build
```

## FastAPI integration contract

Set `VITE_API_BASE_URL` in `.env` to the FastAPI origin, for example `http://127.0.0.1:8000`. Restart Vite after changing `.env`.

### `GET /api/dashboard`

The UI requests this endpoint on load and when **Refresh data** is clicked. Example response:

```json
{
  "source_name": "Main Road Camera 01",
  "source_status": "connected",
  "last_updated": "2026-10-27T10:30:00+05:30",
  "traffic": {
    "count": 128,
    "level": "Moderate",
    "change_pct": 8.2,
    "forecast_count": 146,
    "forecast_horizon_minutes": 15
  },
  "crowd": {
    "count": 64,
    "level": "Low",
    "change_pct": -3.4,
    "forecast_count": 72,
    "forecast_horizon_minutes": 15
  },
  "series": [
    { "time": "10:00", "traffic": 53, "crowd": 37 },
    { "time": "10:10", "traffic": 58, "crowd": 42 }
  ],
  "alerts": [
    { "id": 1, "type": "traffic", "level": "Moderate", "message": "Traffic volume is increasing.", "time": "10:28 AM" }
  ]
}
```

### `POST /api/monitoring/start`

The Start monitoring button sends:

```json
{ "source_name": "Main Road Camera 01" }
```

Return a 2xx response when the monitoring pipeline starts. Update this route or payload in `src/main.jsx` to match your existing API if needed.

### `WS /ws/live` (optional)

The frontend attempts a WebSocket connection after monitoring starts. Send JSON messages with the same shape as the dashboard response (partial updates are fine). If your backend uses another WebSocket path or schema, adjust the URL and `onmessage` handler in `src/main.jsx`.

## Important backend notes

- Configure FastAPI CORS to allow the Vite origin, usually `http://localhost:5173` during development.
- This UI uses sample values as a **demo fallback** when the API is unavailable; it marks the app as Demo mode so sample metrics are not mistaken for live model output.
- Map your existing model's output into `traffic`, `crowd`, and `series` in the API layer. The ML implementation can stay in its own file/module.
- Use `Low`, `Moderate`/`Medium`, `High`, or `Critical` for levels. Counts are displayed as counts; don't label them as physical density (e.g. people/m²) unless the camera/area is calibrated.
- The camera selector is a UI scaffold. Wire it to your backend's source registry or upload endpoint if you want it to change the actual video input.

## Project structure

```text
traffic-crowd-frontend/
├── index.html
├── package.json
├── .env.example
├── README.md
└── src/
    ├── main.jsx
    └── styles.css
```
