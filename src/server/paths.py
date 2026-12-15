import sys
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)

if FROZEN:
    CONFIG_DIR = Path(sys.executable).parent
    ASSETS_DIR = Path(getattr(sys, "_MEIPASS", CONFIG_DIR)) / "assets"
else:
    ROOT_DIR = Path(__file__).resolve().parents[2]
    CONFIG_DIR = ROOT_DIR / "config" / "server"
    ASSETS_DIR = ROOT_DIR / "assets" / "icons" / "server"

CONFIG_FILE = CONFIG_DIR / "server_config.json"


def config_path(relative_path):
    return CONFIG_DIR / relative_path


def asset_path(relative_path):
    return ASSETS_DIR / relative_path
