import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KNOWLEDGE_DB = ROOT / "data/knowledge/knowledge.sqlite3"
MODELS = ROOT / "models/runtime"
PRIVATE = Path(os.environ.get("CG_PRIVATE_DIR", ROOT / "data/private"))
HOST = "127.0.0.1"
PORT = int(os.environ.get("CG_PORT", "8765"))
MAX_FILE_MB, MAX_FILES, MAX_PAGES = 20, 20, 30
MAX_PIXELS = 40_000_000
MAX_READ_S = int(os.environ.get("CG_MAX_READ_S", "900"))  # 문서 하나를 읽는 시간 한도
SESSION_TTL_S = int(os.environ.get("CG_TTL_S", "3600"))
