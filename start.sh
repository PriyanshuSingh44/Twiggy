#!/bin/sh
set -eu
if [ "${1:-api}" = web ]; then
    exec streamlit run web/streamlit_app.py --server.headless true --server.address 0.0.0.0 --server.port "${PORT:-8501}"
fi
export MCP_URL="${MCP_URL:-http://127.0.0.1:${PORT:-8765}/mcp}"
alembic upgrade head
python -m backend.app.seed
exec uvicorn backend.app.main:app --host 0.0.0.0 --port "${PORT:-8765}"
