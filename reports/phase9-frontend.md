# Phase 9 — Frontend Dashboard

Date: 2026-08-16 · Status: COMPLETE

Dependency-free static dashboard at `/` served by FastAPI (`api/static/index.html`),
plain HTML/CSS/JS — no build step.

## Features

- Lat/lon + days-ahead inputs; one-click preset buttons for five real locations
  (Gaurikund, Kedarnath, Leh, Gulmarg, Manali).
- Card per target day: date (IST), model probability (%), risk band
  (LOW / ELEVATED WATCH / CLOUDBURST WARNING) with the validation-tuned threshold
  and human advice text.
- Model caveats always visible; source/model/elevation/generated-at metadata shown.
- On weather outage the UI shows the graceful-degradation banner — never fabricates a score.

## Verified

`/`, `/health`, `/forecast` all return 200 through the running uvicorn server;
live forecast for Gaurikund returned LOW probabilities for 2026-08-16 (mid-August, monsoon
subsiding — plausible, no event signal in the live data).
