---
name: shopify-agentic-readiness
description: Audit a Shopify store's public agentic-commerce signals (UCP profile, agents.md/llms.txt/llms-full.txt, agentic discovery sitemap, product feed completeness, Product structured data, policies, AI crawler access) and produce an evidence-based fix list. Use when a merchant asks whether AI shopping agents can find, understand and buy from their store.
---

# Shopify Agentic Storefront Readiness

Run the checker, then explain only what the evidence shows:

```bash
shopify-agentic-readiness https://store.example
shopify-agentic-readiness https://store.example --json
```

Rules:
- Public signals only. Never claim Agentic channel enrolment, Shopify Catalog eligibility, ranking or sales in ChatGPT, Gemini, Copilot or Meta from this scan.
- Blocked (401/403/429) and unverified (timeout) checks are excluded from the denominator. Report score with coverage and blocked count; a bot wall is insufficient evidence, not a failing store.
- agents.md, llms.txt and llms-full.txt are discovery aids mirroring one document. Shopify Catalog is the primary product-data route to AI channels.
- Present fixes in score order: catalog eligibility and depth, structured data, policies, UCP capabilities, crawler access. Shopify-served defaults are low weight by design.
- For headless stores, flag missing /.well-known/ucp, /agents.md and /sitemap_agentic_discovery.xml first; standard Shopify storefronts get them by default.
- Re-run after fixes; use --fail-under in CI to stop regressions. Exit 2 means insufficient evidence.
