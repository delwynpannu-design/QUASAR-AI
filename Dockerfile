FROM python:3.12-slim

WORKDIR /app

# No Ollama in cloud - uses OpenRouter/OpenAI via env key
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./backend/
COPY frontend/ ./frontend/
COPY memory/ ./memory/
COPY config.json ./config.json

# Safe cloud mode: disables laptop control (open_app, run_command, shutdown etc.)
ENV QUASAR_SAFE_MODE=1
ENV PYTHONUNBUFFERED=1

# Render / Railway / Fly inject PORT
EXPOSE 8000

CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000} --log-level warning"]
