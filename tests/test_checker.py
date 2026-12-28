import contextlib, io, json, sys, unittest
sys.path.insert(0,"src")
from shopify_agentic_readiness.checker import (
    audit, normalize_base, parse_ucp, robots_allowed, validate_public_https_url,
    _robots_blocked, _robots_partial, Response)
from shopify_agentic_readiness.demo import DemoFetcher, UCP
from shopify_agentic_readiness.mcp_server import handle
from shopify_agentic_readiness.cli import main as cli_main

class Empty:
    def fetch(self,url): return Response(url,404,"not found")
class Blocked:
    def fetch(self,url): return Response(url,403,"bot wall")
class Timeout:
    def fetch(self,url): return Response(url,0,"",{},"timed out")
class MapFetcher:
    def __init__(self,routes,default=(404,"")): self.routes=routes; self.default=default
    def fetch(self,url):
        for suffix,(status,text) in self.routes.items():
            if suffix in url: return Response(url,status,text)
        return Response(url,self.default[0],self.default[1])
def by_id(r): return {c["id"]:c for c in r["checks"]}

class TestScoring(unittest.TestCase):
    def test_demo_scores_100_full_coverage(self):
        r=audit("https://fern.example",fetcher=DemoFetcher())
        self.assertEqual(r["score"],100); self.assertEqual(r["coverage_percent"],100)
        self.assertEqual(r["blocked_count"],0); self.assertEqual(r["unverified_count"],0)
        ids=by_id(r)
        for cid in ("ucp-profile","ucp-services","ucp-capabilities","ucp-payment",
                    "llms-full-txt","agentic-sitemap","product-schema","policy-returns"):
            self.assertEqual(ids[cid]["status"],"pass",cid)
        self.assertEqual(r["total_max_points"],100)
    def test_empty_store_scores_low_with_fixes(self):
        r=audit("https://empty.example",fetcher=Empty())
        self.assertLess(r["score"],30); self.assertTrue(r["fixes"]); self.assertEqual(r["blocked_count"],0)
    def test_blocked_excluded_from_denominator(self):
        r=audit("https://blocked.example",fetcher=Blocked())
        self.assertIsNone(r["score"]); self.assertEqual(r["max_points"],0)
        self.assertGreater(r["blocked_count"],10); self.assertEqual(r["coverage_percent"],0)
        self.assertTrue(all(c["status"]=="blocked" for c in r["checks"]))
    def test_timeout_unverified_excluded(self):
        r=audit("https://slow.example",fetcher=Timeout())
        self.assertIsNone(r["score"]); self.assertGreater(r["unverified_count"],10)
        self.assertEqual(r["blocked_count"],0)
    def test_partial_block_only_excludes_blocked_checks(self):
        demo=DemoFetcher()
        class Partial:
            def fetch(self,url):
                if "/products.json" in url: return Response(url,429,"rate limited")
                return demo.fetch(url)
        r=audit("https://fern.example",fetcher=Partial())
        ids=by_id(r)
        self.assertEqual(ids["products-feed"]["status"],"blocked")
        self.assertEqual(ids["catalog-eligibility"]["status"],"blocked")
        self.assertEqual(ids["product-schema"]["status"],"blocked")
        self.assertLess(r["max_points"],100); self.assertGreater(r["score"],90)
        self.assertIn("products-feed",r["blocked_checks"])
    def test_weights_defaults_down_merchant_up(self):
        r=audit("https://fern.example",fetcher=DemoFetcher()); cats=r["categories"]
        self.assertEqual(cats["Catalog"]["max_points"],28)
        self.assertEqual(cats["Structured data"]["max_points"],16)
        self.assertEqual(cats["Trust and policies"]["max_points"],14)
        self.assertLess(cats["Agent protocol"]["max_points"],30)
    def test_normalize(self):
        self.assertEqual(normalize_base("example.com/path"),"https://example.com")
        with self.assertRaises(ValueError): normalize_base("https://user:pass@example.com")

class TestRobots(unittest.TestCase):
    def test_star_group_and_specific_override(self):
        text="User-agent: *\nDisallow: /\n\nUser-agent: GPTBot\nDisallow: /cart\n"
        self.assertTrue(robots_allowed(text,"GPTBot","/"))
        self.assertFalse(robots_allowed(text,"ClaudeBot","/"))
        self.assertEqual(_robots_blocked(text),[b for b in _robots_blocked(text) if b!="GPTBot"])
        self.assertNotIn("GPTBot",_robots_blocked(text))
    def test_grouped_agents_share_rules(self):
        text="User-agent: GPTBot\nUser-agent: ClaudeBot\nDisallow: /\n"
        self.assertEqual(set(_robots_blocked(text)),{"GPTBot","ClaudeBot"})
    def test_allow_longest_match_and_anchor(self):
        text="User-agent: *\nDisallow: /products/\nAllow: /products/public\nDisallow: /*.json$\n"
        self.assertFalse(robots_allowed(text,"GPTBot","/products/secret"))
        self.assertTrue(robots_allowed(text,"GPTBot","/products/public"))
        self.assertFalse(robots_allowed(text,"GPTBot","/products.json"))
        self.assertTrue(robots_allowed(text,"GPTBot","/products.json?x=1"))
    def test_allow_wins_tie_and_partial(self):
        text="User-agent: *\nDisallow: /products/\nAllow: /products/\nUser-agent: PerplexityBot\nDisallow: /collections/\n"
        self.assertTrue(robots_allowed(text,"GPTBot","/products/x"))
        self.assertEqual(_robots_partial(text)["PerplexityBot"],["/collections/"])
    def test_case_insensitive_agent_and_empty_disallow(self):
        text="user-agent: gptbot\ndisallow:\n"
        self.assertTrue(robots_allowed(text,"GPTBot","/anything"))

class TestUcp(unittest.TestCase):
    def test_structural_parse_demo(self):
        u=parse_ucp(json.loads(UCP))
        self.assertTrue(u["valid"]); self.assertEqual(u["version"],"2026-08-25")
        self.assertIn("mcp",u["transports"])
        self.assertTrue(u["capabilities"]["dev.ucp.shopping.checkout"])
        self.assertTrue(u["payment_handlers"]["dev.shopify.shop_pay"])
    def test_false_positive_strings_do_not_count(self):
        fake={"ucp":{"version":"2026-08-25","services":{},"payment_handlers":{},
               "description":"catalog cart checkout permalink ask payment mcp",
               "capabilities":{"dev.example.notes":[{"version":"2026-08-25","spec":"https://example.com/s","schema":"https://example.com/s.json","config":{"text":"dev.ucp.shopping.checkout catalog cart"}}]}}}
        u=parse_ucp(fake)
        self.assertNotIn("dev.ucp.shopping.checkout",u["capabilities"])
        self.assertEqual(u["transports"],[]); self.assertFalse(u["valid"])
    def test_capability_entry_must_be_complete(self):
        fake=json.loads(UCP)
        fake["ucp"]["capabilities"]["dev.ucp.shopping.checkout"]=[{"version":"2026-08-25"}]
        u=parse_ucp(fake)
        self.assertFalse(u["capabilities"]["dev.ucp.shopping.checkout"])
        self.assertTrue(any("checkout" in p for p in u["problems"]))
    def test_payment_handler_without_instruments_is_valid(self):
        # Real Shopify profiles omit available_instruments; checkout response
        # is authoritative for instruments.
        fake=json.loads(UCP)
        del fake["ucp"]["payment_handlers"]["dev.shopify.shop_pay"][0]["available_instruments"]
        self.assertTrue(parse_ucp(fake)["payment_handlers"]["dev.shopify.shop_pay"])
        fake["ucp"]["payment_handlers"]["dev.shopify.shop_pay"][0]["available_instruments"]=[{"nope":1}]
        self.assertFalse(parse_ucp(fake)["payment_handlers"]["dev.shopify.shop_pay"])
    def test_bad_transport_and_http_endpoint_flagged(self):
        fake=json.loads(UCP)
        fake["ucp"]["services"]["dev.ucp.shopping"][0]["transport"]="carrier-pigeon"
        fake["ucp"]["services"]["dev.ucp.common"][0]["endpoint"]="http://fern.example/mcp"
        u=parse_ucp(fake)
        self.assertTrue(any("transport" in p for p in u["problems"]))
        self.assertTrue(any("endpoint" in p for p in u["problems"]))

class TestCatalogStructuredPolicy(unittest.TestCase):
    def _audit_with(self,products,page):
        demo=DemoFetcher()
        class F:
            def fetch(self,url):
                if "/products.json" in url: return Response(url,200,json.dumps({"products":products}))
                if "/products/" in url: return Response(url,200,page)
                return demo.fetch(url)
        return audit("https://fern.example",fetcher=F())
    def test_malformed_prices_do_not_crash_or_count(self):
        products=[{"title":"A","handle":"a","vendor":"V","body_html":"x"*100,"images":[{}],
                   "variants":[{"price":"£24.00","sku":"1"}]},
                  {"title":"B","handle":"b","vendor":"V","body_html":"x"*100,"images":[{}],
                   "variants":[{"price":"24,00","sku":"2"}]},
                  {"title":"C","handle":"c","vendor":"V","body_html":"x"*100,"images":[{}],
                   "variants":[{"price":None,"sku":"3"}]},
                  {"title":"D","handle":"d","vendor":"V","body_html":"x"*100,"images":[{}],
                   "variants":[{"price":"10.00","sku":"4"}]}]
        r=self._audit_with(products,"<html></html>")
        self.assertEqual(by_id(r)["catalog-eligibility"]["points"],3.5)  # 1 of 4 x 14
    def test_jsonld_graph_and_aggregate_offer(self):
        page='''<html><head><link rel="canonical" href="https://fern.example/products/a">
        <script type="application/ld+json">{"@graph":[{"@type":"Organization"},
        {"@type":"Product","offers":[{"@type":"AggregateOffer","lowPrice":"9.99","priceCurrency":"GBP","availability":"https://schema.org/InStock"}]}]}</script>
        </head></html>'''
        products=[{"title":"A","handle":"a","vendor":"V","body_html":"x"*100,"images":[{}],"variants":[{"price":"9.99","sku":"1"}]}]
        r=self._audit_with(products,page)
        self.assertEqual(by_id(r)["product-schema"]["status"],"pass")
    def test_jsonld_malformed_price_fails_offer(self):
        page='''<html><head><script type="application/ld+json">
        {"@type":"Product","offers":{"price":"£9.99","priceCurrency":"pounds","availability":"yes"}}
        </script></head></html>'''
        products=[{"title":"A","handle":"a","vendor":"V","body_html":"x"*100,"images":[{}],"variants":[{"price":"9.99","sku":"1"}]}]
        r=self._audit_with(products,page)
        self.assertEqual(by_id(r)["product-schema"]["status"],"warn")
    def test_multiple_product_nodes_any_complete_offer(self):
        page='''<html><head>
        <script type="application/ld+json">{"@type":"Product","offers":{"price":105,"priceCurrency":"USD","availability":"https://schema.org/OutOfStock"}}</script>
        <script type="application/ld+json">{"@type":"Product","offers":null}</script>
        </head></html>'''
        products=[{"title":"A","handle":"a","vendor":"V","body_html":"x"*100,"images":[{}],"variants":[{"price":"105","sku":"1"}]}]
        r=self._audit_with(products,page)
        self.assertEqual(by_id(r)["product-schema"]["status"],"pass")
    def test_policy_blocked_excluded_others_scored(self):
        demo=DemoFetcher()
        class F:
            def fetch(self,url):
                if "refund-policy" in url: return Response(url,403,"wall")
                return demo.fetch(url)
        r=audit("https://fern.example",fetcher=F()); ids=by_id(r)
        self.assertEqual(ids["policy-returns"]["status"],"blocked")
        self.assertEqual(ids["policy-terms"]["status"],"pass")
        self.assertEqual(r["max_points"],96); self.assertEqual(r["score"],100)

class TestMcpAndCli(unittest.TestCase):
    def test_mcp_initialize_negotiates_protocol(self):
        out=handle({"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26"}})
        self.assertEqual(out["result"]["protocolVersion"],"2025-03-26")
        out=handle({"jsonrpc":"2.0","id":2,"method":"initialize","params":{"protocolVersion":"1999-01-01"}})
        self.assertEqual(out["result"]["protocolVersion"],"2025-06-18")
        tools=handle({"jsonrpc":"2.0","id":3,"method":"tools/list"})
        self.assertFalse(tools["result"]["tools"][0]["inputSchema"]["additionalProperties"])
    def test_mcp_ssrf_refused_structured(self):
        for url in ("https://127.0.0.1","https://10.0.0.5","https://[::1]","https://localhost",
                    "http://example.com","https://user:pass@example.com","https://169.254.169.254"):
            out=handle({"jsonrpc":"2.0","id":9,"method":"tools/call",
                        "params":{"name":"audit_shopify_store","arguments":{"url":url}}})
            self.assertTrue(out["result"]["isError"],url)
            self.assertEqual(out["result"]["structuredContent"]["error"]["code"],"ssrf_guard_refused")
    def test_mcp_dns_private_refused(self):
        def resolver(host,port,proto=0): return [(2,1,6,"",("192.168.1.10",443))]
        with self.assertRaises(ValueError):
            validate_public_https_url("https://store.example",resolver=resolver)
    def test_mcp_invalid_arguments_structured(self):
        out=handle({"jsonrpc":"2.0","id":4,"method":"tools/call",
                    "params":{"name":"audit_shopify_store","arguments":{"url":123,"extra":1}}})
        self.assertEqual(out["error"]["code"],-32602); self.assertEqual(out["error"]["data"]["field"],"url")
    def test_cli_fail_under_demo(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli_main(["--demo","--fail-under","70"]),0)
            self.assertEqual(cli_main(["--demo","--fail-under","101"]),1)
    def test_no_sales_guarantee_language(self):
        r=audit("https://fern.example",fetcher=DemoFetcher())
        self.assertIn("not a ranking"," ".join(r["limits"]))
if __name__=="__main__": unittest.main()
