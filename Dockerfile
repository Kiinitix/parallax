FROM python:3.11-slim

# System deps
RUN apt-get update && apt-get install -y \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies first (layer cache)
COPY pyproject.toml .
RUN pip install --no-cache-dir -e . 2>/dev/null || pip install --no-cache-dir \
    langgraph \
    langchain \
    langchain-community \
    langchain-ollama \
    chromadb \
    fastapi \
    uvicorn \
    gradio \
    streamlit \
    pydantic \
    pyyaml \
    python-dotenv \
    rich \
    tenacity

# Copy project
COPY . .

# Create runtime directories
RUN mkdir -p data/chroma data/documents logs

# Default env — Ollama runs as a separate service (see docker-compose.yml)
ENV OLLAMA_BASE_URL=http://ollama:11434
ENV CHROMA_PERSIST_DIR=/app/data/chroma
ENV LOG_LEVEL=INFO
ENV PYTHONPATH=/app

EXPOSE 8000

CMD ["python", "-m", "src.interfaces.cli.interactive"]
