"""FastAPI 入口。"""

from fastapi import FastAPI

app = FastAPI(title="校園現場陪跑助理 Field Copilot")


@app.get("/healthz")
def healthz() -> dict[str, str]:
    """健康檢查。"""
    return {"status": "ok"}
