FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
WORKDIR /app
COPY requirements.lock requirements.txt pyproject.toml README.md ./
COPY forgeai ./forgeai
RUN pip install --no-cache-dir -r requirements.txt \
    && mkdir -p /data /artifacts /sessions \
    && useradd --create-home --uid 10001 --shell /usr/sbin/nologin forgeai \
    && chown -R forgeai:forgeai /data /artifacts /sessions
COPY frontend ./frontend
COPY web ./web
COPY .streamlit ./.streamlit
ENV FORGEAI_DOCUMENT_ROOT=/data FORGEAI_ARTIFACT_ROOT=/artifacts FORGEAI_DB_PATH=/artifacts/forgeai.sqlite3 FORGEAI_SESSION_ROOT=/sessions
USER 10001:10001
EXPOSE 8000 8501
CMD ["uvicorn", "forgeai.api:app", "--host", "0.0.0.0", "--port", "8000"]
