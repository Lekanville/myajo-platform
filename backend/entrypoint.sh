#!/bin/sh
set -e

# Run database migrations on startup if alembic.ini is available
if [ -f "alembic.ini" ]; then
    echo "Running database migrations via Alembic..."
    alembic upgrade head || echo "Warning: alembic upgrade head failed or database not ready"
elif [ -f "../alembic.ini" ]; then
    echo "Running database migrations via Alembic from parent directory..."
    (cd .. && alembic upgrade head) || echo "Warning: alembic upgrade head failed"
fi

exec "$@"
