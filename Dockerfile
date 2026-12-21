FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DB_PATH=/data/krikbuzz.sqlite
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt && useradd --create-home krikbuzz && mkdir /data && chown krikbuzz /data
COPY auth.py cricket.py intelligence.py storage.py hub.py server.py ./
COPY static/ static/
USER krikbuzz
EXPOSE 8000
CMD ["python", "server.py"]
