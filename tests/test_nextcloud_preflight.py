from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).parents[1]
GUARD = "setup/geseidl_edition/nextcloud_preflight.py"


def test_guard_runs_before_shutdown_and_tree_replacement():
    source = (ROOT / "setup/nextcloud.sh").read_text(encoding="utf-8")
    gate = source.index('if [ ! -d /usr/local/lib/owncloud/ ]')
    guard = source.index(f"python3 {GUARD} /usr/local/lib/owncloud || exit 1", gate)
    assert guard < source.index('service php"$PHP_VER"-fpm stop', gate)
    assert guard < source.index('\n\tInstallNextcloud $nextcloud_ver', gate)


def test_fresh_standard_incomplete_and_local_configuration(tmp_path):
    install = tmp_path / "install"
    def run():
        return subprocess.run([sys.executable, ROOT / GUARD, install], capture_output=True)

    assert run().returncode == 0
    install.mkdir()
    assert run().returncode != 0
    config = install / "config"
    config.mkdir()
    (config / "config.php").touch()
    (config / "config.sample.php").touch()
    assert run().returncode == 0
    extra = config / "site.config.php"
    extra.write_bytes(b"fixture")
    result = run()
    assert result.returncode != 0 and b"deployment-specific" in result.stderr
    assert b"fixture" not in result.stderr and extra.read_bytes() == b"fixture"
