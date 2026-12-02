# ✨ Closet Mall ✨

**A pixel-art mall where AI agents run the shops that sell your clothes on Vinted.**

You hand Tilly your photos. Penny researches what it's worth, Blossom writes the listing, Coco drafts your buyer replies, Dottie tells you when to drop a price, and Ruby counts the money. You post in the Vinted app and ship the parcels.

![Closet Mall](docs/mall.png)

[![tests](https://github.com/allyglicker/closet-mall/actions/workflows/tests.yml/badge.svg)](https://github.com/allyglicker/closet-mall/actions/workflows/tests.yml)
· [Product requirements (PRD)](docs/PRD.md) · [Roadmap / issues](https://github.com/allyglicker/closet-mall/issues)

---

## Meet the shops

| | Shop | Agent | What she does |
|---|---|---|---|
| 💚 | **Tilly's Fitting Room** | Intake | Drop 3-10 photos. She reads tags and care labels and records brand, category, size, material, condition and flaws. iPhone HEIC is fine |
| 💛 | **Penny's Price Parlor** | Pricing | Searches **sold** prices on eBay, Poshmark, Mercari and Depop, plus your own sales history, then sets a list price and a floor (the lowest offer to accept) |
| 💗 | **Blossom's Sign Shop** | Listings | Writes a searchable title and an honest description, as a ready-to-post card with **Copy** buttons |
| 🧡 | **Coco's Chit-Chat Café** | Messages | Paste a buyer's message and get a reply plus accept / counter / decline. She **never goes below your floor** and strips any off-platform payment talk (both enforced in code) |
| 💜 | **Dottie's Glow-Up Salon** | Account | Price-drop suggestions for items that haven't sold (never below floor), and refresh reminders |
| 🐷 | **Ruby's Piggy Bank** | Sales | Revenue, profit (minus what you paid), days to sell, best brands |
| 📦 | **The Post Office** | You! | What sold and needs shipping |
| 🤖 | **Info Desk** | Claude Code | A real terminal at the bottom of the page. Ask it to change anything about the mall |

![A shop drawer](docs/drawer.png)

## Why you post, not a bot

Vinted has no public API and its terms ban bots. We tried driving a browser automatically, and Vinted's anti-bot protection blocked it at sign-up. So Closet Mall does all the *thinking and writing*, and you do the few taps in the Vinted app. Your account stays safe. Details in the [PRD](docs/PRD.md#5-key-constraint-vinteds-rules).

## Setup (macOS)

You need Python 3.11+, an [Anthropic API key](https://platform.claude.com), and optionally [Claude Code](https://claude.com/claude-code) for the Info Desk.

```bash
git clone https://github.com/allyglicker/closet-mall.git ~/vinted-agents
cd ~/vinted-agents
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env          # paste your ANTHROPIC_API_KEY into .env
./launcher/install.sh         # puts a "Closet Mall" app on your Desktop
```

Double-click **Closet Mall** on your Desktop. It starts the server if needed and opens http://127.0.0.1:5055.
(Or run `.venv/bin/python -m vinted_agents dashboard`.)

> The launcher expects the project at `~/vinted-agents`. If you clone it somewhere else, edit `launcher/ClosetMall.applescript`.

## Daily flow
1. **Tilly:** drop photos of one item, add what you paid and any notes, then click **Give to Tilly ✨**. The girls bounce while they work (about a minute per item).
2. **Blossom:** copy each field into the Vinted app, post it, then click **I posted it ✓**.
3. **Coco:** paste buyer messages and copy her reply back.
4. **Ruby:** click **Sold! 🎉**. Then ship from the **Post Office**.
5. **Dottie:** check in now and then for price drops.

## Configuration
`config.yaml` holds the model, auto-accept discount, price-drop timing and stale-listing age. `.env` holds your API key and is never committed.

## Costs
Uses the Claude API (`claude-opus-5-5`). The rough estimate, not yet measured, is **$0.25-0.50 per item**, mostly Penny's web research, plus a few cents per buyer reply. Set a monthly spend limit in the Claude Console.

## Security
- The dashboard listens on **127.0.0.1 only**. Don't change it to `0.0.0.0`.
- The Info Desk is a real shell. It needs a random token that changes on every start and rejects connections from other websites.
- `.env`, `data/` (database, logs) and `inbox/` (your photos) are gitignored.

## Development
```bash
.venv/bin/pip install pytest
.venv/bin/python -m pytest -q      # offline tests: no API calls
```

```
vinted_agents/
  agents/      intake (Tilly), pricing (Penny), listing (Blossom), messaging (Coco), account (Dottie), sales (Ruby)
  dashboard/   app.py (Flask routes), terminal.py (Info Desk), templates/mall.html (pixel mall + sprites)
  db.py        SQLite (data/vinted.db)
  llm.py       Claude API helpers (structured outputs, tool runner, refusal fallbacks)
launcher/      desktop app (AppleScript) + icon
tests/         pytest suite
docs/          PRD + screenshots
```

All characters and art are original pixel art drawn in code.
