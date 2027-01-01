# Contributing to Market Desk

Thanks for helping! Anyone can suggest changes.

## Easy ways to help
- **Report a problem:** open an Issue → "Bug report".
- **Suggest an idea:** open an Issue → "Feature idea", or start a chat in Discussions.
- **Add next year's dates:** add Fed, Bank of England, US/UK inflation and jobs dates to `data/events.json`. Please include the official source link in your pull request.
- **Add a market:** add a coin (CoinGecko id) or stock (symbol) to `config.json`.
- **Improve the website:** everything is in `index.html`, with no build step.

## Making a change
1. Fork the repo (the **Fork** button, top right).
2. Make your change on a new branch.
3. Test the checker locally: `python scripts/check.py` (with no secrets set it prints the alerts instead of sending them).
4. Open a pull request saying what you changed and why.

## Rules
- Use only Python's standard library in `scripts/check.py`, so it runs on GitHub with no installs.
- Never put API keys or tokens in the code. They go in GitHub secrets.
- Use free data sources that don't need a paid plan.
- Keep wording plain, and never tell people what to buy or sell: this is information, not financial advice.
- Be kind in Issues and reviews.
