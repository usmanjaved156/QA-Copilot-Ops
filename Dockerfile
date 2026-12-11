FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN groupadd -r qacopilot && useradd -r -g qacopilot -m qacopilot

COPY pyproject.toml requirements.txt README.md LICENSE ./
COPY src ./src
COPY config ./config
COPY data ./data
COPY scripts ./scripts
COPY .streamlit ./.streamlit

RUN pip install --upgrade pip && pip install . \
    && mkdir -p /app/data/runtime /app/reports \
    && chown -R qacopilot:qacopilot /app

USER qacopilot

EXPOSE 8090 8502

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8090/health')" || exit 1

CMD ["uvicorn", "qa_copilot_ops.api:app", "--host", "0.0.0.0", "--port", "8090"]
