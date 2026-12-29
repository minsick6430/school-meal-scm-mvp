# Build context: repository root (school-meal-scm-mvp)
#   docker build -f Dockerfile -t school-meal-scm-mcp:3.4.0 .
#   docker build -f mcp_server/Dockerfile -t school-meal-scm-mcp:3.4.0 .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    MCP_TRANSPORT=streamable-http \
    SCM_DATA_DIR=/app/data \
    SCM_DATA_ROOT=/app/data \
    SCM_RADAR_MODE=live \
    PORT=8080

RUN groupadd --system mcp && useradd --system --gid mcp --create-home mcpuser

WORKDIR /app

# Copy isolated MCP server package (including vendored scm_risk_radar) and read-only data snapshot
COPY mcp_server/ /app/mcp_server/
COPY data/ /app/data/

# Install runtime dependencies declared in mcp_server/pyproject.toml directly
# so /app/mcp_server is always imported via PYTHONPATH=/app without wheel-path mismatch
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir \
        "fastmcp>=2.0" \
        "httpx>=0.27" \
        "pydantic>=2" \
        "python-dotenv>=1.0.1" \
        "pyarrow>=15" \
        "pandas>=2" \
        "starlette>=0.38" \
        "uvicorn>=0.30" \
    && chown -R mcpuser:mcp /app/mcp_server \
    && chmod -R a+rX /app/mcp_server \
    && chmod -R a+rX,a-w /app/data

USER mcpuser

EXPOSE 8080

CMD ["python", "-m", "mcp_server.server"]
