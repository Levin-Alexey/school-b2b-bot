import json
import os
import urllib.request
import urllib.error

LEAD_HANDLER_URL = os.environ.get("LEAD_HANDLER_URL", "").rstrip("/")
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "")


def handler(event, context):
    if not LEAD_HANDLER_URL or not WEBHOOK_SECRET:
        raise RuntimeError("LEAD_HANDLER_URL or WEBHOOK_SECRET is not set")

    url = f"{LEAD_HANDLER_URL}?route=tg-edu"

    for msg in event.get("messages") or []:
        body_raw = (msg.get("details") or {}).get("message", {}).get("body", "{}")
        lead = json.loads(body_raw)

        # Формируем ровно те ключи, которые ждёт normalize_lead для tg-edu
        payload = {
            "user-name": lead.get("name", ""),
            "user-email": lead.get("contact", ""),
            "user-message": lead.get("description", ""),
            "source": lead.get("source", "tg-bot-edu"),
        }

        req = urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "X-Webhook-Secret": WEBHOOK_SECRET,
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                print(f"WORKER OK | status={resp.status} | lead_id={lead.get('id')}")
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            print(f"WORKER HTTP ERROR | {e.code} | {err_body}")
            raise  # YMQ вернёт сообщение в очередь и повторит попытку

    return {"statusCode": 200, "body": "ok"}
