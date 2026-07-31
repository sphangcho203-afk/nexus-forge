from pathlib import Path
from platformdirs import user_config_dir, user_data_dir

APP_NAME = "nexus"
CONFIG_DIR = Path(user_config_dir(APP_NAME))
DATA_DIR = Path(user_data_dir(APP_NAME))
DEFAULT_CONFIG_PATH = CONFIG_DIR / "config.yaml"
DEFAULT_AUTH_PATH = CONFIG_DIR / "auth.json"
DEFAULT_DB_PATH = DATA_DIR / "nexus.db"
DEFAULT_SESSION_DIR = DATA_DIR / "sessions"
DEFAULT_MISSION_DIR = DATA_DIR / "missions"
DEFAULT_MODEL_CACHE_PATH = DATA_DIR / "models.json"
DEFAULT_CHECKPOINT_DIR = DATA_DIR / "checkpoints"
DEFAULT_CRASH_DIR = DATA_DIR / "crash-reports"
DEFAULT_SUPPORT_DIR = DATA_DIR / "support"
DEFAULT_SETUP_PATH = CONFIG_DIR / "setup.json"

DEFAULT_BRIDGE_SESSION_PATH = DATA_DIR / "bridge-sessions.json"
DEFAULT_PERMISSION_GRANTS_PATH = DATA_DIR / "permission-grants.json"
