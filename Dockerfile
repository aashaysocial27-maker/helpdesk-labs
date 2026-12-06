# HelpDesk API image (Lab 08).  Build: docker build -t helpdesk .   Run: docker compose up
# Pinned, small base image; the version tag means every build starts from the same image.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HELPDESK_EMBEDDER=keyword \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Dependencies first: this layer is rebuilt only when requirements.txt changes, not on every code edit.
COPY requirements.txt .
RUN pip install -r requirements.txt

# Then the code and data. Secrets are NOT copied (see .dockerignore); they arrive as env vars at run time.
COPY helpdesk/ helpdesk/
COPY data/ data/

# Never run as root inside the container.
RUN useradd --create-home --uid 10001 helpdesk \
    && mkdir results && chown helpdesk results      # the only writable folder: app feedback (Lab 09)
USER helpdesk

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/healthz', timeout=2)"

CMD ["uvicorn", "helpdesk.api:app", "--host", "0.0.0.0", "--port", "8000"]
