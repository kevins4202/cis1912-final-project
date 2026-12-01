# Hay or Neigh

A lightweight equine matching web app with user accounts, profile photo uploads, real horse photography, and randomized swipe-back matching, packaged with Docker.

## Run with Docker

```bash
docker build -t hay-or-neigh .
docker run -p 8000:8000 hay-or-neigh
```

Then open http://localhost:8000 and create an account with your own profile picture.

## Local Development

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pytest -v
.venv/bin/uvicorn app.main:app --reload --port 8000
```
