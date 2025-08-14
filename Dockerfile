# Simple Dockerfile for polling bot
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY bot.py ./

# DB file will be created in /data (bind a volume if you want persistence)
VOLUME ["/data"]
ENV DB_PATH=/data/db.sqlite3

# Expect BOT_TOKEN env var
CMD ["python", "bot.py"]
