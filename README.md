# Realtime Medical Scale Assessment

XiaoNan Nurse is a WeChat Mini Program plus Python backend for elderly nutrition risk assessment. It supports voice dialogue mode and manual choice mode.

## Structure

```text
backend/   Python FastAPI service, Doubao Realtime wrapper, Ark report generation
frontend/  WeChat Mini Program client
```

## Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python server.py
```

Configure `backend/.env` with your Doubao Realtime and Ark credentials before running.

## Frontend

Open `frontend/` in WeChat Developer Tools, then update `YOUR_PC_IP` in:

```text
frontend/miniprogram/pages/index/index.js
```

Use the LAN IP of the machine running the backend.

## Notes

This repository intentionally excludes API keys, generated logs, virtual environments, IDE files, and private WeChat developer configuration.

