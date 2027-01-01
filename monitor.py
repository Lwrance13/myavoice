"""Uptime monitor for MYA Voice: checks /healthz and notifies Telegram on state changes."""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

HEALTH_URL = os.environ.get("HEALTH_URL", "https://jfw8xgww-8090.asse.devtunnels.ms/healthz")
WEB_URL = HEALTH_URL.rsplit("/healthz", 1)[0] + "/"
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
STATE_FILE = ".monitor-state.json"
REMIND_EVERY_S = 3 * 3600
ATTEMPTS, RETRY_WAIT_S = 3, 20
WIB = timezone(timedelta(hours=7))

LABEL = {
    "up": "✅ <b>MYA Voice aktif kembali</b>",
    "ai_down": "⚠️ <b>Mesin AI MYA Voice mati</b>\nWeb masih bisa dibuka, tetapi fitur suara tidak berjalan.",
    "down": "🔴 <b>MYA Voice tidak bisa diakses</b>\nDevbox mati atau layanan web/tunnel berhenti.",
}
FIX = ("\n\n<b>Cara mengaktifkan:</b>\n1. Buka VS Code devbox\n2. Buka terminal, jalankan:\n"
       "<code>cd ~/projects/voiceweb &amp;&amp; ./start.sh</code>\n"
       "Jika devbox sendiri mati, nyalakan dulu dari dashboard ComputeHub.")


def probe() -> str:
    req = urllib.request.Request(HEALTH_URL, headers={
        "X-Tunnel-Skip-AntiPhishing-Page": "true", "User-Agent": "myavoice-monitor"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = json.loads(r.read() or b"{}")
            return "up" if body.get("ai") == "ok" else "ai_down"
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read() or b"{}")
        except ValueError:
            body = {}
        # 503 with a JSON body comes from the gateway itself: web alive, AI engine not.
        return "ai_down" if body.get("web") == "ok" else "down"
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return "down"


def check() -> str:
    # Retries avoid alerting on a single dropped request.
    status = "down"
    for i in range(ATTEMPTS):
        status = probe()
        if status == "up":
            return status
        if i < ATTEMPTS - 1:
            time.sleep(RETRY_WAIT_S)
    return status


def send(text: str) -> None:
    if not TOKEN or not CHAT_ID:
        print("::warning::TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID belum diatur di GitHub Secrets")
        return
    data = json.dumps({"chat_id": CHAT_ID, "text": text, "parse_mode": "HTML",
                       "disable_web_page_preview": True}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/sendMessage", data=data,
                                 headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=20).read()
    except urllib.error.HTTPError as e:
        print(f"::error::Telegram menolak pesan (HTTP {e.code})")
        sys.exit(1)


def fmt(ts: float) -> str:
    return datetime.fromtimestamp(ts, WIB).strftime("%d %b %Y %H:%M WIB")


def duration(seconds: float) -> str:
    m = int(seconds // 60)
    return f"{m // 60} jam {m % 60} menit" if m >= 60 else f"{m} menit"


def main() -> None:
    now = time.time()
    try:
        state = json.load(open(STATE_FILE))
    except (OSError, ValueError):
        state = {}
    status = check()
    prev = state.get("status")
    print(f"status={status} sebelumnya={prev}")

    if os.environ.get("SEND_TEST") == "true":
        send(f"🔔 <b>Tes notifikasi MYA Voice</b>\nStatus saat ini: <b>{status}</b>\n{fmt(now)}\n{WEB_URL}")

    if status != prev:
        since = state.get("since", now)
        if status == "up" and prev is not None:
            send(f"{LABEL['up']}\nSempat bermasalah selama {duration(now - since)}.\n{WEB_URL}")
        elif status != "up":
            send(f"{LABEL[status]}\nTerdeteksi: {fmt(now)}{FIX}\n\n{WEB_URL}")
        state = {"status": status, "since": now, "last_alert": now}
    elif status != "up" and now - state.get("last_alert", 0) >= REMIND_EVERY_S:
        send(f"⏰ <b>Pengingat:</b> {LABEL[status]}\nSudah {duration(now - state['since'])} "
             f"(sejak {fmt(state['since'])}).{FIX}")
        state["last_alert"] = now

    json.dump(state, open(STATE_FILE, "w"))


if __name__ == "__main__":
    main()
