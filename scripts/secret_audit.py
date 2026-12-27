import os
import re
import subprocess

from pathlib import Path
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


def git(*args):

    return subprocess.check_output(
        ["git", *args],
        cwd=ROOT,
        stderr=subprocess.PIPE,
    )


secret_names = re.compile(
    r"PASSWORD|SECRET|API_KEY|SERVICE_ROLE_KEY|PRIVATE_KEY|DATABASE_URL|REDIS_URL|AUTH_TOKEN",
    re.I,
)

secrets = {}

for filename in (".env", "frontend/.env"):

    path = ROOT / filename

    if not path.exists():
        continue

    for name, value in dotenv_values(path).items():

        if (
            value
            and len(value) >= 12
            and secret_names.search(name)
        ):
            secrets[name] = value.encode()


patterns = {
    "Google API key": rb"AIza[0-9A-Za-z_-]{30,}",
    "Gemini credential": rb"AQ\.[0-9A-Za-z_-]{30,}",
    "Groq API key": rb"gsk_[0-9A-Za-z]{30,}",
    "GitHub token": rb"gh[pousr]_[0-9A-Za-z]{25,}",
    "GitHub fine-grained token": rb"github_pat_[0-9A-Za-z_]{30,}",
    "AWS access key": rb"(?:AKIA|ASIA)[A-Z0-9]{16}",
    "Private key": rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
}

issues = set()


def inspect_file(name, content):

    basename = Path(name).name

    if (
        basename == ".env"
        or (
            basename.startswith(".env.")
            and basename != ".env.example"
        )
    ):
        issues.add((name, "Environment file"))

    for key, secret in secrets.items():

        if secret in content:
            issues.add((name, key))

    for label, pattern in patterns.items():

        if re.search(pattern, content):
            issues.add((name, label))


print("Scanning staged Git files...")

files = [
    os.fsdecode(item)
    for item in git("ls-files", "-z").split(b"\0")
    if item
]

for filename in files:

    content = git("show", ":" + filename)

    inspect_file(filename, content)

print("Staged files scanned:", len(files))

print("Scanning existing Git history...")

objects = git(
    "rev-list", "--objects", "--all"
).decode(errors="replace").splitlines()

historical_blobs = 0

for entry in objects:

    parts = entry.split(" ", 1)

    if len(parts) != 2:
        continue

    object_id, filename = parts

    kind = git(
        "cat-file", "-t", object_id
    ).decode().strip()

    if kind != "blob":
        continue

    content = git(
        "cat-file", "blob", object_id
    )

    inspect_file(filename, content)

    historical_blobs += 1

print("Historical blobs scanned:", historical_blobs)

if issues:

    print("\nPOTENTIAL SECRET EXPOSURE FOUND")

    for filename, reason in sorted(issues):
        print(f"[BLOCKED] {filename}: {reason}")

    print("Secret values have not been printed.")

    raise SystemExit(1)

print("\nSECRET AUDIT PASSED")
print("No matching credential patterns found.")
