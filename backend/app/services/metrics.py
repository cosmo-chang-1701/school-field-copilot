"""看板指標服務。

職責：即時計算總覽看板指標。
規格章節：第 5.6 節
實作里程碑：M2
"""

import sqlite3
from datetime import datetime, timedelta, timezone

from app.models import MetricsResponse

_WINDOW = timedelta(hours=168)
_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

# 各查詢的 :include_seed 為 0 時，只計 is_seed = 0 的資料。
_QUESTIONS_SQL = """
SELECT COUNT(*) AS total,
       COALESCE(SUM(created_at BETWEEN :since AND :until), 0) AS recent,
       COALESCE(SUM(json_array_length(citations_json) > 0), 0) AS cited,
       COALESCE(SUM(refused = 1), 0) AS refused
FROM questions
WHERE :include_seed OR is_seed = 0
"""

_DRAFTS_SQL = """
SELECT COALESCE(SUM(status IN ('approved', 'self_confirmed', 'exported')), 0)
           AS released,
       COALESCE(SUM(status = 'rejected'), 0) AS rejected
FROM drafts
WHERE :include_seed OR is_seed = 0
"""

# 未解問題沒有 is_seed，由來源提問推得。
_UNANSWERED_SQL = """
SELECT COUNT(*)
FROM unanswered_questions AS u
JOIN questions AS q ON q.id = u.question_id
WHERE u.status = 'open' AND (:include_seed OR q.is_seed = 0)
"""

# 沒有 saved_minutes 的事件取出 NULL，SUM 會略過。
_SAVED_MINUTES_SQL = """
SELECT COALESCE(SUM(json_extract(payload_json, '$.saved_minutes')), 0)
FROM events
WHERE :include_seed OR is_seed = 0
"""


def _ratio(numerator: int, denominator: int) -> float | None:
    """分母為 0 時回傳 None。"""
    return numerator / denominator if denominator else None


def compute_metrics(
    conn: sqlite3.Connection,
    *,
    include_seed: bool = True,
    now: datetime | None = None,
) -> MetricsResponse:
    """即時計算六項指標。

    now 須帶時區，預設為目前時間。conn 不可處於交易中。
    """
    moment = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    params = {
        "include_seed": include_seed,
        "since": (moment - _WINDOW).strftime(_TIME_FORMAT),
        "until": moment.strftime(_TIME_FORMAT),
    }

    # 延遲交易只取讀取快照，不佔用寫入鎖。
    conn.execute("BEGIN")
    try:
        questions = conn.execute(_QUESTIONS_SQL, params).fetchone()
        drafts = conn.execute(_DRAFTS_SQL, params).fetchone()
        open_unanswered = conn.execute(_UNANSWERED_SQL, params).fetchone()[0]
        saved_minutes = conn.execute(_SAVED_MINUTES_SQL, params).fetchone()[0]
    finally:
        conn.rollback()

    return MetricsResponse(
        include_seed=include_seed,
        generated_at=params["until"],
        questions_last_7_days=questions["recent"],
        cited_answer_rate=_ratio(questions["cited"], questions["total"]),
        refusal_rate=_ratio(questions["refused"], questions["total"]),
        draft_approval_rate=_ratio(
            drafts["released"], drafts["released"] + drafts["rejected"]
        ),
        open_unanswered=open_unanswered,
        saved_minutes=saved_minutes,
    )
