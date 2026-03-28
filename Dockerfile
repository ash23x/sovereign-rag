FROM python:3.10-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application
COPY jarvis/ jarvis/

# Environment defaults (override in docker-compose)
ENV JARVIS_INDEX=/data/manifest.json
ENV JARVIS_CHROMA=/data/chromadb
ENV JARVIS_PDF_ROOTS=/data/pdfs
ENV JARVIS_MANIFEST=/data/manifest.json
ENV JARVIS_OLLAMA_URL=http://host.docker.internal:11434
ENV JARVIS_API_HOST=0.0.0.0
ENV JARVIS_API_PORT=8500

EXPOSE 8500

CMD ["uvicorn", "jarvis.api:app", "--host", "0.0.0.0", "--port", "8500"]
