import logging
import sys
from pathlib import Path

# Put backend/ on sys.path for the `app` package when run from the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import uvicorn
from app.app_factory import app
from app.core.settings import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


if __name__ == "__main__":
    uvicorn.run(app, host=settings.API_HOST, port=settings.API_PORT)
