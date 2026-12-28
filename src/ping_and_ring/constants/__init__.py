"""Application-wide constants and configuration paths."""

from pathlib import Path

# Roots
PROJECT_ROOT = Path(__file__).resolve().parents[3]
APP_ROOT = PROJECT_ROOT / "src" / "ping_and_ring"
DATA_ROOT = PROJECT_ROOT / "data"
ARTIFACTS_ROOT = PROJECT_ROOT / "artifacts"

# Environment & configuration files
ENV_FILE_PATH = PROJECT_ROOT / ".env"
APP_CONFIG_FILE_PATH = APP_ROOT / "configs" / "config.yaml"
LOGGING_CONFIG_FILE_PATH = APP_ROOT / "configs" / "logging.yaml"

# Data directories
BAREONN_KB_DIR = DATA_ROOT / "bareonn_kb"
BAREONN_DOCUMENTS_DIR = BAREONN_KB_DIR / "docs"
BAREONN_KB_MANIFEST_PATH = BAREONN_KB_DIR / "kb_manifest.json"
