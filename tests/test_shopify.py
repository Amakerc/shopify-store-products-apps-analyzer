"""Unit & Mock-Actor PPE billing tests for shopify-store-products-apps-analyzer (stdlib unittest only)."""

from __future__ import annotations

import asyncio
import json
import sys
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional
from unittest import mock

ACTOR_ROOT = Path(__file__).resolve().parent.parent
if str(ACTOR_ROOT) not in sys.path:
    sys.path.insert(0, str(ACTOR_ROOT))

import src.main as main_mod  # noqa: E402
from src.shopify_analyzer import (  # noqa: E402
    SHOPIFY_APP_SIGNATURES,
    HttpResp,
    analyze_shopify_store,
    detect_shopify_apps,
    extract_shopify_theme_and_meta,
)


def _resp(
    url: str,
    status: int = 200,
    text: str = "",
    headers: Optional[Dict[str, str]] = None,
    error: Optional[str] = None,
) -> HttpResp:
    h = {"content-type": "application/json" if url.endswith(".json") or ".json?" in url else "text/html"}
    if headers:
        h.update({k.lower(): v for k, v in headers.items()})
    return HttpResp(url=url, final_url=url, status=status, headers=h, text=text, ttfb_ms=75, error=error)


class TestShopifyAnalyzer(unittest.TestCase):
    def test_60_plus_app_signatures_and_theme_extraction(self) -> None:
        self.assertGreaterEqual(len(SHOPIFY_APP_SIGNATURES), 60)
        html = """
        <html><head><title>Acme Goods — Official Store</title>
        <script>
          Shopify.shop = "acme-goods.myshopify.com";
          Shopify.theme = {"name": "Dawn Custom", "id": 998877, "schema_name": "Dawn", "theme_store_id": 887};
          Shopify.currency = {"active": "USD", "rate": "1.0"};
        </script>
        <script src="https://static.klaviyo.com/onsite/js/klaviyo.js"></script>
        <script src="https://staticw2.yotpo.com/abc/widget.js"></script>
        <script src="https://static.rechargecdn.com/assets/js/widget.js"></script>
        <script src="https://config.gorgias.chat/gorgias-chat-bundle.js"></script>
        <script src="https://api.config-security.com/event/triplepixel.js"></script>
        <script src="https://x.klarnacdn.net/kp/lib/v1/api.js"></script>
        <script src="https://cdn.algolianet.com/algoliasearch.min.js"></script>
        </head><body>shop-pay</body></html>
        """
        meta = extract_shopify_theme_and_meta(html)
        self.assertTrue(meta["hasShopifySignal"])
        self.assertEqual(meta["myshopifyDomain"], "acme-goods.myshopify.com")
        self.assertEqual(meta["theme"]["name"], "Dawn Custom")
        self.assertEqual(meta["theme"]["id"], 998877)
        self.assertEqual(meta["currency"], "USD")

        apps = detect_shopify_apps(html)
        for expected in ("Klaviyo", "Yotpo", "Recharge", "Gorgias", "Triple Whale", "Klarna", "Shop Pay", "Algolia"):
            self.assertIn(expected, apps["all"])
        self.assertGreaterEqual(apps["totalDetected"], 8)

    def test_products_pagination_kpis_variants_and_in_stock_filter(self) -> None:
        home_html = (
            '<html><head><title>Ridge Test</title>'
            '<script>Shopify.shop="ridge-test.myshopify.com";Shopify.theme={"name":"Prod","id":12};</script>'
            '<script src="https://static.klaviyo.com/onsite/js/klaviyo.js"></script>'
            '<script src="https://config.gorgias.chat/bundle.js"></script>'
            '<script src="https://cdn.rebuyengine.com/onsite/js/rebuy.js"></script>'
            '</head><body></body></html>'
        )
        page1_products = [
            {
                "id": 1,
                "title": "Matte Black Wallet",
                "handle": "matte-black",
                "vendor": "Ridge",
                "product_type": "Wallets",
                "tags": ["edc", "bestseller"],
                "images": [{"src": "https://cdn.shopify.com/img1.jpg"}],
                "variants": [
                    {"id": 11, "title": "Cash Strap", "sku": "RW-1", "price": "80.00", "compare_at_price": "100.00", "available": True},
                    {"id": 12, "title": "Money Clip", "sku": "RW-2", "price": "85.00", "compare_at_price": "100.00", "available": False},
                ],
            },
            {
                "id": 2,
                "title": "Sold Out Keycase",
                "handle": "keycase",
                "vendor": "Ridge",
                "product_type": "Keys",
                "tags": "keys",
                "images": [],
                "variants": [
                    {"id": 21, "title": "Default", "sku": "RK-1", "price": "50.00", "compare_at_price": None, "available": False},
                ],
            },
        ]

        def fake_fetch(url: str, timeout: int, ua: str) -> HttpResp:
            if url.endswith("/meta.json"):
                return _resp(url, 200, json.dumps({"name": "Ridge Test", "currency": "USD", "myshopify_domain": "ridge-test.myshopify.com"}))
            if "/products.json?" in url:
                if "page=1" in url:
                    return _resp(url, 200, json.dumps({"products": page1_products}))
                return _resp(url, 200, json.dumps({"products": []}))
            if "/collections.json?" in url:
                return _resp(url, 200, json.dumps({"collections": [{"title": "Wallets"}, {"title": "Keys"}]}))
            return _resp(url, 200, home_html, {"x-shopify-stage": "production"})

        res = analyze_shopify_store(
            "ridge-test.example",
            max_products_per_store=50,
            include_collections=True,
            detect_apps_and_theme=True,
            include_variants=True,
            only_in_stock=True,
            fetcher=fake_fetch,
        )
        self.assertTrue(res["isShopify"])
        self.assertTrue(res["billable"])
        s = res["summary"]
        self.assertEqual(s["collectionsCount"], 2)
        self.assertEqual(s["catalogKpis"]["productsFetched"], 2)
        self.assertEqual(s["catalogKpis"]["productsReturned"], 1)  # only_in_stock filtered out sold-out product
        self.assertEqual(s["catalogKpis"]["inStockRatePct"], 50.0)
        self.assertEqual(s["catalogKpis"]["outOfStockRatePct"], 50.0)
        self.assertEqual(s["catalogKpis"]["onSaleRatePct"], 50.0)
        self.assertEqual(s["catalogKpis"]["avgDiscountPct"], 20.0)
        self.assertEqual(s["estimatedStoreTier"], "shopify_plus_enterprise")
        self.assertEqual(len(res["products"]), 1)
        self.assertEqual(len(res["products"][0]["variants"]), 2)
        self.assertEqual(res["products"][0]["discountPct"], 20.0)

    def test_non_shopify_site_not_billable(self) -> None:
        def non_shopify_fetch(url: str, timeout: int, ua: str) -> HttpResp:
            if ".json" in url:
                return _resp(url, 404, "Not Found")
            return _resp(url, 200, "<html><head><title>Plain Static Site</title></head><body>Hello world</body></html>")

        res = analyze_shopify_store("https://hengfudev.xyz", fetcher=non_shopify_fetch)
        self.assertFalse(res["isShopify"])
        self.assertFalse(res["billable"])
        self.assertEqual(res["products"], [])

    def test_mock_apify_actor_ppe_billing_and_zero_charge_for_non_shopify(self) -> None:
        charges: List[tuple[str, int]] = []
        pushed: List[Any] = []

        class _ChargeRes:
            event_charge_limit_reached = False

        class _FakeLog:
            def info(self, msg: str) -> None:
                pass

            def warning(self, msg: str) -> None:
                pass

            def debug(self, msg: str) -> None:
                pass

        class _FakeActor:
            log = _FakeLog()

            async def __aenter__(self) -> "_FakeActor":
                return self

            async def __aexit__(self, *args: Any) -> None:
                pass

            async def get_input(self) -> Dict[str, Any]:
                return {"storeUrls": ["https://goodshop.example", "https://notshopify.example"]}

            async def charge(self, event_name: str, count: int = 1) -> _ChargeRes:
                charges.append((event_name, count))
                return _ChargeRes()

            async def push_data(self, item: Any) -> None:
                pushed.append(item)

        def fake_analyze(url: str, **kwargs: Any) -> Dict[str, Any]:
            if "goodshop" in url:
                return {
                    "isShopify": True,
                    "billable": True,
                    "error": None,
                    "summary": {"recordType": "store_summary", "domain": "goodshop.example", "isShopify": True},
                    "products": [{"recordType": "product", "productId": i} for i in range(4)],
                }
            return {
                "isShopify": False,
                "billable": False,
                "error": "Not Shopify",
                "summary": {"recordType": "store_summary", "domain": "notshopify.example", "isShopify": False},
                "products": [],
            }

        with mock.patch.object(main_mod, "Actor", _FakeActor()), mock.patch.object(main_mod, "analyze_shopify_store", side_effect=fake_analyze):
            asyncio.run(main_mod.main())

        self.assertEqual(charges, [("store-analyzed", 1), ("product-extracted", 4)])
        self.assertEqual(len(pushed), 3)  # goodshop summary + 4 products batch + non-shopify summary


if __name__ == "__main__":
    unittest.main()
