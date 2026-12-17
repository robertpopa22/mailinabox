from pathlib import Path
import importlib.util
import os
import re
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "setup/rspamd.sh").read_text(encoding="utf-8")
HELPER = ROOT / "setup/geseidl_edition/zones/spam/rspamd_settings.py"


@pytest.fixture
def settings():
    pytest.importorskip("rtyaml")
    spec = importlib.util.spec_from_file_location("rspamd_settings", HELPER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_new_box_has_no_operator_addresses_and_keeps_its_password(tmp_path, settings):
    path = tmp_path / "new/settings.yaml"
    white, black = tmp_path / "allow", tmp_path / "deny"
    password = settings.prepare(path, white, black)
    assert password and white.read_bytes() == black.read_bytes() == b""
    if os.name == "posix":
        assert path.stat().st_mode & 0o077 == 0
    before = path.read_bytes()
    white.write_text("local.example.org\n")
    assert settings.prepare(path, white, black) == password
    assert path.read_bytes() == before
    assert white.read_text() == "local.example.org\n"


def test_operator_lists_replace_only_explicit_settings(tmp_path, settings):
    path = tmp_path / "settings.yaml"
    white, black = tmp_path / "allow", tmp_path / "deny"
    path.write_text("spam_filter: rspamd\nspam_whitelist: [one.example.org, one.example.org, mail@example.com]\n"
                    "spam_blacklist: [two.example.org]\n")
    password = settings.prepare(path, white, black)
    assert settings.read_settings(path)["spam_filter"] == "rspamd"
    assert white.read_text() == "one.example.org\nmail@example.com\n"
    assert black.read_text() == "two.example.org\n"
    path.write_text("rspamd_password: 'a quoted value'\nspam_whitelist: []\n")
    assert settings.prepare(path, white, black) == "a quoted value" != password
    assert white.read_bytes() == b""
    assert black.read_text() == "two.example.org\n"


@pytest.mark.parametrize("bad", ["broken: [", "[]", "spam_whitelist: domain.example", "spam_blacklist: [null]"])
def test_invalid_settings_preserve_originals(tmp_path, settings, bad):
    path = tmp_path / "settings.yaml"
    white, black = tmp_path / "allow", tmp_path / "deny"
    path.write_text(bad)
    white.write_text("kept.example.org\n")
    with pytest.raises(ValueError):
        settings.prepare(path, white, black)
    assert path.read_text() == bad
    assert white.read_text() == "kept.example.org\n"
    assert not black.exists()


@pytest.mark.skipif(not shutil.which("bash"), reason="bash required")
def test_first_install_and_rerun_bootstrap_with_strict_shell(tmp_path):
    bootstrap = SCRIPT[SCRIPT.index('MIAB_PYTHON='):SCRIPT.index('echo "Installing rspamd')]
    bootstrap = bootstrap.replace("/usr/local/lib/mailinabox/env", "./env")
    fixture = """set -euo pipefail
apt_install() { echo "apt $*"; }
hide_output() {
    echo "$*"
    if [ "$1" = python3 ]; then
        mkdir -p env/bin
        printf '%s\\n' '#!/bin/bash' 'test -f installed' >env/bin/python3
        chmod +x env/bin/python3
    else
        touch installed
    fi
}
"""
    result = subprocess.run(["bash", "-s"], cwd=tmp_path, check=True, capture_output=True,
                            input=(fixture + bootstrap + bootstrap).encode())
    assert result.stdout.decode().splitlines() == [
        "apt python3-venv", "python3 -m venv ./env", "./env/bin/python3 -m pip install rtyaml",
    ]
    assert "GESEIDL_WL_SEED" not in SCRIPT
    assert not re.search(r"[\w.+-]+@[\w.-]+\.[a-z]+", SCRIPT)
    assert SCRIPT.index('touch /etc/rspamd/local.d/groups.conf') < SCRIPT.index("sed -i '/# geseidl-auth-score")
