FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY forgeai ./forgeai
COPY frontend ./frontend
RUN pip install --no-cache-dir '.[ui]'
ENV FORGEAI_DOCUMENT_ROOT=/data FORGEAI_ARTIFACT_ROOT=/artifacts FORGEAI_DB_PATH=/artifacts/forgeai.sqlite3
EXPOSE 8000 8501
CMD ["uvicorn", "forgeai.api:app", "--host", "0.0.0.0", "--port", "8000"]

