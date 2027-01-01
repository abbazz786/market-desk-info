# Market Desk

**🌐 Live site: https://abbazz786.github.io/market-desk-info/**

Free, open-source market dashboard and Telegram alerts for UK & US shares, crypto, gold and the pound. Star ⭐ the repo if it's useful, and [contributions are welcome](CONTRIBUTING.md).

**Want your own alerts?** Press **Fork** (top right), then follow the setup below with your own Telegram bot. Alerts go only to the person whose secrets are set, so forks never message anyone else.

A free website and Telegram alert bot for UK & US shares, crypto, gold and the pound.
GitHub runs a check every 15 minutes, updates the website and sends Telegram alerts for:

| Alert | When it fires |
|---|---|
| ⚡ Big price moves | A 24-hour move bigger than the level set in `config.json` (e.g. Bitcoin 5%, S&P 500 1.5%). It fires again at 2×, 3×… the level, and at most once per level per day. |
| 📅 Big dates coming | Fed, Bank of England, US/UK inflation and jobs dates: 5 days before and 1 day before. |
| ☀️ Morning summary | Weekdays at 07:30 UK time: mood, prices and the next three big dates. |
| 🧭 Mood extremes | When market mood falls below 25 (extreme fear) or rises above 75 (extreme greed). |

Nothing here is financial advice.

## Telegram commands
Send these to your bot any time:

| Command | What you get |
|---|---|
| `/price` | Shares, crypto, gold and the pound now |
| `/mood` | Market mood (0–100) and what's driving it |
| `/next` | The next big dates |
| `/summary` | All of the above |

The bot listens for about 12 minutes of every 15-minute run, so replies are usually instant. If GitHub starts a run late, a reply can take a few minutes. It only answers the owner's chat.

## Setup (about 10 minutes, all free)

### 1. Make a Telegram bot
1. In Telegram, open **@BotFather** and send `/newbot`. Pick a name. BotFather replies with a **token**. Keep it private.
2. Open your new bot and press **Start** (send it any message).
3. To get your **chat id**, open **@userinfobot** in Telegram and press Start. It replies with your id (a number).

### 2. Optional: free Twelve Data key (for stocks and the pound)
Sign up at twelvedata.com and copy your API key. Without it, the bot still works for crypto, gold, dates and mood.

### 3. Add the secrets to this repo
Repo → **Settings → Secrets and variables → Actions → New repository secret**. Add:

| Name | Value |
|---|---|
| `TELEGRAM_BOT_TOKEN` | the token from BotFather |
| `TELEGRAM_CHAT_ID` | your chat id |
| `TWELVE_DATA_KEY` | your Twelve Data key (optional) |

Secrets are never shown in the code or on the website.

### 4. Turn it on
1. Repo → **Actions** tab → if asked, press **I understand my workflows, enable them**.
2. Open **Market alerts** → **Run workflow** → tick **Only send a test message** → Run. You should get a ✅ message in Telegram.
3. Run it once more without the tick to fill the website. After that it runs by itself every 15 minutes.

### 5. The website
Repo → **Settings → Pages** → Source: **Deploy from a branch**, Branch: `main`, folder `/ (root)`.
Your site appears at `https://<your-username>.github.io/market-desk-info/`.

## Change the alerts
Edit `config.json` on GitHub (pencil icon):
- `move_pct`: the % move that triggers an alert for each market
- `alerts`: set any of them to `false` to switch it off
- `morning_summary_time_uk`, `big_dates_days_before`, `mood_fear_below`, `mood_greed_above`
- Add coins by their CoinGecko id (e.g. `"dogecoin"`), or stocks by symbol (e.g. `"AAPL"`)

Dates live in `data/events.json` (Dec 2026 – Dec 2027). Add next year's dates there when they're published.

## Good to know
- GitHub's timer can run a few minutes late at busy times, so alerts are near-live, not to the second.
- GitHub pauses scheduled runs if a repo has no activity for 60 days. The bot's own data updates normally keep it active; if it stops, press **Run workflow** once.
- Free limits: 96 checks a day use about 390 of Twelve Data's 800 daily credits. CoinGecko needs no key.

## Files
- `index.html`: the website (reads `data/latest.json`)
- `demo.html`: demo snapshot from 14 December 2026
- `scripts/check.py`: fetches prices, works out the mood and sends alerts (Python standard library only)
- `.github/workflows/alerts.yml`: runs the check every 15 minutes
- `config.json`: your alert settings
- `data/`: events, latest prices, alert history

## Contributing
Ideas, fixes and new dates are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md). Licence: MIT.
