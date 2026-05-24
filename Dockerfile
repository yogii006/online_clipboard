FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./backend/
COPY frontend/ ./frontend/

ENV PYTHONUNBUFFERED=1
ENV CLIP_DATA_DIR=/var/data/clips

EXPOSE 8080

# Render/Railway set PORT; default 8080 for local Docker
CMD uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8080}
