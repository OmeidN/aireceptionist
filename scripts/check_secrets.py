"""Fail if tracked files contain strings that look like real credentials.

Run: uv run python scripts/check_secrets.py
Scans files tracked by git (or the working tree if git is unavailable).
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PATTERNS: dict[str, re.Pattern[str]] = {
    "OpenAI/Anthropic-style key": re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    "Twilio Account SID": re.compile(r"\bAC[0-9a-fA-F]{32}\b"),
    "Twilio auth token / 32-hex secret assignment": re.compile(
        r"(?i)(auth_token|api_key|secret)\s*[=:]\s*['\"]?[0-9a-f]{32}\b"
    ),
    "Private key block": re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "AWS access key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "Google API key": re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    "Fernet key assignment": re.compile(r"ENCRYPTION_KEY\s*=\s*[A-Za-z0-9_-]{43}=\s*$", re.M),
}

ALLOWLIST = {ROOT / "scripts" / "check_secrets.py"}
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".lock", ".woff", ".woff2"}


def tracked_files() -> list[Path]:
    try:
        out = subprocess.run(  # noqa: S603
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],  # noqa: S607
            cwd=ROOT,
            check=True,
            capture_output=True,
        ).stdout
        return [ROOT / p for p in out.decode().split("\0") if p]
    except (OSError, subprocess.CalledProcessError):
        return [p for p in ROOT.rglob("*") if p.is_file() and ".venv" not in p.parts]


def main() -> int:
    findings: list[str] = []
    for path in tracked_files():
        if path in ALLOWLIST or path.suffix in SKIP_SUFFIXES or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for label, pattern in PATTERNS.items():
            for m in pattern.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                findings.append(f"{path.relative_to(ROOT)}:{line}: {label}")
    if findings:
        print("Possible secrets found:")
        print("\n".join(f"  {f}" for f in findings))
        return 1
    print("No secrets found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
