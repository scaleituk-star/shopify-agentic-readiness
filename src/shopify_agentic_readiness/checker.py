"""Evidence-based public-signal checks for Shopify agentic commerce readiness.

Public signals only. This tool cannot see Shopify admin settings, Agentic
channel enrolment, Shopify Catalog eligibility decisions, or complete a
checkout. Blocked (401/403/429) and unverified (timeout/no response/5xx)
checks are excluded from the score denominator: bot protection or a network
failure is not evidence a store is unready.
"""
from __future__ import annotations
import ipaddress, json, re, socket
from dataclasses import dataclass, field, asdict
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

AI_BOTS=["GPTBot","OAI-SearchBot","ChatGPT-User","ClaudeBot","Claude-SearchBot","Claude-User","PerplexityBot","Perplexity-User","Google-Extended","Meta-ExternalAgent","CCBot"]
POLICIES={"shipping":"/policies/shipping-policy","returns":"/policies/refund-policy","privacy":"/policies/privacy-policy","terms":"/policies/terms-of-service"}
BLOCKED_STATUSES={401,403,429}
UNVERIFIED_STATUSES={0,502,503,504}
CORE_CAPABILITIES={
 "catalog search":"dev.ucp.shopping.catalog.search",
 "catalog lookup":"dev.ucp.shopping.catalog.lookup",
 "cart":"dev.ucp.shopping.cart",
 "checkout":"dev.ucp.shopping.checkout",
}
EXTRA_CAPABILITIES={
 "permalink":"dev.ucp.shopping.permalink","ask":"dev.ucp.common.ask",
 "fulfillment":"dev.ucp.shopping.fulfillment","discount":"dev.ucp.shopping.discount",
 "order":"dev.ucp.shopping.order","identity linking":"dev.ucp.common.identity_linking",
}
TRANSPORTS={"rest","mcp","a2a","embedded"}
DATE_RE=re.compile(r"^20\d\d-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")

@dataclass
class Response:
    url:str; status:int=0; text:str=""; headers:dict=field(default_factory=dict); error:str=""
@dataclass
class Check:
    id:str; category:str; title:str; status:str; points:float; max_points:int; evidence:str; fix:str=""

def _host_is_public(host,resolver=None):
    host=(host or "").strip().rstrip(".").lower()
    if not host or host=="localhost" or host.endswith((".localhost",".local",".internal",".home",".lan")):
        return False,"local or internal hostname"
    try:
        ip=ipaddress.ip_address(host)
        return (ip.is_global, "" if ip.is_global else f"non-public IP {host}")
    except ValueError:
        pass
    resolver=resolver or socket.getaddrinfo
    try:
        infos=resolver(host,443,proto=socket.IPPROTO_TCP)
    except Exception as e:
        return False,f"DNS resolution failed: {e}"
    if not infos: return False,"DNS returned no addresses"
    for info in infos:
        addr=info[4][0]
        try: ip=ipaddress.ip_address(addr)
        except ValueError: return False,f"DNS returned invalid address {addr}"
        if not ip.is_global:
            return False,f"host resolves to non-public address {addr}"
    return True,""

def validate_public_https_url(url,resolver=None):
    """SSRF guard: https only, no credentials, public host only."""
    p=urlparse(url if re.match(r"^https?://",url or "") else "https://"+(url or ""))
    if p.scheme!="https": raise ValueError("URL must use https")
    if p.username or p.password: raise ValueError("URL must not contain credentials")
    if not p.hostname: raise ValueError("Enter a store URL such as https://example.com")
    ok,why=_host_is_public(p.hostname,resolver=resolver)
    if not ok: raise ValueError(f"Refusing non-public store URL: {why}")
    return f"https://{p.netloc}"

class _GuardedRedirect(HTTPRedirectHandler):
    def __init__(self,resolver=None,max_redirects=5):
        self.resolver=resolver; self.max_redirects=max_redirects; self.count=0
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        self.count+=1
        if self.count>self.max_redirects: raise URLError("too many redirects")
        validate_public_https_url(newurl,resolver=self.resolver)
        return super().redirect_request(req,fp,code,msg,headers,newurl)

class HttpFetcher:
    """Public-https fetcher with SSRF guard on the URL and every redirect.

    Residual risk: DNS is resolved for the guard and again by the HTTP stack,
    so a hostile DNS server could rebind between the two lookups. The guard
    blocks private/loopback literals, private DNS answers and redirects to
    them; it is not a pinned-IP transport.
    """
    def __init__(self,timeout=12,allow_private=False,resolver=None):
        self.timeout=timeout; self.allow_private=allow_private; self.resolver=resolver
    def fetch(self,url):
        if not self.allow_private:
            try: validate_public_https_url(url,resolver=self.resolver)
            except ValueError as e: return Response(url,0,"",{},str(e))
        req=Request(url,headers={"User-Agent":"shopify-agentic-readiness/0.1 (+public-signal audit)","Accept":"text/html,application/json,text/plain,*/*"})
        opener=build_opener() if self.allow_private else build_opener(_GuardedRedirect(self.resolver))
        try:
            with opener.open(req,timeout=self.timeout) as r:
                raw=r.read(2_000_000)
                return Response(r.geturl(),r.status,raw.decode("utf-8","replace"),dict(r.headers))
        except HTTPError as e:
            try: body=e.read(200000).decode("utf-8","replace")
            except Exception: body=""
            return Response(url,e.code,body,dict(e.headers or {}))
        except (URLError,TimeoutError,OSError,ValueError) as e:
            return Response(url,0,"",{},str(e))

def normalize_base(url):
    if not re.match(r"^https?://",url or ""): url="https://"+(url or "")
    p=urlparse(url)
    if p.username or p.password: raise ValueError("URL must not contain credentials")
    if not p.netloc: raise ValueError("Enter a store URL such as https://example.com")
    return f"{p.scheme}://{p.netloc}"

def _json(text):
    try: return json.loads(text)
    except Exception: return None

def _walk(obj):
    if isinstance(obj,dict):
        yield obj
        for v in obj.values(): yield from _walk(v)
    elif isinstance(obj,list):
        for v in obj: yield from _walk(v)

def _price(value):
    if isinstance(value,bool) or value is None: return None
    if isinstance(value,(int,float)):
        try: d=Decimal(str(value))
        except InvalidOperation: return None
    elif isinstance(value,str):
        s=value.strip()
        if not re.fullmatch(r"\d+(\.\d{1,4})?",s): return None
        try: d=Decimal(s)
        except InvalidOperation: return None
    else: return None
    return d if d.is_finite() else None

class _Meta(HTMLParser):
    def __init__(self):
        super().__init__(); self.canonical=""; self.robots=""; self.ld=[]; self._ld=False; self._buf=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="link" and "canonical" in (a.get("rel") or "").lower().split(): self.canonical=a.get("href","")
        if tag=="meta" and a.get("name","").lower()=="robots": self.robots=a.get("content","")
        if tag=="script" and (a.get("type") or "").lower()=="application/ld+json": self._ld=True; self._buf=[]
    def handle_data(self,d):
        if self._ld: self._buf.append(d)
    def handle_endtag(self,tag):
        if tag=="script" and self._ld: self.ld.append("".join(self._buf)); self._ld=False

# --- robots.txt: RFC 9309 group, Allow/Disallow, longest-match semantics ---
def _parse_robots(text):
    groups=[]; agents=[]; rules=[]; seen_rule=False
    def flush():
        nonlocal agents,rules,seen_rule
        if agents: groups.append((list(agents),list(rules)))
        agents=[]; rules=[]; seen_rule=False
    for raw in (text or "").splitlines():
        line=raw.split("#",1)[0].strip()
        if not line: continue
        if ":" not in line: continue
        field,value=line.split(":",1); field=field.strip().lower(); value=value.strip()
        if field=="user-agent":
            if seen_rule: flush()
            agents.append(value)
        elif field in ("allow","disallow") and agents:
            seen_rule=True
            if value: rules.append((field,value))
        # crawl-delay, sitemap, host etc. are not access rules
    flush()
    return groups

def _robots_pattern_match(pattern,path):
    anchored=pattern.endswith("$")
    pat=pattern[:-1] if anchored else pattern
    regex="^"+re.escape(pat).replace(r"\*",".*")+("$" if anchored else "")
    return re.match(regex,path) is not None

def robots_allowed(text,bot,path="/"):
    groups=_parse_robots(text)
    bot_l=bot.lower()
    specific=[rules for agents,rules in groups if any(a.lower()==bot_l for a in agents)]
    chosen=specific if specific else [rules for agents,rules in groups if any(a=="*" for a in agents)]
    best_len=-1; allowed=True
    for rules in chosen:
        for field,pattern in rules:
            if _robots_pattern_match(pattern,path):
                length=len(pattern.rstrip("$"))
                if length>best_len or (length==best_len and field=="allow"):
                    best_len=length; allowed=(field=="allow")
    return allowed

def _robots_blocked(text):
    return sorted(b for b in AI_BOTS if not robots_allowed(text,b,"/"))

def _robots_partial(text):
    paths=["/products/","/collections/","/policies/"]
    out={}
    for b in AI_BOTS:
        if robots_allowed(text,b,"/"):
            blocked=[p for p in paths if not robots_allowed(text,b,p)]
            if blocked: out[b]=blocked
    return out

# --- UCP structural parse: registries only, never substring search ---
def _registry(value):
    """Return {id: [entry,...]} from a registry dict or legacy list-of-name."""
    out={}
    if isinstance(value,dict):
        for k,v in value.items():
            if not isinstance(k,str): continue
            entries=v if isinstance(v,list) else [v]
            out[k]=[e for e in entries if isinstance(e,dict)] or ([{}] if entries else [])
    elif isinstance(value,list):
        for e in value:
            if isinstance(e,dict) and isinstance(e.get("name"),str):
                out.setdefault(e["name"],[]).append(e)
    return out

def _https_url(v):
    if not isinstance(v,str): return False
    p=urlparse(v); return p.scheme=="https" and bool(p.hostname) and not p.username

def parse_ucp(data):
    """Structural summary. Unrelated strings mentioning catalog/checkout in
    descriptions or config never count as capabilities."""
    result={"valid":False,"version":"","services":{},"transports":[],"capabilities":{},
            "payment_handlers":{},"problems":[]}
    if not isinstance(data,dict) or not isinstance(data.get("ucp"),dict):
        result["problems"].append("top-level ucp object missing"); return result
    ucp=data["ucp"]
    version=ucp.get("version")
    if isinstance(version,str) and DATE_RE.match(version): result["version"]=version
    else: result["problems"].append("ucp.version missing or not YYYY-MM-DD")
    for key in ("services","payment_handlers"):
        if key not in ucp: result["problems"].append(f"ucp.{key} registry missing")
    services=_registry(ucp.get("services"))
    for sid,entries in services.items():
        if "." not in sid: result["problems"].append(f"service id {sid} is not reverse-domain")
        good=[]
        for e in entries:
            t=e.get("transport")
            if t not in TRANSPORTS:
                result["problems"].append(f"{sid} transport {t!r} not in rest/mcp/a2a/embedded"); continue
            if not (isinstance(e.get("version"),str) and DATE_RE.match(e["version"])):
                result["problems"].append(f"{sid} {t} entry version missing/not a date")
            if not _https_url(e.get("spec")):
                result["problems"].append(f"{sid} {t} entry spec is not an https URL")
            if t in ("rest","mcp","embedded") and not _https_url(e.get("schema")):
                result["problems"].append(f"{sid} {t} entry schema missing/not https")
            if e.get("endpoint") is not None and not _https_url(e.get("endpoint")):
                result["problems"].append(f"{sid} {t} endpoint is not https")
            good.append(t)
        if good: result["services"][sid]=sorted(set(good))
    result["transports"]=sorted({t for ts in result["services"].values() for t in ts})
    caps=_registry(ucp.get("capabilities"))
    for cid,entries in caps.items():
        if cid.count(".")<2: result["problems"].append(f"capability id {cid} is not reverse-domain")
        ok=False
        for e in entries:
            if isinstance(e.get("version"),str) and DATE_RE.match(e["version"]) and _https_url(e.get("spec")) and _https_url(e.get("schema")):
                ok=True
            else:
                result["problems"].append(f"{cid} entry needs date version plus https spec and schema")
        result["capabilities"][cid]=ok
    payments=_registry(ucp.get("payment_handlers"))
    # Legacy shape: ucp.payment.handlers[] with name fields.
    if not payments and isinstance(ucp.get("payment"),dict):
        payments=_registry(ucp["payment"].get("handlers"))
    for hid,entries in payments.items():
        ok=False
        for e in entries:
            instruments=e.get("available_instruments")
            # available_instruments is optional in the profile; the checkout
            # response is authoritative for instruments (shopify.dev).
            instruments_ok=instruments is None or (isinstance(instruments,list) and instruments
                    and all(isinstance(i,dict) and i.get("type") for i in instruments))
            if (isinstance(e.get("id"),str) and e["id"]
                    and isinstance(e.get("version"),str) and DATE_RE.match(e["version"])
                    and _https_url(e.get("spec")) and _https_url(e.get("schema"))
                    and instruments_ok):
                ok=True
            else:
                result["problems"].append(f"payment handler {hid} entry incomplete (version/spec/schema/instruments)")
        result["payment_handlers"][hid]=ok
    result["valid"]=bool(result["version"] and result["services"] and "payment_handlers" in ucp)
    return result

def _status_for(resp):
    if resp.status in BLOCKED_STATUSES: return "blocked"
    if resp.status in UNVERIFIED_STATUSES or resp.status>=500: return "unverified"
    return None

def audit(url,fetcher=None):
    fetcher=fetcher or HttpFetcher(); base=normalize_base(url); checks=[]
    def add(cid,cat,title,pts,evidence,fix="",fraction=None,forced=None):
        if forced in ("blocked","unverified"):
            checks.append(Check(cid,cat,title,forced,0,pts,evidence,fix)); return
        f=1.0 if fraction is None else max(0.0,min(1.0,fraction))
        status="pass" if f>=0.999 else ("warn" if f>0 else "fail")
        checks.append(Check(cid,cat,title,status,round(pts*f,2),pts,evidence,fix))
    def gated(cid,cat,title,pts,resp,evidence,fix=""):
        """Add blocked/unverified check for resp; return True if gated."""
        st=_status_for(resp)
        if st:
            why=f"HTTP {resp.status}" if resp.status else (resp.error or "no response")
            add(cid,cat,title,pts,f"{evidence} — {st}: {why}; excluded from score denominator",
                "Re-run from an unblocked network; bot protection or a timeout is not a readiness failure.",forced=st)
            return True
        return False
    def get(path): return fetcher.fetch(urljoin(base+"/",path.lstrip("/")))

    home=get("/")
    if not gated("https","Discovery","Store answers over HTTPS",2,home,f"{base} homepage"):
        add("https","Discovery","Store answers over HTTPS",2,
            f"{base} returned HTTP {home.status}", "Serve the storefront over HTTPS with a valid certificate.",
            fraction=1 if base.startswith("https://") and home.status==200 else 0)
    if _status_for(home):
        add("shopify","Discovery","Shopify storefront signals present",2,"Homepage not readable; excluded from score denominator",forced=_status_for(home))
    else:
        signals=[s for s in ["cdn.shopify.com","myshopify.com","Shopify.theme","shopify-section"] if s.lower() in home.text.lower()]
        add("shopify","Discovery","Shopify storefront signals present",2,
            "Signals: "+(", ".join(signals) or "none found in homepage HTML"),
            "If this is headless Shopify, publish the UCP profile and agents.md from the custom domain.",
            fraction=1 if signals else 0)

    # --- Agent protocol: Shopify-served defaults, deliberately low weight ---
    ucp_resp=get("/.well-known/ucp"); ucp_data=_json(ucp_resp.text); ucp=parse_ucp(ucp_data)
    if not gated("ucp-profile","Agent protocol","UCP discovery profile is structurally valid",4,ucp_resp,"/.well-known/ucp"):
        add("ucp-profile","Agent protocol","UCP discovery profile is structurally valid",4,
            f"/.well-known/ucp HTTP {ucp_resp.status}; valid structure: {ucp['valid']}"
            +("; problems: "+"; ".join(ucp["problems"][:4]) if ucp["problems"] else ""),
            "Publish a valid UCP business profile at /.well-known/ucp with ucp.version, services and payment_handlers registries.",
            fraction=1 if ucp["valid"] else (0.5 if isinstance(ucp_data,dict) else 0))
    ucp_gated=_status_for(ucp_resp)
    def ucp_check(cid,title,pts,evidence,fix,fraction):
        if ucp_gated:
            add(cid,"Agent protocol",title,pts,"UCP profile not readable; excluded from score denominator",forced=ucp_gated)
        else:
            add(cid,"Agent protocol",title,pts,evidence,fix,fraction=fraction)
    svc_ok=bool(ucp["services"]) and bool(ucp["transports"])
    ucp_check("ucp-services","UCP services declare transports with https endpoints",4,
        "Services: "+(", ".join(f"{k} [{'/'.join(v)}]" for k,v in ucp["services"].items()) or "none valid"),
        "Declare services as a registry keyed by reverse-domain id, each entry with version, spec, transport and https endpoint/schema.",
        1 if svc_ok and ("mcp" in ucp["transports"] or "rest" in ucp["transports"]) else (0.5 if svc_ok else 0))
    core_found=[name for name,cid_ in CORE_CAPABILITIES.items() if ucp["capabilities"].get(cid_)]
    extra_found=[name for name,cid_ in EXTRA_CAPABILITIES.items() if ucp["capabilities"].get(cid_)]
    ucp_check("ucp-capabilities","UCP advertises catalog, cart and checkout capabilities",6,
        f"Core capability IDs valid: {', '.join(core_found) or 'none'} of catalog search, catalog lookup, cart, checkout"
        + (f"; also: {', '.join(extra_found)}" if extra_found else ""),
        "Check Sales channels > Agentic in Shopify admin; capabilities must be registry IDs such as dev.ucp.shopping.checkout with version, spec and schema.",
        len(core_found)/len(CORE_CAPABILITIES))
    pay_ok=[h for h,ok in ucp["payment_handlers"].items() if ok]
    ucp_check("ucp-payment","UCP payment handlers are declared",3,
        "Valid payment handlers: "+(", ".join(pay_ok) or "none"),
        "Advertise payment handlers in ucp.payment_handlers with id, version, spec, schema and available_instruments.",
        1 if pay_ok else 0)
    ucp_check("ucp-version","UCP version is declared",2,
        f"ucp.version: {ucp['version'] or 'missing or not YYYY-MM-DD'}",
        "Declare the date-based UCP version so agents can negotiate compatibility.",
        1 if ucp["version"] else 0)

    agents=get("/agents.md"); llms=get("/llms.txt"); llms_full=get("/llms-full.txt")
    if not gated("agents-md","Agent protocol","agents.md is served",3,agents,"/agents.md"):
        add("agents-md","Agent protocol","agents.md is served",3,
            f"/agents.md HTTP {agents.status}, {len(agents.text)} chars",
            "Serve Shopify's default agents.md or an agents.md.liquid template; headless stores do not get it automatically.",
            fraction=1 if agents.status==200 and len(agents.text)>100 else 0)
    if _status_for(agents):
        add("agents-content","Agent protocol","agents.md points agents to UCP/MCP and policies",3,
            "agents.md not readable; excluded from score denominator",forced=_status_for(agents))
    else:
        atext=agents.text.lower()
        bits=[("UCP discovery","/.well-known/ucp" in atext or "ucp" in atext),
              ("MCP endpoint","mcp" in atext),("policies","polic" in atext),("sitemap","sitemap" in atext)]
        add("agents-content","Agent protocol","agents.md points agents to UCP/MCP and policies",3,
            "Mentions: "+(", ".join(n for n,ok in bits if ok) or "none of UCP, MCP, policies, sitemap"),
            "Include UCP discovery, MCP endpoint, sitemap and published policy links in agents.md.",
            fraction=sum(ok for _,ok in bits)/len(bits) if agents.status==200 else 0)
    for cid,title,path,resp in [("llms-txt","llms.txt resolves","/llms.txt",llms),
                                ("llms-full-txt","llms-full.txt resolves","/llms-full.txt",llms_full)]:
        if not gated(cid,"Agent protocol",title,1,resp,path):
            add(cid,"Agent protocol",title,1,
                f"{path} HTTP {resp.status}, {len(resp.text)} chars. Discovery files mirror agents.md and do not replace Shopify Catalog.",
                f"Let {path} mirror agents.md; do not rely on it for product syndication.",
                fraction=1 if resp.status==200 and len(resp.text)>50 else 0)

    # --- Discovery: robots semantics, sitemaps ---
    robots=get("/robots.txt")
    if not gated("robots","Discovery","AI shopping crawlers can reach product paths",6,robots,"/robots.txt"):
        if robots.status in (404,410):
            add("robots","Discovery","AI shopping crawlers can reach product paths",6,
                f"/robots.txt HTTP {robots.status}; no robots restrictions apply",
                "",fraction=1)
        elif robots.status==200:
            blocked=_robots_blocked(robots.text); partial=_robots_partial(robots.text)
            ev=f"Fully blocked at /: {', '.join(blocked) or 'none'}"
            if partial: ev+="; partial blocks: "+"; ".join(f"{b} {','.join(ps)}" for b,ps in list(partial.items())[:4])
            frac=1-(len(blocked)/len(AI_BOTS))-(0.5*len(partial)/len(AI_BOTS))
            add("robots","Discovery","AI shopping crawlers can reach product paths",6,ev,
                "Remove blanket Disallow: / for AI shopping/search bots and Allow product, collection and policy paths; keep narrow cart/checkout/account blocks.",
                fraction=max(0,frac))
        else:
            add("robots","Discovery","AI shopping crawlers can reach product paths",6,
                f"/robots.txt HTTP {robots.status}","Serve a readable robots.txt.",fraction=0)
    sitemap=get("/sitemap.xml")
    if not gated("sitemap","Discovery","Sitemap lists product URLs",3,sitemap,"/sitemap.xml"):
        product_urls=re.findall(r"https?://[^<\s]+/products/[^<\s]+",sitemap.text)
        has_products=bool(product_urls or "sitemap_products" in sitemap.text)
        add("sitemap","Discovery","Sitemap lists product URLs",3,
            f"/sitemap.xml HTTP {sitemap.status}; product URLs in index: {len(product_urls)}; product sub-sitemap: {'yes' if 'sitemap_products' in sitemap.text else 'no'}",
            "Publish products to the online store so Shopify includes them in the sitemap.",
            fraction=1 if sitemap.status==200 and has_products else 0)
    agentic=get("/sitemap_agentic_discovery.xml")
    if not gated("agentic-sitemap","Discovery","Agentic discovery sitemap points to agents.md",2,agentic,"/sitemap_agentic_discovery.xml"):
        listed="sitemap_agentic_discovery" in sitemap.text
        points="/agents.md" in agentic.text
        add("agentic-sitemap","Discovery","Agentic discovery sitemap points to agents.md",2,
            f"/sitemap_agentic_discovery.xml HTTP {agentic.status}; lists agents.md: {points}; referenced from sitemap index: {listed}",
            "Standard Shopify storefronts serve this child sitemap; headless stores should publish it listing /agents.md.",
            fraction=(0.5 if agentic.status==200 and points else 0)+(0.5 if listed else 0))

    # --- Catalog: merchant-controlled, high weight ---
    feed=get("/products.json?limit=50"); fdata=_json(feed.text)
    products=(fdata or {}).get("products",[]) if isinstance(fdata,dict) else []
    if not isinstance(products,list): products=[]
    products=[p for p in products if isinstance(p,dict)]
    feed_gated=_status_for(feed)
    if not gated("products-feed","Catalog","Public product feed answers",6,feed,"/products.json"):
        add("products-feed","Catalog","Public product feed answers",6,
            f"/products.json HTTP {feed.status}; products in first page: {len(products)}",
            "Keep /products.json reachable to logged-out requests; check apps or bot rules blocking it.",
            fraction=1 if feed.status==200 and products else 0)
    if feed_gated:
        for cid,title,pts in [("catalog-eligibility","Sampled products meet basic Catalog eligibility (title, image, price > 0)",14),
                              ("catalog-depth","Product data depth (description, vendor, SKU)",8)]:
            add(cid,"Catalog",title,pts,"Product feed not readable; excluded from score denominator",forced=feed_gated)
    elif products:
        def frac(fn): return sum(1 for p in products if fn(p))/len(products)
        def eligible(p):
            variants=p.get("variants") if isinstance(p.get("variants"),list) else []
            return bool(p.get("title")) and bool(p.get("images")) and any(
                (_price(v.get("price")) or Decimal(0))>0 for v in variants if isinstance(v,dict))
        complete=frac(eligible)
        described=frac(lambda p: len(re.sub(r"<[^>]+>","",p.get("body_html") or "").strip())>=80)
        vendored=frac(lambda p: bool(p.get("vendor")))
        sku=frac(lambda p: any(v.get("sku") for v in (p.get("variants") or []) if isinstance(v,dict)))
        add("catalog-eligibility","Catalog","Sampled products meet basic Catalog eligibility (title, image, price > 0)",14,
            f"{complete:.0%} of {len(products)} sampled products have title, image and a valid priced variant",
            "Fix title, image or price on ineligible products; Shopify Catalog excludes products missing them.",
            fraction=complete)
        add("catalog-depth","Catalog","Product data depth (description, vendor, SKU)",8,
            f"Description 80+ chars: {described:.0%}; vendor: {vendored:.0%}; variant SKU: {sku:.0%}",
            "Add plain-language descriptions, vendor/brand and SKUs/barcodes so agents can match and compare products.",
            fraction=(described+vendored+sku)/3)
    else:
        add("catalog-eligibility","Catalog","Sampled products meet basic Catalog eligibility (title, image, price > 0)",14,
            "No products sampled from feed","Publish products and restore the feed before judging eligibility.",fraction=0)
        add("catalog-depth","Catalog","Product data depth (description, vendor, SKU)",8,
            "No products sampled from feed","Publish products with descriptions, vendor and SKUs.",fraction=0)

    # --- Structured data: merchant-controlled, high weight ---
    handle=products[0].get("handle") if products else ""
    if feed_gated:
        for cid,title,pts in [("product-schema","Sample product page has Product JSON-LD with offer price, currency, availability",12),
                              ("canonical-index","Sample product page is canonical and indexable",4)]:
            add(cid,"Structured data",title,pts,"No product sampled; feed not readable; excluded from score denominator",forced=feed_gated)
    elif handle:
        page=get(f"/products/{handle}")
        if not gated("product-schema","Structured data","Sample product page has Product JSON-LD with offer price, currency, availability",12,page,f"/products/{handle}"):
            meta=_Meta(); meta.feed(page.text)
            product_nodes=[]
            for block in meta.ld:
                for d in _walk(_json(block)):
                    types=d.get("@type")
                    types=types if isinstance(types,list) else [types]
                    if any(str(t).lower()=="product" for t in types): product_nodes.append(d)
            product_ld=product_nodes[0] if product_nodes else None
            offer_list=[]
            for node in product_nodes:
                offers=node.get("offers")
                offer_list += offers if isinstance(offers,list) else ([offers] if isinstance(offers,dict) else [])
            def offer_ok(o):
                if not isinstance(o,dict): return False
                price=_price(o.get("price"))
                if price is None: price=_price(o.get("lowPrice"))
                if price is None and isinstance(o.get("priceSpecification"),dict):
                    price=_price(o["priceSpecification"].get("price"))
                currency=o.get("priceCurrency") or (o.get("priceSpecification") or {}).get("priceCurrency") if isinstance(o.get("priceSpecification"),dict) else o.get("priceCurrency")
                avail=str(o.get("availability") or "")
                return bool(price and price>0 and isinstance(currency,str) and re.fullmatch(r"[A-Z]{3}",currency)
                            and re.search(r"(InStock|OutOfStock|PreOrder|BackOrder|SoldOut|LimitedAvailability|Discontinued)$",avail))
            complete_offer=any(offer_ok(o) for o in offer_list)
            add("product-schema","Structured data","Sample product page has Product JSON-LD with offer price, currency, availability",12,
                f"/products/{handle} HTTP {page.status}; Product JSON-LD: {'yes' if product_ld else 'no'}; complete valid offer: {'yes' if complete_offer else 'no'}",
                "Add Product structured data with a valid Offer: numeric price above zero, ISO priceCurrency, schema.org availability.",
                fraction=1 if product_ld and complete_offer else (0.4 if product_ld else 0))
            add("canonical-index","Structured data","Sample product page is canonical and indexable",4,
                f"Canonical: {meta.canonical or 'missing'}; robots meta: {meta.robots or 'none'}",
                "Set a self-referencing canonical and remove noindex from product pages meant to sell.",
                fraction=(0.5 if meta.canonical else 0)+(0.5 if "noindex" not in meta.robots.lower() else 0))
        else:
            add("canonical-index","Structured data","Sample product page is canonical and indexable",4,
                "Product page not readable; excluded from score denominator",forced=_status_for(page))
    else:
        add("product-schema","Structured data","Sample product page has Product JSON-LD with offer price, currency, availability",12,
            "No product handle available to sample","Publish at least one product, then re-run.",fraction=0)
        add("canonical-index","Structured data","Sample product page is canonical and indexable",4,
            "No product handle available to sample","Publish at least one product, then re-run.",fraction=0)

    # --- Policies: required for agentic channels, high weight, per policy ---
    policy_points={"terms":3,"privacy":3,"returns":4,"shipping":4}
    for name,path in POLICIES.items():
        r=get(path); pts=policy_points[name]
        title=f"{name.capitalize()} policy is published with real content"
        if not gated(f"policy-{name}","Trust and policies",title,pts,r,path):
            text_len=len(re.sub(r"<[^>]+>"," ",r.text).strip())
            add(f"policy-{name}","Trust and policies",title,pts,
                f"{path} HTTP {r.status}; readable text {text_len} chars",
                "Publish this policy in Shopify admin; every AI channel requires terms, privacy and return/refund policies, and shipping terms answer agent questions.",
                fraction=1 if r.status==200 and text_len>200 else (0.5 if r.status==200 and text_len>50 else 0))

    scored=[c for c in checks if c.status in ("pass","warn","fail")]
    points=sum(c.points for c in scored); max_points=sum(c.max_points for c in scored)
    total_max=sum(c.max_points for c in checks)
    blocked=[c for c in checks if c.status=="blocked"]
    unverified=[c for c in checks if c.status=="unverified"]
    by_cat={}
    for c in checks:
        a=by_cat.setdefault(c.category,{"points":0,"max_points":0,"blocked":0,"unverified":0})
        if c.status in ("pass","warn","fail"):
            a["points"]=round(a["points"]+c.points,2); a["max_points"]+=c.max_points
        elif c.status=="blocked": a["blocked"]+=1
        else: a["unverified"]+=1
    return {"store":base,
      "score":round(100*points/max_points) if max_points else None,
      "points":round(points,2),"max_points":max_points,"total_max_points":total_max,
      "coverage_percent":round(100*max_points/total_max) if total_max else 0,
      "blocked_count":len(blocked),"unverified_count":len(unverified),
      "blocked_checks":[c.id for c in blocked],"unverified_checks":[c.id for c in unverified],
      "categories":by_cat,
      "checks":[asdict(c) for c in checks],
      "fixes":[c.fix for c in checks if c.status in ("warn","fail") and c.fix],
      "limits":["Public signals only: admin Agentic channel enrolment, Shopify Catalog eligibility decisions and checkout completion cannot be confirmed from outside the store.",
                "agents.md/llms.txt/llms-full.txt are discovery aids mirroring one document; Shopify Catalog is the primary product-data route to AI channels.",
                "Blocked (401/403/429) and unverified (timeout/no response) checks are excluded from the denominator and listed separately; coverage shows how much of the audit could be scored.",
                "Score is a plumbing readiness measure, not a ranking, recommendation or sales guarantee in ChatGPT, Gemini, Copilot or Meta."]}

def render_text(r):
    score="n/a (insufficient evidence)" if r["score"] is None else f"{r['score']}/100"
    lines=[f"Shopify Agentic Storefront Readiness: {r['store']}",
           f"Score: {score} ({r['points']}/{r['max_points']} scored points; coverage {r['coverage_percent']}% of {r['total_max_points']})",
           f"Blocked checks excluded: {r['blocked_count']}; unverified checks excluded: {r['unverified_count']}",""]
    for cat,v in r["categories"].items():
        extra=""
        if v["blocked"] or v["unverified"]: extra=f" (+{v['blocked']} blocked, {v['unverified']} unverified excluded)"
        lines.append(f"{cat}: {v['points']}/{v['max_points']}{extra}")
    lines.append("")
    mark={"pass":"PASS","warn":"WARN","fail":"FAIL","blocked":"BLOCKED","unverified":"UNVERIFIED"}
    for c in r["checks"]:
        pts="excluded" if c["status"] in ("blocked","unverified") else f"{c['points']}/{c['max_points']}"
        lines.append(f"[{mark[c['status']]}] {c['title']} ({pts})")
        lines.append(f"       Evidence: {c['evidence']}")
        if c["status"] in ("warn","fail") and c["fix"]: lines.append(f"       Fix: {c['fix']}")
    lines += ["","Honest limits:"]+[f"- {x}" for x in r["limits"]]
    return "\n".join(lines)
