# Hay or Neigh

A lightweight equine matching web app with user accounts and real horse photographs, packaged with Docker.

## Run with Docker

```bash
docker build -t hay-or-neigh .
docker run -p 8000:8000 hay-or-neigh
```

Then open http://localhost:8000 (demo login: `@demo` / `hay12345`).

## Local Development

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pytest -v
.venv/bin/uvicorn app.main:app --reload --port 8000
```
