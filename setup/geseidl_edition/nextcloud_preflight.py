"""Prevent a generic tree replacement from deleting local configuration."""
from pathlib import Path
import sys


def check_installation(root):
    root = Path(root)
    if not root.exists() and not root.is_symlink():
        return
    config = root / "config"
    if config.is_symlink() or not config.is_dir():
        raise RuntimeError("Cannot verify the current Nextcloud configuration directory.")
    if any(entry.name.endswith(".config.php") for entry in config.iterdir()):
        raise RuntimeError(
            "Nextcloud has deployment-specific configuration. Use a staged upgrade "
            "that preserves the configuration fragments and their app dependencies."
        )


if __name__ == "__main__":
    try:
        check_installation(sys.argv[1])
    except (OSError, RuntimeError) as error:
        sys.exit(str(error))
