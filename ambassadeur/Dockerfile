FROM python:3.12-slim

WORKDIR /app
RUN useradd --create-home --uid 10002 appuser
COPY ambassadeur/server.py ./server.py
USER appuser

EXPOSE 8081
CMD ["python", "server.py"]
