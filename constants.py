# constants.py
import os
from pathlib import Path
DATA_DIR = Path(os.getenv("MARKET_DATA_DIR", "/mnt/data" if os.name != "nt" else str(Path(__file__).parent / ".local-data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)
def data_path(name):
    return str(DATA_DIR / name)


# Torn API keys, mapped by use-case
API_KEYS = {
    "logs": os.getenv("TORN_API_KEY_S1"),
    "points": os.getenv("TORN_API_KEY_T1"),
    "items": os.getenv("TORN_API_KEY_B1"),
    "war": os.getenv("TORN_API_KEY_V1"),    
    "default": os.getenv("TORN_API_KEY")
}

GUILD_ID = 1344056482668478557
THRESHOLDS_FILE = data_path("point_thresholds.json")
POINT_HISTORY_FILE = data_path("point_price_history.json")
ITEM_ALERTS_FILE = data_path("item_price_alerts.json")
ITEM_HISTORY_FILE = data_path("item_price_history.json")
ITEM_THRESHOLD_FILE = data_path("item_thresholds.json")
DEFAULT_COMBINED_ITEMS_FILE = "data/default_combined_items.json"
MOUNTED_COMBINED_ITEMS_FILE = data_path("combined_tracked_items.json")
POINTS_SILENT_CHECKS = 0


# from constants import API_KEYS

# api_key = API_KEYS["logs"]

def get_api_key(purpose: str) -> str:
    """Safely get an API key by purpose, or fall back to default."""
    return API_KEYS.get(purpose) or API_KEYS["default"]