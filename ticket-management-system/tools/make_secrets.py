"""Create random secrets for staging on this laptop, in secrets/ (never committed).

Run:  uv run python tools/make_secrets.py          (keeps existing files; --force replaces them)
In the cloud, a secret store (AWS Secrets Manager, Azure Key Vault, Google Secret Manager) does this job.
"""
import secrets
import sys
from pathlib import Path

NAMES = ("db_owner_password", "app_db_password", "jwt_secret")
folder = Path("secrets")
folder.mkdir(exist_ok=True)
for name in NAMES:
    path = folder / f"{name}.txt"
    if path.exists() and "--force" not in sys.argv:
        print(f"kept    {path}")
        continue
    path.write_text(secrets.token_urlsafe(36) + "\n", encoding="utf-8")
    path.chmod(0o644)  # Compose mounts the file as it is; the container's user must be able to read it
    print(f"created {path}")
