"""Prepare controller credentials and operator-owned Rspamd maps."""
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

import rtyaml


def read_settings(path):
    if not path.exists():
        return {}
    raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        return {}
    try:
        settings = rtyaml.load(raw)
    except Exception:
        # YAML diagnostics may include adjacent secrets.
        raise ValueError("Invalid settings.yaml") from None
    if not isinstance(settings, dict):
        raise ValueError("Expected a mapping in settings.yaml")
    return settings


def prepare(path, whitelist, blacklist):
    settings = read_settings(path)
    maps = {}
    for key, target in (("spam_whitelist", whitelist), ("spam_blacklist", blacklist)):
        if key not in settings:
            if not target.exists():
                maps[target] = ""
            continue
        entries = settings[key]
        if not isinstance(entries, list) or not all(
            isinstance(item, str) and item.strip() and len(item.splitlines()) == 1
            for item in entries
        ):
            raise ValueError(f"Expected a list of single-line strings in {key}")
        maps[target] = "".join(entry + "\n" for entry in dict.fromkeys(item.strip() for item in entries))

    password = settings.get("rspamd_password")
    if password is None or password == "":
        password = secrets.token_urlsafe(32)
        settings["rspamd_password"] = password
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as tmp:
            tmp.write(rtyaml.dump(settings))
        os.replace(tmp.name, path)
    if not isinstance(password, str) or not password.strip() or len(password.splitlines()) != 1:
        raise ValueError("Invalid controller password in settings.yaml")

    for target, content in maps.items():
        target.write_text(content, encoding="utf-8")
    return password


if __name__ == "__main__":
    password = prepare(*map(Path, sys.argv[1:]))
    # Keep the existing non-interactive CLI contract. Do not log its argv on failure.
    result = subprocess.run(["rspamadm", "pw", "-p", password], capture_output=True, text=True)
    if result.returncode or not result.stdout.strip():
        sys.exit("Could not hash the Rspamd controller password")
    print(result.stdout.strip())
