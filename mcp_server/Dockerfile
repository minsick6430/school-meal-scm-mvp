# Build context: repository root (school-meal-scm-mvp)
#   docker build -f mcp_server/Dockerfile -t school-meal-scm-mcp:3.3.0 .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MCP_TRANSPORT=streamable-http \
    SCM_DATA_DIR=/app/data \
    SCM_DATA_ROOT=/app/data \
    PORT=8080

RUN groupadd --system mcp && useradd --system --gid mcp --create-home mcpuser

WORKDIR /app

# Copy isolated MCP server and read-only data snapshot
COPY mcp_server/ /app/mcp_server/
COPY data/ /app/data/

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir /app/mcp_server \
    && chown -R mcpuser:mcp /app/mcp_server \
    && chmod -R a+rX,a-w /app/data

USER mcpuser

EXPOSE 8080

CMD ["school-meal-scm-mcp"]
