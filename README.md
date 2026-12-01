# Closet Agents — Vinted reselling on autopilot

A team of AI agents (Claude) that sells your clothes on Vinted (US). You take photos and ship packages; the agents do the rest.

| Agent | Job |
|---|---|
| **Intake** | Looks at your photos and reads tags/labels to get brand, category, size, material, condition and flaws |
| **Pricing** | Researches active Vinted listings, sold prices on other resale sites (web search), and your own sales history, then sets a **list price** and a **floor price** |
| **Listing** | Writes the title and description, then posts the listing |
| **Messaging** | Answers buyer questions and handles offers (never goes below floor, never messages anyone first, and hands anything odd to you) |
| **Account manager** | Tracks views/favourites, drops prices on stale listings, flags listings nobody's looking at, and reminds you what to ship |
| **Sales tracker** | Pulls sold orders and tracks shipping, revenue, profit, days-to-sell and best brands |

Every action on Vinted goes through one **approval queue**. Each agent has an `auto_post` switch in `config.yaml`:
- `false` (default): the agent drafts and you approve in the dashboard
- `true`: the agent acts on its own

## ⚠️ Read this first
Vinted's Terms of Service prohibit bots and automated activity. Auto-posting can get the account suspended, and a suspended account's balance can be held. To lower the risk (it can't remove it):
- Use the account **by hand** for the first few weeks, and keep all switches off while it builds history
- Keep the pacing limits in `config.yaml` (daily caps, quiet hours, random delays)
- **Cash out your balance often**
- `kill_switch: true` sends everything back to approve mode instantly

## Setup
```bash
cd ~/vinted-agents
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # put your Anthropic API key in .env
python -m vinted_agents login   # opens Chrome, sign up / log in to Vinted once
python -m vinted_agents doctor --api   # checks the bots can see Vinted's pages
```
The agents use a dedicated Chrome profile in `data/chrome-profile` (real, visible Chrome, not headless), so your normal Chrome is untouched.

## Daily use
1. Make a folder per item in `inbox/` with photos (+ optional `notes.txt`, e.g. `cost: 8`, flaws, measurements)
2. `python -m vinted_agents run`: one full cycle (sales sync → intake → price → list → inbox → account → approved actions)
3. `python -m vinted_agents dashboard`: open http://127.0.0.1:5055 to approve or edit drafts, see what to ship, and track sales
4. Ship, then click **Mark shipped**

Leave it running: `python -m vinted_agents run --loop` runs a cycle every 25–45 minutes at random.

### Individual commands
`intake` · `price [ids]` · `list [ids]` · `inbox` · `manage` · `sales --sync` · `ship <sale_id>` · `queue` (approve in terminal) · `doctor`

## When something breaks
Vinted changes its site. If posting or replying fails, the dashboard shows the error, and there's a screenshot in `data/screenshots/`. Run `doctor`, then fix the matching entry in `vinted_agents/browser/selectors.py` (every page element the bots use is listed there).

## Layout
```
vinted_agents/
  agents/        intake, pricing, listing, messaging, account, sales
  browser/       Chrome session + pacing (session.py), Vinted actions (vinted.py), selectors.py
  approvals.py   queue + executor; every Vinted write goes through here
  dashboard/     Flask dashboard
  db.py          SQLite (data/vinted.db)
  llm.py         Claude API helpers
config.yaml      switches, pacing, pricing rules
```
