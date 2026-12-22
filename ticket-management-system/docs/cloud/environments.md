# Environments and the cloud

- Cloud provider for this programme: the training sandbox's provider (AWS terms below; Azure and Google Cloud equivalents in the mapping)
- Written by: the squad

## Environments

| Environment | Runs on | Database | Secrets from | Who can deploy | Data |
| --- | --- | --- | --- | --- | --- |
| dev | A laptop: uv run, or docker compose up | SQLite, or the Compose db | .env (never committed) | Each developer | Training data only |
| staging | The cloud sandbox: one small container service | Managed PostgreSQL, smallest size | The cloud secret store | CI, from main, after tests pass | Training data, reloaded on deploy |
| prod | The cloud: the same container image, two or more copies | Managed PostgreSQL with backups | The cloud secret store, prod-only secrets | CI, from a release tag, after staging is checked | Real data; no copies to dev |

## Cloud mapping

| Here, on a laptop | In the cloud (AWS · Azure · Google Cloud) | Why |
| --- | --- | --- |
| The api container | Amazon ECS on Fargate · Azure Container Apps · Cloud Run | Runs our image; the provider manages the servers |
| The db container and its volume | Amazon RDS for PostgreSQL · Azure Database for PostgreSQL · Cloud SQL for PostgreSQL | Backups, patching and failover are done for us |
| secrets/*.txt | AWS Secrets Manager · Azure Key Vault · Secret Manager | Secrets are stored encrypted, access is logged, and they never sit in files we copy |
| squad-app-api:dev (local image) | Amazon ECR · Azure Container Registry · Artifact Registry | One private place to push and pull images |
| The backend network (internal) | A private subnet in a VPC (VNet), with a security group (network security group, firewall rule) allowing only the api | The database has no public address |
| deploy/iam/api-runtime-policy.json | An IAM role for the task · a managed identity with role assignments · a service account | The app gets its rights from its identity, not from keys in files |

## Promotion

- dev: tests pass on the laptop; a pull request is opened.
- staging: CI builds the image once, pushes it with the commit as its tag, deploys it with APP_ENV=staging, and runs the health and smoke checks.
- prod: the same image (same tag, not rebuilt) is deployed with APP_ENV=prod after staging is checked; rollback is the previous tag (Module 29).

## Costs and limits

- The sandbox has a budget set by the facilitator; staging uses the smallest sizes and is stopped outside training hours.
- One way to keep cost down: scale staging to zero (or stop it) when nobody is using it; delete unused images and databases.
