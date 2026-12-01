# CIS 1912 Final Project Writeup — Hay or Neigh

- **Live Hosted App:** http://hay-or-neigh-ksong37-alb-472612944.us-east-1.elb.amazonaws.com *(quick login: `@demo` / `hay12345`, or create a new account)*
- **GitHub Repository:** https://github.com/kevins4202/cis1912-final-project

## Overview

**Hay or Neigh** is a small equine matching web app (FastAPI backend, HTML/JS frontend, user accounts with salted password hashing and session cookies, and 12 real horse profiles with bundled photographs). Below are the **5 distinct DevOps topics** we implemented to satisfy **Reproducibility, Portability, and Observability**.

---

### 1. Dockerfile (`Dockerfile`)
- **Pillars:** **Portability** and **Reproducibility**
- **Alternative:** Installing Python and pip packages directly on a host OS or using Cloud Native Buildpacks.
- **Without This Approach:** Every developer and production host would have to manually install Python 3.12, compile native dependencies, and configure paths by hand. In practice, we hit this exact failure locally because our laptop ran Python 3.15 while `pydantic-core` lacked wheels for 3.15. Without a multi-stage `Dockerfile` pinning the runtime, dependencies, and bundled horse photos into a single immutable image, "works on my machine" bugs and macOS-vs-Linux environment drift break deployments.

### 2. Terraform — Infrastructure as Code (`terraform/`)
- **Pillars:** **Reproducibility** and **Portability**
- **Alternative:** AWS CDK, Pulumi, CloudFormation, or manually clicking through the AWS Console ("ClickOps").
- **Without This Approach:** Provisioning the ECR repository, CloudWatch log group, security groups, load balancer, and ECS Fargate service would require dozens of manual console clicks and hand-copied ARNs. Manual setup cannot be version-controlled or peer-reviewed, drifts over time as people tweak settings in the UI, makes recreating or renaming the stack error-prone, and commonly leaves orphaned billable resources behind during teardown.

### 3. ECS Fargate (`terraform/main.tf`)
- **Pillars:** **Portability**
- **Alternative:** Amazon EKS (Kubernetes), self-managed EC2 instances, or AWS Lambda.
- **Without This Approach:** Running the app directly on an EC2 virtual machine means managing OS patches, SSH access, systemd daemons, manual restarts when processes crash, and downtime during updates. ECS Fargate runs the exact same Docker image serverlessly without managing any underlying servers, while a front-end load balancer provides a stable public URL and `/health` checks across container restarts and redeploys.

### 4. CI/CD Pipeline — GitHub Actions (`.github/workflows/ci-cd.yml`)
- **Pillars:** **Reproducibility**
- **Alternative:** GitLab CI, Jenkins, AWS CodePipeline, or manually running tests and `docker push` from a laptop.
- **Without This Approach:** Deploying a change would require remembering to run `pytest` locally, cross-building a `linux/amd64` container image on an ARM laptop, authenticating to ECR, pushing the image, and updating the ECS task definition by hand. Manual deploys invite skipped tests, architecture mismatches, inconsistent tags, and broken production releases whenever a step is forgotten.

### 5. Centralized Logging — CloudWatch Logs (`app/main.py`, `terraform/main.tf`)
- **Pillars:** **Observability**
- **Alternative:** Datadog, ELK/OpenSearch, or SSHing into servers to read local log files.
- **Without This Approach:** Fargate containers are ephemeral—when a container crashes, scales, or redeploys, any logs written to local disk vanish immediately. Without shipping structured JSON logs (`startup`, `user_login`, `user_registered`, `swipe`, `http_request` with latency and status codes) centrally to CloudWatch Logs (`/ecs/hay-or-neigh-ksong37`), debugging production errors, inspecting user traffic, or auditing failures after a container restart would be nearly impossible.
