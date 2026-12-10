FROM python:3.12-slim

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends libzbar0 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY ambassadeur/ ambassadeur/
COPY job/ job/
COPY IHM/ IHM/

EXPOSE 8080

CMD ["python", "-m", "ambassadeur.server"]
