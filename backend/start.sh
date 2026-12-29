#!/bin/sh
# Start command for Render's free web service: migrations, then one uvicorn worker on $PORT.
# Both run in one Python process (app/start.py), which also stops if a migration fails.
exec python -m app.start
