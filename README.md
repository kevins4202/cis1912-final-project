# Hay or Neigh (CIS 1912 Final Project)

A lightweight equine matching web app with user accounts, profile photo uploads, real horse photography, and randomized swipe-back matching, packaged with Docker.

- **Live App:** http://hay-or-neigh-ksong37-alb-472612944.us-east-1.elb.amazonaws.com *(demo login: `@demo` / `hay12345`)*
- **Project Writeup:** [WRITEUP.md](WRITEUP.md)

## DevOps Topics Implemented

Then open http://localhost:8000 and create an account with your own profile picture.

## Local Development

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pytest -v
.venv/bin/uvicorn app.main:app --reload --port 8000
```
