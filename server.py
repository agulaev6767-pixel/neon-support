import json
import os
import threading
import requests
from flask import Flask, jsonify, request

app = Flask(__name__)

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
ADMIN_CHAT_ID = os.environ.get("ADMIN_CHAT_ID", "").strip()
TICKETS_FILE = "tickets.json"
LOCK = threading.Lock()


def load_tickets():
    if not os.path.exists(TICKETS_FILE):
        return {}
    try:
        with open(TICKETS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_tickets(data):
    with open(TICKETS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def extract_ticket_id(text):
    if not text:
        return ""
    for token in text.replace(":", " ").replace("#", " ").split():
        if token.startswith("TKT-"):
            return token.strip(".,!?;()[]{}")
    return ""


@app.get("/")
def index():
    return "Neon Dodge Support Server is running", 200


@app.post("/support/send")
def support_send():
    payload = request.get_json(silent=True) or {}
    ticket_id = str(payload.get("ticket_id", "")).strip()
    message = str(payload.get("message", "")).strip()
    meta = str(payload.get("meta", "")).strip()

    if not ticket_id or not message:
        return jsonify({"ok": False, "error": "missing ticket_id or message"}), 400

    with LOCK:
        tickets = load_tickets()
        entry = tickets.setdefault(ticket_id, {"messages": [], "replies": []})
        entry["messages"].append(message)
        save_tickets(tickets)

    if BOT_TOKEN and ADMIN_CHAT_ID:
        tg_text = (
            "🛠 НОВОЕ ОБРАЩЕНИЕ (NEON DODGE)\n"
            f"Тикет: {ticket_id}\n"
            f"{meta}\n"
            "────────────────────────\n"
            f"{message}"
        )
        try:
            requests.post(
                f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                json={"chat_id": ADMIN_CHAT_ID, "text": tg_text},
                timeout=8,
            )
        except Exception:
            pass

    return jsonify({"ok": True, "ticket_id": ticket_id}), 200


@app.get("/support/poll")
def support_poll():
    ticket_id = str(request.args.get("ticket_id", "")).strip()
    if not ticket_id:
        return jsonify({"ok": False, "replies": []}), 400
    with LOCK:
        tickets = load_tickets()
        entry = tickets.get(ticket_id, {})
        replies = entry.get("replies", [])
    return jsonify({"ok": True, "ticket_id": ticket_id, "replies": replies}), 200


@app.post("/webhook")
def telegram_webhook():
    update = request.get_json(silent=True) or {}
    msg = update.get("message") or update.get("edited_message") or {}
    reply_to = msg.get("reply_to_message") or {}
    reply_text = str(msg.get("text", "")).strip()

    if reply_text and reply_to:
        orig_text = str(reply_to.get("text") or reply_to.get("caption") or "")
        ticket_id = extract_ticket_id(orig_text)
        if ticket_id:
            with LOCK:
                tickets = load_tickets()
                entry = tickets.setdefault(ticket_id, {"messages": [], "replies": []})
                entry["replies"].append(reply_text)
                save_tickets(tickets)

    return jsonify({"ok": True}), 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
