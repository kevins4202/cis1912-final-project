# CIS 1912 Final Project Writeup — Hay or Neigh

- **Live App (AWS):** http://hay-or-neigh-ksong37-alb-472612944.us-east-1.elb.amazonaws.com
- **Repository:** https://github.com/kevins4202/cis1912-final-project (`main`: Dockerfile MVP; `complete`: full AWS + CI/CD stack)
- **CloudWatch Logs:** `/ecs/hay-or-neigh-ksong37` (`us-east-1`)

---

## System Overview: Stack, Data, Setup & Initialization

- **Application Stack:** Python 3.12 backend with **FastAPI**, **Uvicorn**, and **Pydantic** (`app/main.py`); zero-dependency HTML/CSS/JS frontend (`app/static/index.html`); embedded **SQLite** database (`app/db.py`); automated tests with **pytest** and **httpx** (`tests/test_app.py`).
- **Data & Schema:** Four relational tables — `users`, `sessions`, `horses` (unified member profiles), and `swipes`. Twelve real horse photographs sourced from Wikimedia Commons (`app/static/images/horses/`) are bundled in the image as default members (`is_default = 1`). When a user registers, their password is salted and hashed with PBKDF2-HMAC-SHA256 (120k iterations), their profile photo is resized client-side via `<canvas>` and saved to `/data/uploads/`, and a new member row (`is_default = 0`) is inserted so other users see them at the top of their swipe deck. Right-swipes (`Hay!`) randomly determine swipe-back matches (`55%` probability).
- **Initialization:** On container startup, FastAPI's `lifespan` hook runs idempotent SQL migrations (`schema_migrations`) and upserts the 12 default horses before accepting traffic (`GET /health` verifies DB readiness).
- **Setup & Delivery Flow:**
  1. **Local / MVP (`main`):** Build and run identically anywhere via `docker build` / `docker run` (or locally via Python 3.12 venv + `pytest`).
  2. **Cloud Provisioning (`complete`):** One-time `terraform init && terraform apply` creates the ECR repository, CloudWatch log group, least-privilege security groups, Application Load Balancer (for a stable public URL and `/health` checks), and ECS Fargate service.
  3. **Automated Releases:** Every push runs GitHub Actions (`pytest` → Docker build → ECR push → ECS Fargate rollout).

---

## DevOps Methodology (5 Topics Across All 3 Pillars)

Ordered by logical development progression (**Package → Provision → Host → Observe → Automate**):

### 1. Dockerfile (`Dockerfile`)
- **Pillars:** Portability, Reproducibility · **Alternative:** Native host installs or Cloud Native Buildpacks.
- **Methodology & Tradeoffs:** A two-stage `python:3.12-slim` Dockerfile installs pinned dependencies into `/opt/venv`, copies only the venv and `app/` into a clean runtime stage, runs as an unprivileged `appuser`, and embeds a `/health` probe. Without containerization, every laptop and server must manually match the exact Python version and native wheels (which failed locally on Python 3.15 due to `pydantic-core` ABI incompatibility), causing environment drift and "works on my machine" deployment failures.

### 2. Terraform — Infrastructure as Code (`terraform/`)
- **Pillars:** Reproducibility, Portability · **Alternative:** AWS CDK, Pulumi, CloudFormation, or manual AWS Console setup.
- **Methodology & Tradeoffs:** All AWS resources (ECR, CloudWatch log group, security groups, ALB, target group, ECS cluster/task/service) are declared in versioned HCL files. Without IaC, standing up or renaming the stack requires dozens of manual console clicks and hand-copied ARNs—introducing undocumented configuration drift, blocking code review, making re-creation error-prone, and leaving orphaned billable resources on teardown.

### 3. ECS Fargate (`terraform/main.tf`)
- **Pillars:** Portability · **Alternative:** Amazon EKS (Kubernetes), self-managed EC2 instances, or AWS Lambda.
- **Methodology & Tradeoffs:** ECS Fargate runs our container image serverlessly behind an ALB that maintains a stable URL and probes `/health` every 15s across restarts. Without a managed container orchestrator, hosting on raw EC2 instances requires manual OS patching, SSH management, process supervision, and service downtime during updates.

### 4. Centralized Logging — CloudWatch Logs (`app/main.py`, `terraform/main.tf`)
- **Pillars:** Observability · **Alternative:** Datadog, ELK/OpenSearch, or SSHing into hosts to read local log files.
- **Methodology & Tradeoffs:** The app writes unbuffered (`PYTHONUNBUFFERED=1`) structured JSON events (`startup`, `user_registered`, `user_login`, `swipe`, `http_request` with latency and status) to `stdout`, which ECS's `awslogs` driver ships to `/ecs/hay-or-neigh-ksong37` (14-day retention). Without centralized logging, logs written inside ephemeral Fargate containers disappear on crashes or redeploys, leaving no way to diagnose production errors or inspect traffic.

### 5. CI/CD Pipeline — GitHub Actions (`.github/workflows/ci-cd.yml`)
- **Pillars:** Reproducibility · **Alternative:** GitLab CI, Jenkins, AWS CodePipeline, or manual laptop deploys.
- **Methodology & Tradeoffs:** Every push automatically runs the `pytest` suite before building the `linux/amd64` Docker image, pushing SHA-tagged and `latest` images to ECR, and rolling out a new ECS task definition revision. Without CI/CD, releases depend on developers remembering to run tests, cross-compile for x86 from ARM laptops, tag images consistently, and update ECS manually—making regressions and broken deploys far more likely.
