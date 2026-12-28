# Research notes, checked 28 Dec 2026

Primary sources first. Secondary sources are used only for competitor claims and are dated.

## Primary: Shopify Help (help.shopify.com), checked 28 Dec 2026

- Shopify agentic storefronts: customers discover and purchase in AI channels such as ChatGPT, Google AI Mode and Gemini, Microsoft Copilot and Meta; active by default for eligible stores; every AI channel requires Shopify Catalog eligibility plus completed Terms of service, Privacy policy and Return and refund policy. https://help.shopify.com/en/manual/online-sales-channels/agentic-storefronts
- Requirements for being included in Shopify Catalog: products need a title, at least one image, price greater than zero, publication to online store, Hydrogen or Headless channels, an identifiable product URL, and must not be Unlisted or hidden from search engines. https://help.shopify.com/en/manual/shopify-catalog/requirements
- Shopify Catalog and product discovery: eligible products are syndicated with title, description, options, images, price, shipping prices and availability; Shopify Catalog is the primary method for agentic storefronts to receive product data. https://help.shopify.com/en/manual/online-sales-channels/agentic-storefronts/products

## Primary: shopify.dev, checked 28 Dec 2026

- agents.md.liquid: agents.md is the canonical agent-facing description of the store, including UCP discovery and MCP endpoints; Shopify manages a default for every store; llms.txt and llms-full.txt mirror agents.md by default, with template lookup order per URL. https://shopify.dev/docs/storefronts/themes/architecture/templates/agents-md-liquid
- Templates: agents.md.liquid, llms.txt.liquid and llms-full.txt.liquid must be Liquid templates. https://shopify.dev/docs/storefronts/themes/architecture/templates
- Cart and Checkout Permalinks are Shopify's implementation of the UCP permalink capability dev.ucp.shopping.permalink; the store profile at /.well-known/ucp lists capabilities, and Shopify's current default UCP version is 2026-08-25. https://shopify.dev/docs/agents/carts-and-checkout/permalinks
- Checkout MCP implements dev.ucp.shopping.checkout at https://{shop-domain}/api/ucp/mcp over JSON-RPC 2.0. https://shopify.dev/docs/agents/carts-and-checkout/checkout-mcp
- Shop Pay handler dev.shopify.shop_pay: merchants advertise it in payment handlers; the profile alone is not authoritative for eligibility, payment_handlers on the latest checkout response is. This is why available_instruments is optional in this checker's profile parse. https://shopify.dev/docs/agents/carts-and-checkout/shop-pay-handler
- WebMCP get_ucp_profile returns the profile as served at /.well-known/ucp: services and endpoints, capabilities and payment handlers. https://shopify.dev/docs/api/web-mcp

## Primary: ucp.dev specification, checked 28 Dec 2026

- Profile structure: JSON object with required ucp member; ucp.version, ucp.services and ucp.payment_handlers are required registries even when empty; ucp.capabilities is optional. Businesses publish at /.well-known/ucp. https://ucp.dev/latest/
- Services are keyed by reverse-domain id; each entry pairs a transport binding (rest, mcp, a2a, embedded) with version, spec, and schema where the transport requires it; endpoint must be https. https://ucp.dev/latest/
- Capabilities are reverse-domain IDs such as dev.ucp.shopping.checkout, dev.ucp.shopping.cart, dev.ucp.shopping.catalog.search and dev.ucp.shopping.catalog.lookup, each with date version, spec and schema. https://ucp.dev/documentation/core-concepts/
- Date-based versions; a profile's ucp.version selects an exact snapshot; older versions are advertised through supported_versions. Current stable release in the index: 2026-08-25. https://ucp.dev/llms-full.txt

## Agentic discovery sitemap, checked 28 Dec 2026

- Live-store reporting through Nov and Dec 2026 consistently shows /sitemap_agentic_discovery.xml as a child of the sitemap index listing /agents.md, served on standard Shopify storefronts and absent on some custom or headless setups. Verified directly on allbirds.com in this checker's live run on 28 Dec 2026. Secondary corroboration: https://storecanary.io/blog/shopify-agents-md-ucp (checked 23 Sep and 23 Nov 2026) and https://easystoretools.com/ai-shopping-readiness/shopify-agents-md-llms-txt/ (updated 23 Dec 2026).

## Competitor claims, dated

- Shopify built-in Agentic section, Sichta and other Shopify AI readiness apps compared 22 Dec 2026; Sichta claims 26 deterministic checks, free then paid tiers. Vendor and comparison claims, not independently verified. https://sichta.gigliotti.software/guides/shopify-ai-readiness-apps-compared/
- Seven free Shopify AI agent checkers compared Dec 2026, including Webkul claiming 108 checks. Vendor claims. https://webkul.com/blog/best-free-shopify-ai-agent-checkers/
- AgentReady, UCP Checker and similar hosted scanners compared, reviewed 18 Dec 2026; none of the free scanners completes a real purchase, as reported. https://www.agentready.market/best/agent-readiness-tools
- Shopify Commerce Readiness free scanner, 31 checks, launched April 2026, and Chrome Lighthouse Agentic Browsing category added May 2026, as reported in a Dec 2026 comparison. https://tragent.io/blog/agent-readiness-tools-compared
- Open-source ROAS-Expert ai-seo-tools, MIT, MCP tools including check_agent_readiness, created 10 Nov 2026. https://github.com/ROAS-Expert/ai-seo-tools

## Positioning verdict

A generic readiness score is stale on arrival: Shopify ships one free, apps sell fixes in admin, and hosted scanners are everywhere. The defensible open-source wedge is evidence, not score: structural UCP capability negotiation, agents.md content, Catalog eligibility proxies from the public feed, structured data, policies and crawler semantics in one inspectable report, with blocked/unverified honesty, CLI, JSON, CI gate, skill and MCP surfaces for merchants and agencies. Defaults Shopify serves for free are weighted down; merchant-controlled catalog, structured data and policies carry the score. No admin claims, no ranking claims, no checkout claims.

Freshness expiry: re-judge 11 Jan 2027, and immediately after any Shopify UCP or Agentic Storefronts change.
