# Image scan and reproducibility record

- Date: 15 December 2026
- Image: squad-app-api:dev
- Base image: python:3.12-slim (version tag; pin a digest with python:3.12-slim@sha256:... before release)

## Tools

- pip-audit on the exported lock file (Python packages): uv export --frozen --no-dev --no-hashes --no-emit-project -o requirements.txt, then uvx pip-audit -r requirements.txt --disable-pip --no-deps
- Operating-system packages in the image: Trivy (trivy image squad-app-api:dev) or Docker Scout (docker scout cves squad-app-api:dev), where available on the machine

## Findings

- pip-audit: No known vulnerabilities found (all Python packages in uv.lock, 15 December 2026)
- Image scanner: not run on this machine; run in CI (Module 32) or on a laptop with Trivy or Docker Scout

## Decision

- No Python fixes needed today. Re-scan on every dependency or base-image change, and weekly in CI.
- Any HIGH or CRITICAL finding with a fixed version blocks the release; others are recorded here with a review date.

## Reproducible

- uv lock --check: the lock matches pyproject.toml
- check_container.py: the image holds exactly the lock's packages (same names and versions)
- The base image is pinned to a version tag; the next step is a digest, so a rebuild next month uses the same base
