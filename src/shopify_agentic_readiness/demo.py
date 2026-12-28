"""Fictional store fixture. No network, no real merchant data."""
import json
from .checker import Response
HOME='<html><head></head><body class="shopify-section"><img src="https://cdn.shopify.com/x.png">Fictional Ferns</body></html>'
def _cap(name): return [{"version":"2026-08-25","spec":f"https://ucp.dev/2026-08-25/specification/{name}","schema":f"https://ucp.dev/2026-08-25/schemas/{name}.json"}]
UCP=json.dumps({"ucp":{"version":"2026-08-25",
 "services":{"dev.ucp.shopping":[{"version":"2026-08-25","spec":"https://ucp.dev/2026-08-25/specification/overview/","transport":"mcp","endpoint":"https://fern.example/api/ucp/mcp","schema":"https://ucp.dev/2026-08-25/services/shopping/mcp.openrpc.json"}],
             "dev.ucp.common":[{"version":"2026-08-25","spec":"https://ucp.dev/2026-08-25/specification/overview/","transport":"embedded","schema":"https://ucp.dev/2026-08-25/services/common/embedded.openrpc.json"}]},
 "capabilities":{"dev.ucp.shopping.catalog.search":_cap("catalog/search"),"dev.ucp.shopping.catalog.lookup":_cap("catalog/lookup"),
   "dev.ucp.shopping.cart":_cap("cart"),"dev.ucp.shopping.checkout":_cap("checkout"),
   "dev.ucp.shopping.permalink":_cap("permalink"),"dev.ucp.common.ask":_cap("ask")},
 "payment_handlers":{"dev.shopify.shop_pay":[{"id":"shop_pay_demo","version":"2026-08-25","spec":"https://shopify.dev/ucp/shop-pay-handler","schema":"https://shopify.dev/ucp/schemas/shop-pay-config.json","available_instruments":[{"type":"shop_pay"}]}]}}})
AGENTS="# Agent Instructions\nUCP discovery: /.well-known/ucp\nMCP endpoint: /api/ucp/mcp\nPolicies: /policies/shipping-policy /policies/refund-policy\nSitemap: /sitemap.xml\n"
PRODUCTS='{"products":[{"title":"Fictional Fern","handle":"fictional-fern","vendor":"Fern Co","body_html":"<p>A fictional low-light fern for demo purposes, with care notes, pot size, delivery and returns explained in plain language for shoppers and agents.</p>","images":[{"src":"https://example.invalid/fern.png"}],"variants":[{"price":"24.00","sku":"FERN-1","available":true}]}]}'
PAGE="""<html><head><link rel="canonical" href="https://fern.example/products/fictional-fern">
<script type="application/ld+json">{"@context":"https://schema.org","@graph":[{"@type":"WebPage","name":"Fictional Fern"},{"@type":["Product"],"name":"Fictional Fern","offers":{"@type":"Offer","price":"24.00","priceCurrency":"GBP","availability":"https://schema.org/InStock"}}]}</script>
</head><body>Fictional Fern</body></html>"""
POLICY="<html><body>"+"Plain policy text for fictional shoppers. "*20+"</body></html>"
SITEMAP='<?xml version="1.0"?><sitemapindex><sitemap><loc>https://fern.example/sitemap_agentic_discovery.xml</loc></sitemap><sitemap><loc>https://fern.example/sitemap_products_1.xml</loc></sitemap></sitemapindex>'
AGENTIC_SITEMAP='<?xml version="1.0"?><urlset><url><loc>https://fern.example/agents.md</loc></url></urlset>'
class DemoFetcher:
    def fetch(self,url):
        routes=[("/.well-known/ucp",UCP),("/sitemap_agentic_discovery.xml",AGENTIC_SITEMAP),
          ("/agents.md",AGENTS),("/llms-full.txt",AGENTS),("/llms.txt",AGENTS),
          ("/robots.txt","User-agent: *\nDisallow: /cart\nDisallow: /checkout\nSitemap: https://fern.example/sitemap.xml\n"),
          ("/sitemap.xml",SITEMAP),
          ("/products.json",PRODUCTS),("/products/fictional-fern",PAGE),("/policies/",POLICY)]
        for suffix,text in routes:
            if suffix in url: return Response(url,200,text)
        return Response(url,200,HOME)
