#!/bin/sh
set -e

APP_PORT=${APP_PORT:-8000}
APP_MODE=${APP_MODE:-test}

if [ "$APP_MODE" = "server" ]; then
  echo "Starting server on 0.0.0.0:$APP_PORT"
  exec gunicorn resoencoder.web.app:app -b 0.0.0.0:$APP_PORT --workers 1
else
  exec python resoencoder/tests/run_all_tests.py --fast
fi
