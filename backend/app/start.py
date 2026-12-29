"""Start command for Render's free web service (Milestone 14, D-084, D-085):

    python -m app.start

1. Apply database migrations (alembic upgrade head). If they fail, exit with an error: the
   app never starts against a schema it doesn't expect, and Render keeps the previous
   deploy running. Render's free plan has no pre-deploy command, so this runs on every
   start; when nothing changed it only reads the version table.
2. Serve the app with ONE uvicorn worker on $PORT (Render sets it; 10000 by default). With
   EMBEDDED_WORKER=true the ARQ worker runs inside it, so there must be exactly one process.

Both steps run in the same Python process. At 0.1 CPU, importing the app takes most of a
minute, and a separate `alembic` process would import it all a second time.
"""

import logging
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]

logger = logging.getLogger("app.start")


def migrate() -> None:
    from alembic import command
    from alembic.config import Config

    command.upgrade(Config(str(BACKEND_DIR / "alembic.ini")), "head")


def serve() -> None:
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "10000")),
        workers=1,
        # Only Render's proxy can reach $PORT, so its forwarded headers are trusted (the real
        # client address is used for rate limits).
        proxy_headers=True,
        forwarded_allow_ips="*",
        # Render waits 30 seconds after SIGTERM: running requests and the embedded worker
        # get up to 20 of them to finish.
        timeout_graceful_shutdown=20,
        server_header=False,
    )


def main() -> int:
    try:
        migrate()
    except Exception:
        logging.basicConfig()
        logger.exception("database migration failed; not starting the app")
        print("start: database migration failed; not starting the app", file=sys.stderr)
        return 1
    serve()
    return 0


if __name__ == "__main__":
    sys.exit(main())
