import argparse, json, sys
from .checker import audit, render_text, HttpFetcher
from .demo import DemoFetcher
def main(argv=None):
    p=argparse.ArgumentParser(prog="shopify-agentic-readiness",description="Check public Shopify signals AI shopping agents read: UCP, agents.md, catalog feed, structured data, policies. Blocked/unverified checks are excluded from the denominator.")
    p.add_argument("url",nargs="?",help="Store URL, e.g. https://example.com")
    p.add_argument("--demo",action="store_true",help="Run against a fictional store fixture, no network")
    p.add_argument("--json",action="store_true",help="Output JSON")
    p.add_argument("--fail-under",type=int,default=None,help="Exit 1 if score is below this value; exit 2 if evidence is insufficient (no score or coverage under 50%%)")
    p.add_argument("--allow-private",action="store_true",help="CLI only: allow private/loopback hosts for local development stores. Never available through MCP.")
    a=p.parse_args(argv)
    if a.demo:
        r=audit("https://fern.example",fetcher=DemoFetcher())
    elif a.url:
        r=audit(a.url,fetcher=HttpFetcher(allow_private=a.allow_private))
    else:
        p.print_help(); return 2
    print(json.dumps(r,indent=2) if a.json else render_text(r))
    if a.fail_under is not None:
        if r["score"] is None or r["coverage_percent"]<50: return 2
        if r["score"]<a.fail_under: return 1
    return 0
if __name__=="__main__": sys.exit(main())
