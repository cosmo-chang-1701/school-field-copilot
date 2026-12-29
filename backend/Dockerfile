# api 與 mcp 共用的後端映像；不含模型、資料與任何金鑰。
# tag 只供辨識，實際版本由 digest（多架構 index）決定。
FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# 先只安裝執行期依賴，程式碼變更時可沿用這一層；版本與雜湊以鎖定檔為準。
COPY requirements.lock ./
RUN pip install --require-hashes --only-binary=:all: -r requirements.lock

COPY app ./app
COPY mcp_server ./mcp_server

# chmod：來源檔案權限較嚴時，非 root 使用者仍能讀取程式碼。
RUN groupadd --gid 10001 app \
    && useradd --uid 10001 --gid app --home-dir /app --no-create-home --shell /usr/sbin/nologin app \
    && chmod -R a+rX /app \
    && mkdir -p /data /models \
    && chown app:app /data /models

ENV HOME=/app \
    PYTHONPATH=/app \
    FIELD_COPILOT_DB_PATH=/data/field_copilot.db \
    FIELD_COPILOT_MODEL_DIR=/models \
    HF_HOME=/models/huggingface

USER 10001:10001

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
