# ✨ Closet Mall ✨

AI agents that do the work of selling your clothes on Vinted (US). Each agent runs a shop in a pastel mini-mall dashboard. You hand Tilly your photos, copy the finished listing into the Vinted app, and ship what sells.

**Open it:** double-click **Closet Mall** on your Desktop.

| Shop | Agent | What she does |
|---|---|---|
| 👱‍♀️ Tilly's Fitting Room | Intake | Drop photos on her shop. She reads tags and care labels to record brand, category, size, material, condition and flaws |
| 👩‍💼 Penny's Price Parlor | Pricing | Looks up **sold** prices on eBay, Poshmark and Mercari, plus your own sales history, then sets a list price and a floor (the lowest offer to accept) |
| 👩‍🎨 Blossom's Sign Shop | Listings | Writes the title and description, then builds a ready-to-post card with Copy buttons |
| 💁‍♀️ Coco's Chit-Chat Café | Messages | Paste in a buyer's message and she drafts the reply plus what to do with the offer. She never goes below your floor and never mentions paying off-platform |
| 💇‍♀️ Dottie's Glow-Up Salon | Account | Suggests price drops on items that haven't sold and refreshes for stale listings |
| 🐷 Ruby's Piggy Bank | Sales | Ring up sales and track revenue, profit, days-to-sell and best brands |
| 📦 The Post Office | **You** | Shows what sold and needs shipping |
| 🤖 Info Desk | Claude Code | A real terminal at the bottom of the page running Claude Code in this project. Ask it to change anything |

### Why copy-paste instead of full automation
Vinted blocks automated browsers (we tested it) and bans accounts that run bots. So the agents do all the thinking and writing, and you do the tapping in the Vinted app. Your account stays safe.

## Setup (already done on this laptop)
```bash
cd ~/vinted-agents
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env              # paste your Anthropic API key into .env
./launcher/install.sh             # puts "Closet Mall" on your Desktop
```

## Daily flow
1. **Tilly:** drop 3-10 photos of one item (front, back, tag, care label, flaws). iPhone HEIC is fine. Add the price you paid and any notes, then click **Give to Tilly**.
2. Tilly, Penny and Blossom work for about a minute per item, and the shop characters bounce while they do.
3. **Blossom:** copy each field into the Vinted app, post it, then click **I posted it ✓**.
4. **Coco:** paste buyer messages and copy her reply back.
5. **Ruby:** click **Sold!** when something sells, then ship it from **the Post Office**.
6. **Dottie:** check her shop now and then for price drops.

You can also drop photo folders straight into `inbox/` and run `.venv/bin/python -m vinted_agents run`.

## Info Desk security
The terminal can run any command on your laptop, so the dashboard only listens on `127.0.0.1` (this computer). The terminal also needs a secret token that changes every time the mall starts, and it refuses connections from any other website. Don't change the host to `0.0.0.0`.

## Layout
```
vinted_agents/
  agents/      intake (Tilly), pricing (Penny), listing (Blossom), messaging (Coco), account (Dottie), sales (Ruby)
  dashboard/   app.py (Flask), terminal.py (Info Desk), templates/mall.html
  db.py        SQLite in data/vinted.db
  llm.py       Claude API helpers
launcher/      desktop app source + icon
config.yaml    pricing & suggestion rules
```
