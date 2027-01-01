"""Market Desk alert checker.

Runs on GitHub Actions every 15 minutes. It fetches prices, works out the
market mood, writes data/latest.json for the website and sends Telegram
alerts for big price moves, big dates, the morning summary and mood extremes.

Secrets it reads (set them in GitHub > Settings > Secrets and variables > Actions):
  TELEGRAM_BOT_TOKEN  - from @BotFather
  TELEGRAM_CHAT_ID    - your chat id
  TWELVE_DATA_KEY     - free key from twelvedata.com (stocks and the pound; optional)

Run with --test to send one test message and stop.
Uses only the Python standard library.
"""
import json
import math
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
UK = ZoneInfo("Europe/London")


def load(name, default):
    try:
        with open(os.path.join(ROOT, name)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(name, obj):
    with open(os.path.join(ROOT, name), "w") as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)
        f.write("\n")


def get_json(url, params=None):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "market-desk-info", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


# ---------- data sources ----------

def fetch_coins(cfg):
    ids = ",".join(c["id"] for c in cfg["coins"])
    rows = get_json("https://api.coingecko.com/api/v3/coins/markets", {
        "vs_currency": "usd", "ids": ids, "sparkline": "true",
        "price_change_percentage": "24h,7d"})
    out = {}
    for r in rows:
        out[r["id"]] = {
            "price": r.get("current_price"),
            "chg_24h": r.get("price_change_percentage_24h") or 0.0,
            "chg_7d": r.get("price_change_percentage_7d_in_currency") or 0.0,
            "spark": [round(x, 6) for x in (r.get("sparkline_in_7d") or {}).get("price", [])[::4]],
        }
    return out


def fetch_global():
    g = get_json("https://api.coingecko.com/api/v3/global")["data"]
    return {
        "total_cap_usd": g["total_market_cap"]["usd"],
        "chg_24h": g.get("market_cap_change_percentage_24h_usd") or 0.0,
        "btc_dominance": g["market_cap_percentage"]["btc"],
    }


def fetch_stocks(cfg, key):
    if not key:
        return {}
    syms = ",".join(s["symbol"] for s in cfg["stocks"])
    res = get_json("https://api.twelvedata.com/quote", {"symbol": syms, "apikey": key})
    if len(cfg["stocks"]) == 1:
        res = {cfg["stocks"][0]["symbol"]: res}
    out = {}
    for s in cfg["stocks"]:
        q = res.get(s["symbol"]) or {}
        if q.get("status") == "error" or "close" not in q:
            continue
        out[s["symbol"]] = {
            "price": float(q["close"]),
            "chg_24h": float(q.get("percent_change") or 0),
            "market_open": bool(q.get("is_market_open")),
            "as_of": q.get("datetime"),
        }
    return out


def fetch_spy_history(key):
    if not key:
        return []
    r = get_json("https://api.twelvedata.com/time_series",
                 {"symbol": "SPY", "interval": "1day", "outputsize": 60, "apikey": key})
    vals = r.get("values") or []
    return [float(v["close"]) for v in reversed(vals)]


# ---------- maths ----------

def rsi(closes, n=14):
    if len(closes) <= n:
        return None
    g = l = 0.0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]
        g += max(d, 0); l += max(-d, 0)
    g /= n; l /= n
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        g = (g * (n - 1) + max(d, 0)) / n
        l = (l * (n - 1) + max(-d, 0)) / n
    return 100.0 if l == 0 else 100 - 100 / (1 + g / l)


def clamp(v):
    return max(0.0, min(100.0, v))


def scale(v, lo, hi):
    return clamp((v - lo) / (hi - lo) * 100)


def mood(spy_hist, glob, coins):
    parts = []
    if len(spy_hist) >= 50:
        r = rsi(spy_hist)
        ma50 = sum(spy_hist[-50:]) / 50
        parts.append(("S&P 500 momentum (RSI)", clamp(r)))
        parts.append(("S&P 500 vs 50-day average", scale((spy_hist[-1] / ma50 - 1) * 100, -5, 5)))
    if glob:
        parts.append(("Crypto market, 24 hours", scale(glob["chg_24h"], -5, 5)))
    if "bitcoin" in coins:
        parts.append(("Bitcoin, 7 days", scale(coins["bitcoin"]["chg_7d"], -15, 15)))
    if coins:
        up = sum(1 for c in coins.values() if c["chg_24h"] > 0)
        parts.append(("Share of coins rising", up / len(coins) * 100))
    if not parts:
        return None
    score = sum(p[1] for p in parts) / len(parts)
    label = ("Extreme fear" if score < 25 else "Fear" if score < 45 else "Neutral" if score <= 55
             else "Greed" if score <= 75 else "Extreme greed")
    return {"score": round(score, 1), "label": label, "parts": [[n, round(v, 1)] for n, v in parts]}


# ---------- telegram ----------

def send(text):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        print("[no Telegram secrets] would send:\n" + text)
        return False
    body = urllib.parse.urlencode({"chat_id": chat, "text": text, "parse_mode": "HTML",
                                   "disable_web_page_preview": "true"}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=body)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode()).get("ok", False)
    except Exception as e:  # never print the token
        print("Telegram send failed:", type(e).__name__)
        return False


def pct(v):
    return f"{'+' if v > 0 else '−' if v < 0 else ''}{abs(v):.2f}%"


def money(v):
    return f"${v:,.2f}" if v >= 1 else f"${v:.4f}"


# ---------- main ----------

def main():
    cfg = load("config.json", {})
    if "--test" in sys.argv:
        ok = send("✅ <b>Market Desk</b> is connected. You'll get your market alerts here.")
        print("sent" if ok else "not sent")
        return

    key = os.environ.get("TWELVE_DATA_KEY", "").strip()
    now = datetime.now(UK)
    today = now.date().isoformat()
    state = load("data/state.json", {})
    if state.get("day") != today:
        state = {"day": today, "moves": {}, "dates_sent": state.get("dates_sent", []),
                 "morning_sent": state.get("morning_sent"), "mood_zone": state.get("mood_zone"),
                 "spy_hist": state.get("spy_hist", []), "spy_hist_day": state.get("spy_hist_day")}
    errors = []

    coins, glob, stocks = {}, {}, {}
    try:
        coins = fetch_coins(cfg)
    except Exception as e:
        errors.append(f"CoinGecko coins: {type(e).__name__}")
    try:
        glob = fetch_global()
    except Exception as e:
        errors.append(f"CoinGecko global: {type(e).__name__}")
    try:
        stocks = fetch_stocks(cfg, key)
    except Exception as e:
        errors.append(f"Twelve Data quotes: {type(e).__name__}")
    if key and state.get("spy_hist_day") != today:   # one history call a day
        try:
            h = fetch_spy_history(key)
            if h:
                state["spy_hist"], state["spy_hist_day"] = h, today
        except Exception as e:
            errors.append(f"Twelve Data history: {type(e).__name__}")
    spy_hist = list(state.get("spy_hist", []))
    if spy_hist and "SPY" in stocks and stocks["SPY"]["market_open"]:
        spy_hist = spy_hist[1:] + [stocks["SPY"]["price"]]   # add today's live price
    m = mood(spy_hist, glob, coins)

    events = load("data/events.json", [])
    upcoming = [e for e in events if e["date"] >= today][:8]
    alerts = cfg.get("alerts", {})
    sent_log = load("data/alerts_log.json", [])
    out_msgs = []

    # 1. big price moves: alert each time a move passes 1x, 2x, 3x... its threshold today
    if alerts.get("price_moves", True):
        items = [(s["symbol"], s["name"], s["move_pct"], stocks.get(s["symbol"])) for s in cfg["stocks"]]
        items += [(c["id"], c["name"], c["move_pct"], coins.get(c["id"])) for c in cfg["coins"]]
        for sid, name, th, q in items:
            if not q or not th:
                continue
            chg = q["chg_24h"]
            level = int(abs(chg) // th) * (1 if chg > 0 else -1)
            prev = state["moves"].get(sid, 0)
            if level != 0 and abs(level) > abs(prev) and (prev == 0 or (level > 0) == (prev > 0)):
                arrow = "🟢 up" if chg > 0 else "🔴 down"
                out_msgs.append(f"⚡ <b>{name}</b> is {arrow} {pct(chg)} in 24 hours, now {money(q['price'])}.")
                state["moves"][sid] = level
            elif level == 0 or (prev and (level > 0) != (prev > 0)):
                state["moves"][sid] = level

    # 2. big dates coming
    if alerts.get("big_dates", True) and now.hour >= 7:
        for e in events:
            if e.get("importance") not in cfg.get("big_dates_importance", ["High"]):
                continue
            days = (date.fromisoformat(e["date"]) - now.date()).days
            tag = f"{e['id']}:{days}"
            if days in cfg.get("big_dates_days_before", [5, 1]) and tag not in state["dates_sent"]:
                when = "tomorrow" if days == 1 else f"in {days} days"
                d = date.fromisoformat(e["date"]).strftime("%a %-d %b")
                out_msgs.append(f"📅 <b>{e['title']}</b> {when} ({d}, {e.get('time_uk', '')} UK).\n{e.get('why', '')}")
                state["dates_sent"].append(tag)
        state["dates_sent"] = state["dates_sent"][-200:]

    # 3. mood extremes
    if alerts.get("mood_extremes", True) and m:
        zone = ("fear" if m["score"] < cfg.get("mood_fear_below", 25)
                else "greed" if m["score"] > cfg.get("mood_greed_above", 75) else "normal")
        if zone != "normal" and zone != state.get("mood_zone"):
            word = "EXTREME FEAR 😨" if zone == "fear" else "EXTREME GREED 🤑"
            out_msgs.append(f"🧭 Market mood has reached <b>{word}</b>: {m['score']:.0f}/100. "
                            "Markets often swing hard at extremes. This is not advice.")
        state["mood_zone"] = zone

    # 4. morning summary
    hh, mm = map(int, cfg.get("morning_summary_time_uk", "07:30").split(":"))
    due = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    weekday_ok = now.weekday() < 5 or not cfg.get("morning_summary_weekdays_only", True)
    if (alerts.get("morning_summary", True) and weekday_ok and state.get("morning_sent") != today
            and due <= now < due + timedelta(hours=2)):
        lines = [f"☀️ <b>Market Desk · {now.strftime('%a %-d %b')}</b>"]
        if m:
            lines.append(f"Mood: <b>{m['score']:.0f}/100 · {m['label']}</b>")
        for s in cfg["stocks"]:
            q = stocks.get(s["symbol"])
            if q:
                lines.append(f"{s['name']}: {money(q['price'])} ({pct(q['chg_24h'])})")
        for c in cfg["coins"]:
            q = coins.get(c["id"])
            if q:
                lines.append(f"{c['name']}: {money(q['price'])} ({pct(q['chg_24h'])})")
        if glob:
            lines.append(f"Whole crypto market: {pct(glob['chg_24h'])} in 24h")
        nxt = [e for e in upcoming if e.get("importance") == "High"][:3]
        if nxt:
            lines.append("\nComing up:")
            for e in nxt:
                d = date.fromisoformat(e["date"]).strftime("%a %-d %b")
                lines.append(f"• {d} {e.get('time_uk', '')} – {e['title']}")
        if not key:
            lines.append("\n(Add a TWELVE_DATA_KEY secret to include stocks and the pound.)")
        lines.append("\nNot financial advice.")
        out_msgs.append("\n".join(lines))
        state["morning_sent"] = today

    for msg in out_msgs:
        send(msg)
        sent_log.append({"time": now.strftime("%Y-%m-%d %H:%M"), "text": msg})
    sent_log = sent_log[-30:]

    latest = {
        "updated_uk": now.strftime("%Y-%m-%d %H:%M"),
        "mood": m, "stocks": stocks, "coins": coins, "global": glob,
        "names": {**{s["symbol"]: s["name"] for s in cfg["stocks"]}, **{c["id"]: c["name"] for c in cfg["coins"]}},
        "upcoming": upcoming, "errors": errors, "has_stock_key": bool(key),
    }
    save("data/latest.json", latest)
    save("data/state.json", state)
    save("data/alerts_log.json", sent_log)
    print(f"ok · mood {m['score'] if m else '-'} · {len(out_msgs)} alert(s) · errors: {errors or 'none'}")


if __name__ == "__main__":
    main()
