"""Отправка заявок в Yandex Message Queue (SQS-совместимый API)."""

import json
import os

YMQ_QUEUE_URL = os.getenv("YMQ_QUEUE_URL", "")
YMQ_ENDPOINT = "https://message-queue.api.cloud.yandex.net"

_client = None


def _get_client():
    """Ключи берутся из AWS_ACCESS_KEY_ID и AWS_SECRET_ACCESS_KEY."""
    global _client
    if _client is None:
        import boto3
        from botocore.config import Config

        _client = boto3.client(
            "sqs",
            endpoint_url=YMQ_ENDPOINT,
            region_name="ru-central1",
            config=Config(
                connect_timeout=2,
                read_timeout=3,
                retries={"total_max_attempts": 2},
            ),
        )
    return _client


def push_lead_to_queue(lead: dict) -> bool:
    """Кладёт заявку в очередь. Возвращает False, если отправить не удалось."""
    if not YMQ_QUEUE_URL:
        print("YMQ ERROR: YMQ_QUEUE_URL is empty")
        return False

    try:
        _get_client().send_message(
            QueueUrl=YMQ_QUEUE_URL,
            MessageBody=json.dumps(lead, ensure_ascii=False),
        )
    except Exception as e:
        print(f"YMQ ERROR: {type(e).__name__}: {e}")
        return False

    print(f"YMQ OK: queued lead_id={lead.get('id')}")
    return True
