# Hay or Neigh (CIS 1912 Final Project)

A lightweight equine matching web app with user accounts, profile photo uploads, real horse photographs, and randomized swipe-back matching, hosted on AWS using 5 core DevOps practices.

- **Live App:** http://hay-or-neigh-ksong37-alb-472612944.us-east-1.elb.amazonaws.com
- **Project Writeup:** [WRITEUP.md](WRITEUP.md)

## DevOps Topics Implemented

1. **Dockerfile** (`Dockerfile`) — *Portability, Reproducibility*
2. **Terraform** (`terraform/`) — *Reproducibility, Portability*
3. **ECS Fargate** (`terraform/main.tf`) — *Portability*
4. **GitHub Actions CI/CD** (`.github/workflows/ci-cd.yml`) — *Reproducibility*
5. **Centralized Logging — CloudWatch Logs** (`app/main.py`, `terraform/main.tf`) — *Observability*

## Local Development

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pytest -v
.venv/bin/uvicorn app.main:app --reload --port 8000
```
