# Se construye desde la raíz del repo:  docker build -f backend/Dockerfile .
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    NUMBA_CACHE_DIR=/tmp/numba \
    DATA_DIR=/app/data
WORKDIR /app/backend

COPY backend/pyproject.toml ./
COPY backend/vocalcoach ./vocalcoach
# Instalación editable: el paquete queda en /app/backend y encuentra /app/skills y /app/knowledge.
RUN pip install --no-cache-dir -e '.[voice]'
COPY skills /app/skills
COPY knowledge /app/knowledge

EXPOSE 8000
CMD ["uvicorn", "vocalcoach.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
