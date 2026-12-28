# Examples

Fictional demo, no network:

```bash
shopify-agentic-readiness --demo
shopify-agentic-readiness --demo --json
shopify-agentic-readiness --demo --fail-under 70
```

Real store, public signals only:

```bash
shopify-agentic-readiness https://your-store.example
shopify-agentic-readiness https://your-store.example --json
shopify-agentic-readiness https://your-store.example --fail-under 70
```

Reading the result: score is over scored checks only. Blocked (401/403/429) and unverified (timeout/no response) checks are excluded and counted separately; coverage shows how much of the audit could be scored. `--fail-under` exits 1 below threshold and 2 on insufficient evidence.

Local development store on a private host, CLI only, never through MCP:

```bash
shopify-agentic-readiness https://localhost:9292 --allow-private
```
