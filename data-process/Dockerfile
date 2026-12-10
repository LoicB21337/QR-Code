FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends libzbar0 curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN useradd --create-home --uid 10001 appuser
COPY data-process/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY job/ ./job/
COPY data-process/server.py ./server.py
USER appuser

EXPOSE 8082
CMD ["python", "server.py"]
