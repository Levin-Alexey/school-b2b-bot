import json
import os
import time
import uuid
import ydb
import ydb.iam

YDB_ENDPOINT = os.getenv(
    "YDB_ENDPOINT",
    "grpcs://ydb.serverless.yandexcloud.net:2135",
)
YDB_DATABASE = os.getenv(
    "YDB_DATABASE",
    "/ru-central1/b1g1qhtmf6qsmajebds6/etn0lt9mq5jnl3rektnj",
)

_driver = None
_pool = None


def get_pool():
    global _driver, _pool
    if _pool is not None:
        return _pool

    _driver = ydb.Driver(
        endpoint=YDB_ENDPOINT,
        database=YDB_DATABASE,
        credentials=ydb.iam.MetadataUrlCredentials(),
    )
    _driver.wait(fail_fast=True, timeout=5)
    _pool = ydb.SessionPool(_driver)
    return _pool


def _now_us() -> int:
    return int(time.time() * 1_000_000)


# --- Пользователи (/start) ---

def save_user_on_start(user_id: int, username: str = "", first_name: str = ""):
    now_us = _now_us()

    def _callee(session):
        select_q = session.prepare("""
            DECLARE $user_id AS Int64;
            SELECT created_at FROM users WHERE user_id = $user_id LIMIT 1;
        """)
        tx = session.transaction(ydb.SerializableReadWrite())
        res = tx.execute(select_q, {"$user_id": user_id}, commit_tx=False)
        rows = res[0].rows if res else []
        created_at = rows[0].created_at if rows and rows[0].created_at is not None else now_us

        upsert_q = session.prepare("""
            DECLARE $user_id AS Int64;
            DECLARE $username AS Utf8;
            DECLARE $first_name AS Utf8;
            DECLARE $created_at AS Timestamp;
            DECLARE $last_seen_at AS Timestamp;

            UPSERT INTO users (user_id, username, first_name, created_at, last_seen_at)
            VALUES ($user_id, $username, $first_name, $created_at, $last_seen_at);
        """)
        tx.execute(
            upsert_q,
            {
                "$user_id": user_id,
                "$username": username or "",
                "$first_name": first_name or "",
                "$created_at": created_at,
                "$last_seen_at": now_us,
            },
            commit_tx=True,
        )

    try:
        get_pool().retry_operation_sync(_callee)
        print(f"YDB OK: saved user_id={user_id}")
    except Exception as e:
        print(f"YDB ERROR (save_user_on_start): {type(e).__name__}: {e}")


# --- Состояния диалога (FSM: user_states) ---

def get_state(user_id: int) -> tuple[str, dict]:
    """Возвращает (state, data_dict). Если записи нет — ('', {})."""

    def _callee(session):
        query = session.prepare("""
            DECLARE $user_id AS Int64;
            SELECT state, data FROM user_states WHERE user_id = $user_id LIMIT 1;
        """)
        res = session.transaction(ydb.SerializableReadWrite()).execute(
            query,
            {"$user_id": user_id},
            commit_tx=True,
        )
        rows = res[0].rows if res else []
        if not rows:
            return "", {}
        row = rows[0]
        state = row.state or ""
        try:
            data = json.loads(row.data) if row.data else {}
        except json.JSONDecodeError:
            data = {}
        return state, data

    try:
        return get_pool().retry_operation_sync(_callee)
    except Exception as e:
        print(f"YDB ERROR (get_state): {type(e).__name__}: {e}")
        return "", {}


def set_state(user_id: int, state: str, data: dict | None = None) -> bool:
    """Сохраняет текущий шаг диалога и накопленные ответы."""
    now_us = _now_us()
    data_json = json.dumps(data or {}, ensure_ascii=False)

    def _callee(session):
        query = session.prepare("""
            DECLARE $user_id AS Int64;
            DECLARE $state AS Utf8;
            DECLARE $data AS Utf8;
            DECLARE $updated_at AS Timestamp;

            UPSERT INTO user_states (user_id, state, data, updated_at)
            VALUES ($user_id, $state, $data, $updated_at);
        """)
        session.transaction(ydb.SerializableReadWrite()).execute(
            query,
            {
                "$user_id": user_id,
                "$state": state,
                "$data": data_json,
                "$updated_at": now_us,
            },
            commit_tx=True,
        )

    try:
        get_pool().retry_operation_sync(_callee)
        return True
    except Exception as e:
        print(f"YDB ERROR (set_state): {type(e).__name__}: {e}")
        return False


def clear_state(user_id: int):
    """Очищает состояние пользователя (при /start, отмене или после заявки)."""

    def _callee(session):
        query = session.prepare("""
            DECLARE $user_id AS Int64;
            DELETE FROM user_states WHERE user_id = $user_id;
        """)
        session.transaction(ydb.SerializableReadWrite()).execute(
            query,
            {"$user_id": user_id},
            commit_tx=True,
        )

    try:
        get_pool().retry_operation_sync(_callee)
    except Exception as e:
        print(f"YDB ERROR (clear_state): {type(e).__name__}: {e}")


# --- Заявки (leads) ---

def save_lead(
    user_id: int,
    name: str,
    contact: str,
    description: str,
    status: str = "queued",
) -> str:
    """Сохраняет заявку в таблицу leads и возвращает её UUID."""
    lead_id = str(uuid.uuid4())
    now_us = _now_us()

    def _callee(session):
        query = session.prepare("""
            DECLARE $id AS Utf8;
            DECLARE $user_id AS Int64;
            DECLARE $name AS Utf8;
            DECLARE $contact AS Utf8;
            DECLARE $description AS Utf8;
            DECLARE $status AS Utf8;
            DECLARE $created_at AS Timestamp;

            UPSERT INTO leads (id, user_id, name, contact, description, status, created_at)
            VALUES ($id, $user_id, $name, $contact, $description, $status, $created_at);
        """)
        session.transaction(ydb.SerializableReadWrite()).execute(
            query,
            {
                "$id": lead_id,
                "$user_id": user_id,
                "$name": name,
                "$contact": contact,
                "$description": description,
                "$status": status,
                "$created_at": now_us,
            },
            commit_tx=True,
        )

    try:
        get_pool().retry_operation_sync(_callee)
        print(f"YDB OK: saved lead_id={lead_id}")
        return lead_id
    except Exception as e:
        print(f"YDB ERROR (save_lead): {type(e).__name__}: {e}")
        raise

def get_topic_thread(source: str, user_id: int) -> int | None:
    """Возвращает thread_id топика пользователя или None."""

    def _callee(session):
        query = session.prepare("""
            DECLARE $source AS Utf8;
            DECLARE $user_id AS Int64;
            SELECT thread_id FROM user_topics
            WHERE source = $source AND user_id = $user_id
            LIMIT 1;
        """)
        res = session.transaction(ydb.SerializableReadWrite()).execute(
            query,
            {"$source": source, "$user_id": user_id},
            commit_tx=True,
        )
        rows = res[0].rows if res else []
        return int(rows[0].thread_id) if rows else None

    try:
        return get_pool().retry_operation_sync(_callee)
    except Exception as e:
        print(f"YDB ERROR (get_topic_thread): {type(e).__name__}: {e}")
        return None


def save_topic_thread(source: str, user_id: int, thread_id: int):
    """Сохраняет или обновляет связку (source, user_id) -> thread_id."""
    now_us = _now_us()

    def _callee(session):
        query = session.prepare("""
            DECLARE $source AS Utf8;
            DECLARE $user_id AS Int64;
            DECLARE $thread_id AS Int64;
            DECLARE $updated_at AS Timestamp;

            UPSERT INTO user_topics (source, user_id, thread_id, updated_at)
            VALUES ($source, $user_id, $thread_id, $updated_at);
        """)
        session.transaction(ydb.SerializableReadWrite()).execute(
            query,
            {
                "$source": source,
                "$user_id": user_id,
                "$thread_id": int(thread_id),
                "$updated_at": now_us,
            },
            commit_tx=True,
        )

    try:
        get_pool().retry_operation_sync(_callee)
    except Exception as e:
        print(f"YDB ERROR (save_topic_thread): {type(e).__name__}: {e}")


def get_user_by_thread(source: str, thread_id: int) -> int | None:
    """По thread_id топика находит user_id для пересылки ответа админа."""

    def _callee(session):
        query = session.prepare("""
            DECLARE $source AS Utf8;
            DECLARE $thread_id AS Int64;
            SELECT user_id FROM user_topics VIEW idx_source_thread
            WHERE source = $source AND thread_id = $thread_id
            LIMIT 1;
        """)
        res = session.transaction(ydb.SerializableReadWrite()).execute(
            query,
            {"$source": source, "$thread_id": int(thread_id)},
            commit_tx=True,
        )
        rows = res[0].rows if res else []
        return int(rows[0].user_id) if rows else None

    try:
        return get_pool().retry_operation_sync(_callee)
    except Exception as e:
        print(f"YDB ERROR (get_user_by_thread): {type(e).__name__}: {e}")
        return None
