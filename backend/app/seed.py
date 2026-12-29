"""冪等種子資料。

職責：寫入虛構校園文件、術語表與合成指標資料（提問、未解問題、草稿、稽核紀錄、事件）。
規格章節：第 3 節
實作里程碑：M1

用法：python -m app.seed
"""

import json
import sqlite3
import unicodedata
from datetime import date, datetime, timedelta, timezone

from app import db
from app.seed_data import DOCUMENTS, GLOSSARY
from app.services.kb import insert_document

_TRIP = "校外教學申請 SOP"
_EXPENSE = "計畫與活動經費核銷注意事項"
_NOTICE = "家長通知撰寫範本"
_LEAVE = "教師請假與調代課規則"
_MEETING = "會議紀錄格式與追蹤方式"

# (幾天前, 角色, 信心, 問題, 引文 [(文件標題, 原文)])；沒有引文者為拒答
_QUESTIONS: list[tuple[int, str, str, str, list[tuple[str, str]]]] = [
    (1, "teacher", "high", "校外教學要提早幾天送申請？",
     [(_TRIP, "帶隊教師應於出發日二十一天前送出校外教學申請表。")]),
    (1, "admin", "high", "便當一個人最多可以報多少？",
     [(_EXPENSE, "活動便當每人每餐以一百元為上限")]),
    (1, "teacher", "low", "學生的營養午餐退費怎麼申請？", []),
    (2, "teacher", "high", "事假一年有幾天？",
     [(_LEAVE, "事假每學年以七天為限")]),
    (2, "manager", "medium", "會議決議沒做完怎麼處理？",
     [(_MEETING, "逾期未完成的項目，由負責人說明原因並提出新的完成日期。")]),
    (3, "teacher", "high", "通知單的聯絡電話可以留手機嗎？",
     [(_NOTICE, "不要填寫教師私人電話。")]),
    (3, "teacher", "low", "社團指導老師的聘任資格是什麼？", []),
    (4, "admin", "medium", "收據上只寫材料費可以嗎？",
     [(_EXPENSE, "品名只寫「文具一批」或「材料費」者，應另附明細清單並由承辦人簽名。")]),
    (5, "teacher", "high", "調課要什麼時候登記？",
     [(_LEAVE, "並於上課日兩天前向教學組登記。")]),
    (6, "admin", "high", "會議紀錄幾天內要完成？",
     [(_MEETING, "紀錄人員應於會後三個工作日內完成初稿")]),
    (10, "teacher", "low", "圖書館的書逾期要罰多少錢？", []),
    (15, "teacher", "high", "家長通知寫好可以直接發嗎？",
     [(_NOTICE, "寄發前必須經處室主任核准。")]),
    (21, "manager", "medium", "活動辦完多久內要送核銷？",
     [(_EXPENSE, "活動結束後十四天內，承辦人應備齊憑證黏貼於支出憑證黏存單")]),
]

# 對已回答提問的回饋：問題 -> (評價, 自評省時分鐘)
_FEEDBACK: dict[str, tuple[str, int | None]] = {
    "校外教學要提早幾天送申請？": ("helpful", 10),
    "便當一個人最多可以報多少？": ("helpful", 5),
    "事假一年有幾天？": ("helpful", 5),
    "會議決議沒做完怎麼處理？": ("unhelpful", None),
    "收據上只寫材料費可以嗎？": ("helpful", 15),
    "活動辦完多久內要送核銷？": ("helpful", 30),
    "社團指導老師的聘任資格是什麼？": ("needs_human", None),
}

# (問題, 累計次數, 狀態, 處理說明)
_UNANSWERED: list[tuple[str, int, str, str | None]] = [
    ("學生的營養午餐退費怎麼申請？", 3, "open", None),
    ("社團指導老師的聘任資格是什麼？", 1, "open", None),
    ("圖書館的書逾期要罰多少錢？", 2, "resolved",
     "已由行政人員回覆提問者，並列入下次知識庫增補清單。"),
]

_HIGH_RISK_TYPE = "parent_notice"

# (類型, 狀態, 建立者角色, 幾天前, 標題, 要點, 引用文件)
_DRAFTS: list[tuple[str, str, str, int, str, list[str], list[str]]] = [
    ("parent_notice", "draft", "teacher", 1, "自然科學園區校外教學通知",
     ["上午八時於校門口集合", "請自備飲用水與雨具"], [_NOTICE, _TRIP]),
    ("parent_notice", "pending_review", "teacher", 2, "親職講座邀請通知",
     ["講座時間為晚間七時至九時", "請於回條勾選是否出席"], [_NOTICE]),
    ("parent_notice", "approved", "admin", 4, "校慶運動會家長通知",
     ["上午八時三十分開幕", "校內不開放停車"], [_NOTICE]),
    ("parent_notice", "rejected", "teacher", 5, "社區服務活動通知",
     ["活動地點為學校周邊步道", "請穿著運動服"], [_NOTICE, _TRIP]),
    ("parent_notice", "exported", "admin", 12, "流感防護注意事項通知",
     ["發燒學生請在家休息", "返校前請先向導師回報"], [_NOTICE]),
    ("activity_record", "self_confirmed", "teacher", 3, "閱讀週活動紀錄",
     ["舉辦班級共讀與心得分享", "共三個年級參與"], [_MEETING]),
    ("activity_record", "draft", "teacher", 1, "防災演練活動紀錄",
     ["全校於五分鐘內完成疏散", "後門通道需調整動線"], [_MEETING]),
    ("weekly_summary", "exported", "admin", 8, "學生事務處週報摘要",
     ["完成校外教學申請彙整", "下週召開安全檢討會議"], [_TRIP, _MEETING]),
]

_TYPE_DETAILS: dict[str, tuple[str, str]] = {
    "parent_notice": ("全校家長", "學生事務處承辦人"),
    "activity_record": ("全校師生", "活動承辦教師"),
    "weekly_summary": ("校內同仁", "學生事務處承辦人"),
}

# 各狀態在稽核紀錄中經歷的動作：(動作, 是否由主管執行, 備註)
_AUDIT_STEPS: dict[str, list[tuple[str, bool, str]]] = {
    "draft": [],
    "pending_review": [("submit", False, "")],
    "approved": [("submit", False, ""), ("approve", True, "")],
    "rejected": [
        ("submit", False, ""),
        ("reject", True, "請補上集合時間、回覆期限與聯絡窗口後重新送審。"),
    ],
    "self_confirmed": [("self_confirm", False, "")],
}


def _normalize_query(query: str) -> str:
    """NFKC、小寫後只保留文字與數字。"""
    text = unicodedata.normalize("NFKC", query).lower()
    return "".join(char for char in text if char.isalnum())


def _dumps(value: object) -> str:
    """以保留中文的方式序列化 JSON。"""
    return json.dumps(value, ensure_ascii=False)


def _timestamp(today: date, days_ago: int, minutes: int = 0) -> str:
    """回傳 today 往前 days_ago 天的合成時間。"""
    moment = datetime(today.year, today.month, today.day, 1, tzinfo=timezone.utc)
    moment += timedelta(days=-days_ago, minutes=minutes)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _has_seed(conn: sqlite3.Connection, table: str) -> bool:
    """資料表是否已有合成資料；table 僅接受本模組內的固定字串。"""
    query = f"SELECT 1 FROM {table} WHERE is_seed = 1 LIMIT 1"
    return conn.execute(query).fetchone() is not None


def _seed_documents(conn: sqlite3.Connection, today: date) -> None:
    """以標題判斷，寫入尚不存在的文件。"""
    for doc in DOCUMENTS:
        if conn.execute(
            "SELECT 1 FROM documents WHERE title = ?", (doc["title"],)
        ).fetchone():
            continue
        published = today - timedelta(days=doc["published_days_ago"])
        insert_document(
            conn,
            title=doc["title"],
            category=doc["category"],
            doc_version=doc["doc_version"],
            published_date=published.isoformat(),
            owner_role=doc["owner_role"],
            content=doc["content"],
            is_seed=True,
        )


def _seed_glossary(conn: sqlite3.Connection) -> None:
    """以 source_term 判斷，寫入尚不存在的術語。"""
    conn.executemany(
        "INSERT INTO glossary (source_term, target_term, note) VALUES (?, ?, ?)"
        " ON CONFLICT (source_term) DO NOTHING",
        GLOSSARY,
    )


def _find_citations(
    conn: sqlite3.Connection, sources: list[tuple[str, str]]
) -> list[dict] | None:
    """由原文查出 chunk 組成引文；任一原文找不到（文件已被改寫）時回傳 None。"""
    citations = []
    for number, (title, quote) in enumerate(sources, start=1):
        row = conn.execute(
            "SELECT c.id, c.document_id, c.section_path FROM chunks c"
            " JOIN documents d ON d.id = c.document_id"
            " WHERE d.title = ? AND instr(c.content, ?) > 0"
            " ORDER BY c.chunk_index LIMIT 1",
            (title, quote),
        ).fetchone()
        if row is None:
            return None
        citations.append(
            {
                "id": f"c{number}",
                "chunk_id": row["id"],
                "document_id": row["document_id"],
                "document_title": title,
                "section_path": row["section_path"],
                "quote": quote,
            }
        )
    return citations


def _seed_questions(conn: sqlite3.Connection, today: date) -> None:
    """寫入合成提問，以及連到拒答提問的未解問題。"""
    if _has_seed(conn, "questions"):
        return

    inserted: dict[str, tuple[int, str]] = {}
    for days_ago, role, confidence, query, sources in _QUESTIONS:
        citations = _find_citations(conn, sources)
        if citations is None:
            continue
        answer = [{"text": c["quote"], "citation_ids": [c["id"]]} for c in citations]
        created_at = _timestamp(today, days_ago)
        cursor = conn.execute(
            "INSERT INTO questions (query, confidence, refused, answer_json,"
            " citations_json, role, is_seed, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
            (
                query,
                confidence,
                int(not sources),
                _dumps(answer),
                _dumps(citations),
                role,
                created_at,
            ),
        )
        inserted[query] = (cursor.lastrowid, created_at)

    for query, ask_count, status, note in _UNANSWERED:
        question_id, created_at = inserted[query]
        # 使用者已有相同的未結案問題時不覆寫
        conn.execute(
            "INSERT OR IGNORE INTO unanswered_questions (question_id, query,"
            " normalized_query, ask_count, status, resolution_note,"
            " linked_document_id, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?)",
            (
                question_id,
                query,
                _normalize_query(query),
                ask_count,
                status,
                note,
                created_at,
                created_at,
            ),
        )


def _draft_content(title: str, day: str, audience: str, points: list[str],
                   contact: str) -> str:
    """組出合成草稿的 Markdown 內文。"""
    bullets = "\n".join(f"- {point}" for point in points)
    return (
        f"# {title}\n\n"
        f"- 日期：{day}\n- 對象：{audience}\n\n"
        f"## 事項說明\n\n{bullets}\n\n"
        f"## 聯絡窗口\n\n{contact}"
    )


def _seed_drafts(conn: sqlite3.Connection, today: date) -> None:
    """寫入合成草稿與對應的稽核紀錄。"""
    if _has_seed(conn, "drafts"):
        return

    document_ids = {
        row["title"]: row["id"]
        for row in conn.execute("SELECT id, title FROM documents")
    }
    for draft_type, status, role, days_ago, title, points, sources in _DRAFTS:
        audience, contact = _TYPE_DETAILS[draft_type]
        # 通知預告未來的活動；紀錄與週報記的是已發生的事。
        offset = 14 - days_ago if draft_type == _HIGH_RISK_TYPE else -days_ago
        day = (today + timedelta(days=offset)).isoformat()
        payload = {
            "title": title,
            "date": day,
            "location": "山海示範學校",
            "audience": audience,
            "points": points,
            "contact": contact,
        }
        created_at = _timestamp(today, days_ago, 30)
        steps = _AUDIT_STEPS.get(status)
        if status == "exported":
            released = "approved" if draft_type == _HIGH_RISK_TYPE else "self_confirmed"
            steps = [*_AUDIT_STEPS[released], ("export", False, "")]
        updated_at = _timestamp(today, days_ago, 30 + 10 * len(steps))
        cursor = conn.execute(
            "INSERT INTO drafts (title, draft_type, risk_level, input_payload_json,"
            " content, source_document_ids_json, glossary_replacements_json, status,"
            " created_by_role, is_seed, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)",
            (
                title,
                draft_type,
                "high" if draft_type == _HIGH_RISK_TYPE else "low",
                _dumps(payload),
                _draft_content(title, day, audience, points, contact),
                _dumps([document_ids[t] for t in sources if t in document_ids]),
                _dumps([]),
                status,
                role,
                created_at,
                updated_at,
            ),
        )
        conn.executemany(
            "INSERT INTO audit_log (entity_type, entity_id, action, actor_role,"
            " note, created_at) VALUES ('draft', ?, ?, ?, ?, ?)",
            [
                (
                    cursor.lastrowid,
                    action,
                    "manager" if by_manager else role,
                    note,
                    _timestamp(today, days_ago, 30 + 10 * number),
                )
                for number, (action, by_manager, note) in enumerate(
                    [("create", False, ""), *steps]
                )
            ],
        )


def _seed_events(conn: sqlite3.Connection) -> None:
    """依既有的合成提問與已匯出草稿寫入事件。"""
    if _has_seed(conn, "events"):
        return

    events: list[tuple[str, str, str, str]] = []
    for row in conn.execute(
        "SELECT id, query, role, refused, created_at FROM questions"
        " WHERE is_seed = 1 ORDER BY id"
    ):
        asked = {"question_id": row["id"], "refused": bool(row["refused"])}
        events.append(("question_asked", row["role"], _dumps(asked), row["created_at"]))
        if row["query"] not in _FEEDBACK:
            continue
        rating, saved_minutes = _FEEDBACK[row["query"]]
        feedback: dict[str, object] = {"question_id": row["id"], "rating": rating}
        if rating == "helpful":
            feedback["saved_minutes"] = saved_minutes
        events.append(
            ("answer_feedback", row["role"], _dumps(feedback), row["created_at"])
        )

    for row in conn.execute(
        "SELECT id, created_by_role, updated_at FROM drafts"
        " WHERE is_seed = 1 AND status = 'exported' ORDER BY id"
    ):
        exported = {"draft_id": row["id"], "format": "md", "saved_minutes": 15}
        events.append(
            ("draft_exported", row["created_by_role"], _dumps(exported),
             row["updated_at"])
        )

    conn.executemany(
        "INSERT INTO events (event_type, role, payload_json, is_seed, created_at)"
        " VALUES (?, ?, ?, 1, ?)",
        events,
    )


def _count_rows(conn: sqlite3.Connection) -> dict[str, int]:
    """回傳各資料表目前筆數。"""
    return {
        table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in db.TABLES
    }


def seed(conn: sqlite3.Connection, *, today: date | None = None) -> dict[str, int]:
    """在單一交易中寫入種子資料，回傳各表新增筆數。"""
    today = today or datetime.now(timezone.utc).date()
    with conn:
        # 先取得寫入鎖，避免多個程序同時判斷「尚不存在」
        if not conn.in_transaction:
            conn.execute("BEGIN IMMEDIATE")
        before = _count_rows(conn)
        _seed_documents(conn, today)
        _seed_glossary(conn)
        _seed_questions(conn, today)
        _seed_drafts(conn, today)
        _seed_events(conn)
        after = _count_rows(conn)
    return {table: after[table] - before[table] for table in db.TABLES}


def main() -> None:
    """初始化資料庫、寫入種子資料並印出摘要。"""
    conn = db.connect()
    try:
        db.init_schema(conn)
        added = seed(conn)
    finally:
        conn.close()

    print("種子資料寫入完成，各表新增筆數：")
    for table, count in added.items():
        print(f"  {table}: {count}")


if __name__ == "__main__":
    main()
