# Contributing

1. Open or pick an [issue](https://github.com/allyglicker/closet-mall/issues). Each shop has its own label (`shop:tilly`, `shop:penny`, ...).
2. Branch from `main`, make the change, and run `.venv/bin/python -m pytest -q`.
3. Open a PR using the template.

**The one hard rule:** nothing in this repo may automate actions on a Vinted account (posting, messaging, logging in, or scraping while logged in). See [the PRD](docs/PRD.md#5-key-constraint-vinteds-rules).
