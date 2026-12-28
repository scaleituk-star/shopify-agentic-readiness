# Shopify Agentic Storefront Readiness Checker

[![Listed in Awesome MCP Servers](https://sagargupta.online/awesome-mcp-servers/badge.svg)](https://github.com/Sagargupta16/awesome-mcp-servers)
Can an AI shopping agent find, understand and buy from your Shopify store?

Shopify syndicates eligible products to AI channels through Agentic Storefronts and Shopify Catalog, publishes a Universal Commerce Protocol (UCP) discovery profile at `/.well-known/ucp`, and serves an agent-facing `/agents.md` file on standard storefronts. Most merchants have never checked whether that public plumbing is present and coherent on their own domain, especially on headless or custom storefronts.

This open-source checker audits the public signals an agent reads, shows the evidence for every point, and returns a fix list in score order. Built by Scale IT UK Ltd for UK Shopify merchants who want agentic commerce readiness they can inspect, re-run and gate in CI, not a black-box score.

![Terminal demo: fictional store scores 100 of 100 with full coverage](assets/demo.svg)

## Install and two-minute demo

From a checkout today:

```bash
pip install .
shopify-agentic-readiness --demo
```

Planned one-line install once the repository is public:

```bash
pipx install git+https://github.com/scaleituk-star/shopify-agentic-readiness.git
shopify-agentic-readiness --demo
```

Real store, public signals only:

```bash
shopify-agentic-readiness https://your-store.example
shopify-agentic-readiness https://your-store.example --json
shopify-agentic-readiness https://your-store.example --fail-under 70
```

`--fail-under` exits 1 below the threshold and 2 when evidence is insufficient (no score, or coverage under 50%), so CI never passes on a bot wall.

## Blocked is not unready

Bot protection and network failures are not readiness evidence. Checks that return 401, 403 or 429 are reported **BLOCKED**, and timeouts or no response are **UNVERIFIED**. Both are excluded from the score denominator and listed separately, with a coverage percentage showing how much of the audit could actually be scored. A store behind a bot wall gets "insufficient evidence", not a failing grade.

## What it checks, and why the weights are what they are

Shopify serves several agent files by default on standard storefronts. A checker that weights those defaults heavily flatters every standard store and tells the merchant nothing they control. So defaults are weighted down and merchant-controlled data is weighted up:

| Category | Points | Rationale |
| --- | ---: | --- |
| Catalog | 28 | Merchant-controlled and decisive: Shopify Catalog eligibility needs title, image and price above zero, and product data depth decides whether an agent can match and compare. Feed reachability, sampled eligibility with valid numeric prices, description, vendor and SKU coverage. |
| Agent protocol | 27 | UCP profile structure, services and transports, capability IDs, payment handlers and version, plus agents.md, llms.txt and llms-full.txt. Structurally parsed from the registries, never substring-matched. Weighted below catalog because Shopify generates most of it. |
| Structured data | 16 | Merchant/theme-controlled: sampled Product JSON-LD, including `@graph`, multiple Product nodes and AggregateOffer, with a valid numeric price, ISO currency and schema.org availability, plus canonical and indexability. |
| Trust and policies | 14 | Every AI channel requires terms, privacy and return/refund policies; shipping terms answer agent questions. Scored per policy so one blocked policy does not poison the rest. |
| Discovery | 15 | HTTPS, Shopify signals, robots.txt access for AI shopping crawlers with real group, Allow/Disallow and longest-match semantics, sitemap product URLs and the agentic discovery sitemap. |

Every check prints its evidence. Failed and warned checks print a concrete fix.

## Live-store table, 28 Dec 2026

Public signals only, one run per store, first page of the product feed sampled. Scores move as stores change; re-run before quoting. Blocked checks are excluded from the denominator, so read score with coverage.

| Store | Score | Coverage | Blocked | Unverified | Reading |
| --- | ---: | ---: | ---: | ---: | --- |
| allbirds.com | 100 (99.79/100) | 100% | 0 | 0 | Full UCP profile with payment handlers, complete catalog sample, policies published. |
| gymshark.com | 29 (16/56) | 56% | 5 | 0 | No UCP profile or agents.md found on the public domain; product feed returned 403, so catalog and structured data were excluded, not failed. |
| fashionnova.com | 33 (33/100) | 100% | 0 | 0 | UCP profile present, but no public product feed, agents.md or agentic sitemap found, and shipping/returns policy paths returned 404. |

Plan: re-run this table monthly and after any Shopify UCP or Agentic Storefronts change, add UK SME stores with merchant permission, and publish the JSON alongside each table so every number can be checked.

## Agent skill and MCP

- Skill: `skill/shopify-agentic-readiness/SKILL.md` for agent harnesses that load skills.
- MCP server: `shopify-agentic-readiness-mcp` exposes one read-only tool, `audit_shopify_store(url)`, over stdio JSON-RPC with structured content. Protocol versions 2025-06-18, 2025-03-26 and 2024-11-05 are negotiated.
- SSRF guard: MCP only audits public https storefronts. Private, loopback, link-local, reserved and internal hosts, credentialled URLs, non-https URLs, DNS answers pointing at non-public addresses and redirects to any of those are refused. There is no allow-private option on the MCP surface. The CLI has an explicit `--allow-private` flag for local development stores only. Residual risk: DNS is resolved for the guard and again by the HTTP stack, so this is not a pinned-IP transport.

## Honest limits

- Public signals only. Admin Agentic channel enrolment, Shopify Catalog eligibility decisions and checkout completion cannot be confirmed from outside the store.
- `agents.md`, `llms.txt` and `llms-full.txt` are discovery aids mirroring one document. Shopify Catalog is the primary product-data route to AI channels; these files do not replace it.
- The score measures plumbing readiness. It is not a ranking, recommendation or sales guarantee in ChatGPT, Gemini, Copilot or Meta.
- Product sampling uses the first page of `/products.json` and one product page. Large catalogues need a fuller crawl for catalogue-wide claims.
- A capability in a UCP profile is an offer, not permission: each AI platform decides what it enables for a store.

## Present-day benchmark, checked 28 Dec 2026

This field is crowded and moving weekly. The checker is positioned against the current frontier, not against stale SEO audits. Competitor claims below are as reported by each vendor or comparison source on the date shown; re-judge every 14 days.

| Tool | Claim checked | Gap this checker fills |
| --- | --- | --- |
| Shopify Agentic section and Catalog requirements (Shopify Help) | Official eligibility: title, image, price above zero, channel publication; terms, privacy and returns required per AI channel. Checked 28 Dec 2026. | Admin-only. No open, re-runnable public-signal report, CI gate, skill or MCP surface. |
| Shopify agents.md / llms templates (shopify.dev) | agents.md is canonical; llms.txt and llms-full.txt mirror it by default. Checked 28 Dec 2026. | Documentation, not an audit. Headless stores get none of it automatically and nothing checks coherence. |
| UCP specification (ucp.dev, 2026-08-25 release) | Profile registries for services, capabilities and payment handlers; date versions; transports rest, mcp, a2a, embedded. Checked 28 Dec 2026. | A specification, not a merchant report. This checker parses it structurally and explains fixes in merchant language. |
| Hosted readiness scanners and Shopify apps (vendor claims, Dec 2026 comparisons) | Free hosted baselines and in-admin audits with paid fix tiers, check counts from 26 to 108 as claimed by vendors. | Hosted scores or app installs with catalogue access; method and evidence not open, no CI gate. |
| Open-source AI SEO / agent-readiness tools (checked 28 Dec 2026) | General AI-search audits with MCP tools. | General scope; not Shopify UCP capability negotiation, Catalog eligibility proxies, policies and crawler semantics in one merchant report. |
| Chrome Lighthouse Agentic Browsing (category added May 2026, as reported) | Browser-agent page quality in Chrome and CI. | Page-level only; no UCP, catalog feed, policies or Shopify channel readiness. |
| This checker | Open source, evidence per check, blocked/unverified excluded, structural UCP parse, robots semantics, catalog and policy weighting, CLI, JSON, CI gate, skill and MCP with SSRF guard. | No admin data, no checkout completion, no AI visibility tracking, sample-based catalogue checks. |

Primary sources and dated research notes: `RESEARCH.md`.

## Launch plan

- Repository topics: `shopify`, `agentic-commerce`, `ucp`, `universal-commerce-protocol`, `mcp`, `ai-agents`, `ecommerce`, `structured-data`, `python`, `cli`.
- Launch channel: Show HN on a weekday morning UK time once the repository is public, with the live-store table and demo; same week, one Shopify merchant community post and one LinkedIn post from Scale IT UK, each linking the evidence table, not a score claim.
- No fake stars, no paid placement, no merchant named without the public-signal table above as the evidence.

## Who it is for

UK Shopify merchants, and the agencies and freelancers who serve them, who need to answer one question before spending on AI visibility tools: is the storefront plumbing an agent depends on actually there?

## Licence

MIT. Copyright Scale IT UK Ltd.
