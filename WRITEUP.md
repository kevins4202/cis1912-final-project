# Project Writeup — Hay or Neigh

- **Hosted App (AWS):** http://hay-or-neigh-ksong37-alb-472612944.us-east-1.elb.amazonaws.com
- **GitHub Repository:** https://github.com/kevins4202/cis1912-final-project

**Hay or Neigh** is a simple dating app for horses built with FastAPI, SQLite, and plain HTML/CSS/JS. Users can create an account with a profile photo, swipe "Hay" or "Neigh" on real horses and other signed-up users, and get randomized matches. Below are the five DevOps topics I implemented across **Reproducibility**, **Portability**, and **Observability**.

---

### 1. Dockerfile (`Dockerfile`)

My multi-stage `Dockerfile` (instead of installing everything directly on a host or using Buildpacks) supports **Portability** and **Reproducibility** by bundling Python 3.12, pinned dependencies, the app code, and the horse photos into one container image that runs as a non-root user with a `/health` check. Without a Dockerfile, anyone running or deploying the app would have to manually install the right Python version and dependencies on their machine or server. That leads to classic "works on my machine" issues and environment drift. For instance, trying to install dependencies directly on my laptop running Python 3.15 failed right away because `pydantic-core` didn't have pre-built wheels for 3.15, whereas the Docker image builds and runs the same way locally and on AWS.

### 2. Terraform (`terraform/`)

Terraform (instead of AWS CDK, Pulumi, or CloudFormation) supports **Reproducibility** and **Portability** by defining all of the AWS infrastructure in code: the ECR repo, CloudWatch log group, private S3 data bucket, least-privilege IAM task role, security groups, Application Load Balancer, and ECS Fargate service. Without Infrastructure as Code, I would have to click through multiple AWS Console pages by hand, configure networking and security group rules manually, and copy-paste ARNs between services. Doing that by hand isn't version-controlled or repeatable, drifts whenever someone changes a setting in the console, makes tearing down or recreating the setup error-prone, and makes it easy to accidentally leave billable AWS resources running.

### 3. ECS Fargate (`terraform/main.tf`)

Amazon ECS Fargate (instead of EKS, AWS Lambda, or raw EC2 instances) supports **Portability** by running the Docker container on AWS without having to manage any servers, backed by a private S3 bucket so user accounts and uploaded profile photos survive container restarts and redeploys, and sitting behind a load balancer that keeps a stable public URL and checks `/health`. Without ECS Fargate, I would have to spin up and SSH into EC2 virtual machines, keep the OS patched, set up something like `systemd` to keep the server alive, restart it manually when it crashes, and deal with downtime during updates. That adds a lot of manual server maintenance and ties the app to a hand-configured VM.

### 4. Centralized Logging with CloudWatch Logs (`app/main.py`, `terraform/main.tf`)

Centralized logging with AWS CloudWatch Logs (instead of Datadog or a self-hosted ELK stack) supports **Observability** by automatically sending structured JSON logs (`startup`, `user_registered`, `user_login`, `swipe`, and `http_request` with status codes and response times) from the container straight to `/ecs/hay-or-neigh-ksong37`. Without centralized logging, logs written inside an ephemeral Fargate container disappear the moment the container crashes or gets replaced in a deploy, or you'd have to SSH into individual servers to grep through log files. That makes debugging production bugs or figuring out why a request failed after a restart really difficult.

### 5. CI/CD Pipeline with GitHub Actions (`.github/workflows/ci-cd.yml`)

GitHub Actions (instead of GitLab CI, Jenkins, or AWS CodePipeline) supports **Reproducibility** by automatically running `pytest` on every push and pull request, then building the `linux/amd64` Docker image, pushing it to ECR, and deploying the new revision to ECS Fargate. Without CI/CD, I would have to remember to run tests locally, cross-build an x86 image from my ARM laptop, log into ECR, push the image, and update the ECS service manually every time I changed something. Manual deploys make it way too easy to forget tests, push the wrong CPU architecture, mix up image tags, or ship a broken build to production.
