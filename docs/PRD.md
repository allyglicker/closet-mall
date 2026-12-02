# Closet Mall: Product Requirements Document

| | |
|---|---|
| **Owner** | [allyglicker](https://github.com/allyglicker) |
| **Status** | v0.1 built; first real item not yet run end to end |
| **Last updated** | 2026-12-02 |
| **Repo** | [allyglicker/closet-mall](https://github.com/allyglicker/closet-mall) |

---

## 1. Summary

Closet Mall is a local app that uses a team of AI agents (Claude) to do the work of reselling second-hand clothes on **Vinted (US)**. The seller hands over photos, and the agents identify the item, research what it's worth, write the listing, draft buyer replies, suggest price drops and track sales and profit. The seller posts in the Vinted app, sends messages, and ships.

The app is presented as a playful **pixel-art mall**: each agent is a character running her own shop, so the state of the whole pipeline can be read at a glance.

## 2. Problem

Reselling clothes is mostly repetitive thinking work, not physical work:

- **Identifying** brand, size, material and condition from tags and labels
- **Pricing**: searching what similar items *actually sold for*, which takes 10–15 minutes per item and is often skipped, so items end up mispriced
- **Writing** titles and descriptions buyers can find in search
- **Answering** the same buyer questions and haggling over offers
- **Remembering** to drop prices on stale listings, and **tracking** what made money

Shipping is the only part that has to be physical. The rest can be prepared by agents.

## 3. Goals and non-goals

### Goals
1. Take an item from **photos to a ready-to-post listing in about 1 minute** of agent time and **about 1 minute** of seller time.
2. Price from **sold** comparables plus the seller's own history, not from asking prices.
3. Make buyer replies a **paste → copy** action that never undercuts the seller's floor price.
4. Show revenue, profit, days-to-sell and best brands without spreadsheets.
5. Make the system **fun to open**, and changeable from inside the app (the Info Desk terminal).

### Non-goals
- **No automation on the Vinted account.** No bot posting, messaging, scraping while logged in, or account creation. See §5.
- Not a multi-seller or hosted SaaS product. It runs on one laptop for one seller.
- No other marketplaces in v1 (eBay, Depop, Poshmark).

## 4. Users

**Primary: the seller (a college student clearing out a closet).** They're comfortable on a laptop and in the Vinted phone app, and want the least effort per sale. They care about not getting their account banned and about seeing the money add up.

## 5. Key constraint: Vinted's rules

Vinted has **no public API**. Its Terms of Service prohibit bots and automated activity, and it runs anti-bot protection.

**What we learned (2026-12-02):** a version of this project drove a real Chrome window with Playwright to post and message automatically. Vinted's anti-bot protection blocked that browser at **account sign-up**. We chose **not** to try to get around the detection, because it would mean defeating a security control and would put the account at risk of a ban, with any balance held.

**Decision:** *copy-paste mode*. The agents prepare everything, and the seller performs every action on Vinted. This rule is permanent, and the PR and issue templates enforce it.

## 6. The agents ("shops")

| Shop | Agent | Input | Output | Model use |
|---|---|---|---|---|
| Tilly's Fitting Room | **Intake** | 3–10 photos and optional notes / what was paid | Brand, Vinted category path, size, color, material, condition (Vinted's 5 labels), flaws, search query | Claude vision, structured output |
| Penny's Price Parlor | **Pricing** | Intake facts | List price, floor price, reasoning, confidence | Claude agent loop with server-side **web search** and a `get_my_sales_history` tool |
| Blossom's Sign Shop | **Listings** | Facts and price | Title (≤60 chars), description including every flaw, hashtags | Claude structured output |
| Coco's Chit-Chat Café | **Messages** | Pasted buyer message, optional offer | Reply draft, offer decision (accept / counter $X / decline / none), "check first" note | Claude structured output, plus **code-enforced guardrails** |
| Dottie's Glow-Up Salon | **Account** | Live listings | Price-drop and refresh suggestions | Rules only (predictable) |
| Ruby's Piggy Bank | **Sales** | "Sold" clicks | Revenue, profit, days-to-sell, best brands | Rules only |
| The Post Office | *the seller* | Sales | To-ship list | n/a |
| Info Desk | **Claude Code** | Natural language | Changes to this codebase | Claude Code in an embedded terminal |

### 6.1 Functional requirements

**Intake (Tilly)**
- **IN-1** Accept JPG/PNG/WEBP and iPhone **HEIC** through drag-and-drop in the dashboard or as folders in `inbox/`.
- **IN-2** Convert HEIC and images over 3 MB to JPEG with a 1600 px long edge, and keep the originals in `originals/`.
- **IN-3** Parse `cost: <n>` from notes as the cost basis for profit.
- **IN-4** Condition must be one of Vinted's labels: New with tags / New without tags / Very good / Good / Satisfactory.

**Pricing (Penny)**
- **PR-1** Use sold or completed prices (eBay sold, Poshmark, Mercari, Depop), not asking prices.
- **PR-2** Take the seller's own sales history and days-to-sell into account.
- **PR-3** Output a floor price no higher than the list price, leaving about 10–15% room for offers.
- **PR-4** Re-pricing a listed item must not move it back through the pipeline.

**Listings (Blossom)**
- **LI-1** Disclose every known flaw.
- **LI-2** No keyword stuffing with unrelated brands (Vinted removes those listings).
- **LI-3** One-click copy for each field, with the price and floor editable before posting.

**Messages (Coco)**
- **MS-1** Never recommend accepting or countering **below the floor**. Enforced in code, not only in the prompt.
- **MS-2** Remove off-platform contact or payment mentions (phone numbers, email addresses, Venmo, PayPal and so on) and flag the draft.
- **MS-3** If the item details can't answer the buyer's question, write `[BLANK]` and say what the seller needs to check.
- **MS-4** Escalate bundles, returns, damage claims and shipping problems to the seller.

**Account (Dottie)**
- **AC-1** Suggest a 10% drop after 14 days without a price change, never below the floor.
- **AC-2** Flag listings older than 45 days for new photos or a relist.

**Sales (Ruby / Post Office)**
- **SA-1** Record the sale price and buyer, and move the item to the to-ship list.
- **SA-2** Profit = revenue − fees − cost basis. Vinted US currently charges sellers no fee, so the fee is configurable.

**Dashboard**
- **DB-1** Each shop shows a live status bubble and a count badge.
- **DB-2** Agents that are working animate, and the mall refreshes itself without reloading the page.
- **DB-3** Submitting a form must not kill a running Info Desk terminal session.
- **DB-4** One-click start from a desktop app that launches the server if needed.

## 7. Architecture

```
Closet Mall.app ──launches──▶ Flask (127.0.0.1:5055)
                               ├── mall.html  (pixel scene, drawers, xterm.js)
                               ├── /upload ─▶ inbox/<item>/  ─▶ intake ─▶ pricing ─▶ listing
                               ├── /reply  ─▶ messaging (guardrails)
                               ├── /item/*, /ship/* ─▶ sales / account
                               └── /term (websocket) ─▶ pty ─▶ claude
SQLite: data/vinted.db (items, sales, chats, action_log)
Claude API: claude-opus-5-5 (structured outputs, tool runner, web search, refusal fallbacks)
```

- **Language:** Python 3.13, Flask, flask-sock, the Anthropic SDK, Pydantic, SQLite
- **Item status flow:** `cataloged → priced → ready → listed → sold → shipped`
- **Config:** `config.yaml` (pricing rules) and `.env` (API key, never committed)

## 8. Security and privacy

- The dashboard binds to **127.0.0.1 only**.
- The **Info Desk** is a real shell. Its websocket needs a random token that changes on every start, and it rejects other Origins, so a website you visit can't open a shell on your laptop.
- Photo serving is restricted to known files in an item's folder (no path traversal).
- `.env`, `data/` and `inbox/` are gitignored. Buyer messages and sales stay on the laptop.
- Data sent to Anthropic: item photos, item facts and pasted buyer messages.

## 9. Success metrics

| Metric | Target |
|---|---|
| Seller time per item, photos to posted | ≤ 3 minutes |
| Share of items sold within 30 days | ≥ 50% |
| Average sale price ÷ list price | ≥ 85% |
| Offers ever accepted below the floor | **0** |
| Claude API cost per item | ≤ $0.50 (to be measured) |

## 10. Costs

Claude API at $4 / $20 per million input/output tokens (Opus 5.5), plus web-search fees. The *estimate* is $0.25–0.50 per item, mostly pricing research, and a few cents per buyer reply. A monthly spend limit is set in the Claude Console.

## 11. Risks

| Risk | Mitigation |
|---|---|
| Vinted account action | No automation touches the account (§5) |
| Bad prices from thin comps | Confidence score; the seller can edit price and floor before posting |
| Wrong item facts (size/brand misread) | Seller reviews the card before posting; *editing facts is on the roadmap* |
| API cost creep | Spend limit; cost tracking is on the roadmap |
| Info Desk abuse | localhost only, per-start token, Origin check |

## 12. Roadmap

See [GitHub Issues](https://github.com/allyglicker/closet-mall/issues) and milestones.

- **v0.2: First real sale.** Run real items end to end, tune prompts, track API cost per item, edit item facts, retry failed items.
- **v0.3: Polish.** Buyer conversation history, shipping-deadline countdown, CSV export, phone-friendly layout, accessibility.

## 13. Open questions

- Should Penny also look at *active* Vinted listings without logging in (public pages only)? Vinted's terms still cover scraping, so the default is no.
- Is Opus needed for every agent, or would a cheaper model hold quality for Blossom and Coco? Measure before changing.
