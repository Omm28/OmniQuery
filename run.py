"""Start OmniQuery. Host and port come from .env (APP_HOST, APP_PORT)."""

import uvicorn

from app.config import APP_HOST, APP_PORT

if __name__ == "__main__":
    uvicorn.run("app.main:app", host=APP_HOST, port=APP_PORT)
