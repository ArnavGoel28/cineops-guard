FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN useradd --system app && mkdir -p media && chown app media
USER app

ENV PORT=8080 PYTHONUNBUFFERED=1
EXPOSE 8080

# exec: uvicorn receives the stop signal itself and finishes open requests.
CMD ["sh", "-c", "exec uvicorn api.main:app --host 0.0.0.0 --port ${PORT} --timeout-graceful-shutdown 8"]
