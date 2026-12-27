import os
import time
import ydb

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


def save_user_on_start(user_id: int, username: str = "", first_name: str = ""):
    pool = get_pool()
    now_us = int(time.time() * 1_000_000)

    def _callee(session):
        query = """
            DECLARE $user_id AS Int64;
            DECLARE $username AS Utf8;
            DECLARE $first_name AS Utf8;
            DECLARE $now AS Timestamp;

            $existing_created_at = (
                SELECT created_at FROM users WHERE user_id = $user_id
            );

            UPSERT INTO users (user_id, username, first_name, created_at, last_seen_at)
            VALUES (
                $user_id,
                $username,
                $first_name,
                COALESCE($existing_created_at, $now),
                $now
            );
        """
        prepared = session.prepare(query)
        session.transaction(ydb.SerializableReadWrite()).execute(
            prepared,
            {
                "$user_id": user_id,
                "$username": username or "",
                "$first_name": first_name or "",
                "$now": now_us,
            },
            commit_tx=True,
        )

    try:
        pool.retry_operation_sync(_callee)
        print(f"YDB OK: saved user_id={user_id}")
    except Exception as e:
        print(f"YDB ERROR: {type(e).__name__}: {e}")
        raise
