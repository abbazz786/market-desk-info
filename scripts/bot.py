"""Market Desk Telegram commands.

Runs inside the same GitHub Action as the alerts. After the alert check it
listens to Telegram for about 12 minutes and answers commands straight away:
  /price  /mood  /next  /summary  /help
It only answers the owner's chat (TELEGRAM_CHAT_ID). Anyone else is told the
bot is private and pointed to the repo so they can run their own copy.

Each run it also sets the bot's command menu and description.
Standard library only.
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check  # noqa: E402

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
OWNER = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
LISTEN_SECONDS = int(os.environ.get("BOT_LISTEN_SECONDS", "720"))
REPO_URL = "https://github.com/abbazz786/market-desk-info"
SITE_URL = "https://abbazz786.github.io/market-desk-info/"

COMMANDS = [
    ("price", "Prices now: shares, crypto, gold, pound"),
    ("mood", "Market mood, 0 to 100"),
    ("next", "Coming big dates"),
    ("summary", "Full summary now"),
    ("help", "What this bot can do"),
]


def api(method, params=None, timeout=40):
    data = urllib.parse.urlencode(params or {}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}", data=data)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def reply(chat_id, text):
    try:
        api("sendMessage", {"chat_id": chat_id, "text": text, "parse_mode": "HTML",
                            "disable_web_page_preview": "true"})
    except Exception as e:
        print("reply failed:", type(e).__name__)


def setup_profile():
    try:
        api("setMyCommands", {"commands": json.dumps([{"command": c, "description": d} for c, d in COMMANDS])})
        api("setMyShortDescription", {"short_description":
            "UK & US shares, crypto, gold and the pound: price alerts, big dates and a morning summary."})
        api("setMyDescription", {"description":
            "Market Desk sends alerts for big price moves, warnings before Fed and Bank of England dates, "
            "a weekday morning summary and market mood extremes.\n\nCommands: /price /mood /next /summary\n\n"
            "Information only, not financial advice."})
        print("bot menu and description set")
    except Exception as e:
        print("profile setup failed:", type(e).__name__)


def snapshot():
    """Fresh crypto and gold; stocks from the last alert check (saves Twelve Data credits)."""
    cfg = check.load("config.json", {})
    latest = check.load("data/latest.json", {})
    coins, glob = latest.get("coins", {}), latest.get("global", {})
    try:
        coins = check.fetch_coins(cfg)
        glob = check.fetch_global()
    except Exception as e:
        print("fresh crypto failed, using last saved:", type(e).__name__)
    state = check.load("data/state.json", {})
    stocks = latest.get("stocks", {})
    m = check.mood(state.get("spy_hist", []), glob, coins)
    return cfg, coins, glob, stocks, m, latest


def price_text():
    cfg, coins, glob, stocks, m, latest = snapshot()
    lines = ["💷 <b>Prices now</b>"]
    for s in cfg["stocks"]:
        q = stocks.get(s["symbol"])
        if q:
            lines.append(f"{s['name']}: {check.money(q['price'])} ({check.pct(q['chg_24h'])})")
    if not stocks:
        lines.append("<i>Shares and the pound need a TWELVE_DATA_KEY secret.</i>")
    for c in cfg["coins"]:
        q = coins.get(c["id"])
        if q:
            lines.append(f"{c['name']}: {check.money(q['price'])} ({check.pct(q['chg_24h'])})")
    if glob:
        lines.append(f"Whole crypto market: {check.pct(glob['chg_24h'])} in 24h")
    lines.append(f"\nShares as of {latest.get('updated_uk', '-')} UK · crypto live")
    return "\n".join(lines)


def mood_text():
    _, _, _, _, m, _ = snapshot()
    if not m:
        return "Mood isn't available right now. Try again in a few minutes."
    lines = [f"🧭 <b>Market mood: {m['score']:.0f}/100 · {m['label']}</b>"]
    for n, v in m["parts"]:
        lines.append(f"• {n}: {v:.0f}")
    lines.append("\n0 = extreme fear, 100 = extreme greed.")
    return "\n".join(lines)


def next_text():
    events = check.load("data/events.json", [])
    today = datetime.now(check.UK).date()
    up = [e for e in events if date.fromisoformat(e["date"]) >= today][:6]
    if not up:
        return "No dates saved yet. Add next year's dates to data/events.json."
    lines = ["📅 <b>Coming up</b> (UK time)"]
    for e in up:
        d = date.fromisoformat(e["date"])
        days = (d - today).days
        when = "today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days"
        flag = " 🔴" if e.get("importance") == "High" else ""
        lines.append(f"• {d.strftime('%a %-d %b')} {e.get('time_uk', '')} – {e['title']}{flag} ({when})")
    return "\n".join(lines)


def help_text():
    return ("👋 <b>Market Desk</b>\n\n"
            "/price – prices now\n/mood – market mood\n/next – coming big dates\n/summary – everything at once\n\n"
            "Alerts arrive by themselves: big moves, 5 and 1 days before big dates, 07:30 weekday summary "
            f"and mood extremes.\n\nWebsite: {SITE_URL}\nInformation only, not financial advice.")


def handle(msg):
    chat_id = str(msg.get("chat", {}).get("id", ""))
    text = (msg.get("text") or "").strip().lower()
    if not text:
        return
    if text.startswith("/"):
        cmd = text.split()[0].split("@")[0][1:]
    else:  # plain words work too: "price", "morning summary", "what's the mood?"
        words = text.replace("?", " ").replace(",", " ").split()
        cmd = next((c for k, c in [("summary", "summary"), ("price", "price"), ("prices", "price"),
                                   ("mood", "mood"), ("next", "next"), ("dates", "next"), ("date", "next"),
                                   ("help", "help"), ("hi", "help"), ("hello", "help"), ("salam", "help")]
                    if k in words), "unknown")
    if chat_id != OWNER:
        reply(chat_id, "This Market Desk bot is private. You can run your own free copy: " + REPO_URL)
        return
    answers = {"price": price_text, "prices": price_text, "mood": mood_text, "next": next_text,
               "dates": next_text, "help": help_text, "start": help_text}
    if cmd == "summary":
        reply(chat_id, price_text() + "\n\n" + mood_text() + "\n\n" + next_text())
    elif cmd in answers:
        reply(chat_id, answers[cmd]())
    else:
        reply(chat_id, "I don't know that one. Try /price, /mood, /next or /summary.")


def main():
    if not TOKEN or not OWNER:
        print("no Telegram secrets, skipping bot")
        return
    setup_profile()
    try:
        api("deleteWebhook")
    except Exception:
        pass
    end = time.time() + LISTEN_SECONDS
    offset = None
    handled = 0
    while time.time() < end:
        wait = int(min(30, max(1, end - time.time())))
        params = {"timeout": wait, "allowed_updates": json.dumps(["message"])}
        if offset is not None:
            params["offset"] = offset
        try:
            res = api("getUpdates", params, timeout=wait + 15)
        except Exception as e:
            print("getUpdates failed:", type(e).__name__)
            time.sleep(5)
            continue
        for u in res.get("result", []):
            offset = u["update_id"] + 1
            if "message" in u:
                handle(u["message"])
                handled += 1
    if offset is not None:  # mark everything as read so the next run doesn't answer twice
        try:
            api("getUpdates", {"offset": offset, "timeout": 0})
        except Exception:
            pass
    print(f"bot listened {LISTEN_SECONDS}s, handled {handled} message(s)")


if __name__ == "__main__":
    main()
