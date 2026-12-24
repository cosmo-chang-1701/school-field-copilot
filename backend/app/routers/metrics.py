"""看板指標路由。"""

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends

from app.models import MetricsResponse
from app.routers.deps import get_conn
from app.services.metrics import compute_metrics

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get("")
def read_metrics(
    conn: Annotated[sqlite3.Connection, Depends(get_conn)],
    include_seed: bool = True,
) -> MetricsResponse:
    """回傳即時計算的看板指標。"""
    return compute_metrics(conn, include_seed=include_seed)
