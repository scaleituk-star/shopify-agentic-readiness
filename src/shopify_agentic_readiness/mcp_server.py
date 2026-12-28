"""Minimal stdio MCP server (JSON-RPC) exposing one read-only audit tool.

SSRF guard: the tool only audits public https storefronts. Private, loopback,
link-local, reserved and internal hosts, credentialled URLs, non-https URLs
and redirects to any of those are refused before any fetch. There is no
allow-private option on this surface.
"""
import json, sys
from .checker import audit, HttpFetcher, validate_public_https_url
SUPPORTED_PROTOCOLS=["2025-06-18","2025-03-26","2024-11-05"]
TOOLS=[{"name":"audit_shopify_store","description":"Audit public Shopify agentic-commerce signals (UCP profile, agents.md/llms.txt, product feed completeness, Product structured data, policies, AI crawler access) for a public https store URL. Read-only, public signals only. Blocked/unverified checks are excluded from the score denominator and reported separately.",
"inputSchema":{"type":"object","properties":{"url":{"type":"string","description":"Public https store URL, e.g. https://example.com"}},"required":["url"],"additionalProperties":False},
"annotations":{"readOnlyHint":True,"openWorldHint":True}}]
def _err(mid,code,message,data=None):
    e={"code":code,"message":message}
    if data is not None: e["data"]=data
    return {"jsonrpc":"2.0","id":mid,"error":e}
def handle(msg):
    if isinstance(msg,list):
        return _err(None,-32600,"Batch requests are not supported",{"supported_protocol_versions":SUPPORTED_PROTOCOLS})
    if not isinstance(msg,dict):
        return _err(None,-32600,"Invalid request")
    method=msg.get("method"); mid=msg.get("id")
    if method=="initialize":
        params=msg.get("params") if isinstance(msg.get("params"),dict) else {}
        requested=params.get("protocolVersion")
        negotiated=requested if requested in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[0]
        return {"jsonrpc":"2.0","id":mid,"result":{
            "protocolVersion":negotiated,
            "capabilities":{"tools":{"listChanged":False}},
            "serverInfo":{"name":"shopify-agentic-readiness","version":"0.1.0"},
            "instructions":"Read-only public-signal audit. Blocked/unverified checks are excluded from the denominator; never claim admin enrolment, Catalog eligibility, ranking or sales from this scan."}}
    if method in ("notifications/initialized","notifications/cancelled"):
        return None
    if method=="ping":
        return {"jsonrpc":"2.0","id":mid,"result":{}}
    if method=="tools/list":
        return {"jsonrpc":"2.0","id":mid,"result":{"tools":TOOLS}}
    if method=="tools/call":
        params=msg.get("params") if isinstance(msg.get("params"),dict) else {}
        if params.get("name")!="audit_shopify_store":
            return _err(mid,-32602,"Unknown tool",{"tool":params.get("name"),"available_tools":[t["name"] for t in TOOLS]})
        args=params.get("arguments")
        if not isinstance(args,dict) or set(args)-{"url"} or not isinstance(args.get("url"),str) or not args["url"].strip():
            return _err(mid,-32602,"Invalid arguments",{"field":"url","expected":"non-empty public https store URL string","additional_properties":False})
        url=args["url"].strip()
        try:
            validate_public_https_url(url)
        except ValueError as e:
            return {"jsonrpc":"2.0","id":mid,"result":{"isError":True,
                "content":[{"type":"text","text":str(e)}],
                "structuredContent":{"error":{"code":"ssrf_guard_refused","message":str(e),"url":url}}}}
        report=audit(url,fetcher=HttpFetcher())
        return {"jsonrpc":"2.0","id":mid,"result":{
            "content":[{"type":"text","text":json.dumps(report,indent=2)}],
            "structuredContent":report,"isError":False}}
    if mid is not None:
        return _err(mid,-32601,"Method not found",{"method":method})
    return None
def main():
    for line in sys.stdin:
        line=line.strip()
        if not line: continue
        try: msg=json.loads(line)
        except Exception:
            print(json.dumps(_err(None,-32700,"Parse error")),flush=True); continue
        out=handle(msg)
        if out: print(json.dumps(out),flush=True)
if __name__=="__main__": main()
