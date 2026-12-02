"""Apify Actor async entrypoint for Shopify Store Products, Pricing & Apps Analyzer."""

from __future__ import annotations

import asyncio
import json
import sys
from typing import Any, Dict, List

from .shopify_analyzer import analyze_shopify_store, normalize_store_url

try:
    from apify import Actor  # type: ignore[import-not-found]
except Exception:  # noqa: BLE001
    Actor = None  # type: ignore[assignment]


def _extract_store_urls(actor_input: Dict[str, Any]) -> List[str]:
    urls: List[str] = []
    seen = set()

    def _add(raw: str) -> None:
        dom, _, norm = normalize_store_url(raw)
        if dom and dom not in seen:
            seen.add(dom)
            urls.append(norm)

    for key in ("storeUrls", "urls", "startUrls"):
        for item in actor_input.get(key) or []:
            if isinstance(item, str):
                _add(item)
            elif isinstance(item, dict) and item.get("url"):
                _add(str(item["url"]))

    if not urls:
        _add("https://www.allbirds.com")
        _add("https://www.brooklinen.com")
    return urls[:200]


async def _safe_charge(event_name: str, count: int = 1) -> bool:
    """Charge PPE event; returns False only if user reached max charge limit."""
    if Actor is None or count <= 0:
        return True
    try:
        res = await Actor.charge(event_name=event_name, count=count)
        if getattr(res, "event_charge_limit_reached", False):
            Actor.log.warning(f"Charge limit reached while charging '{event_name}'. Stopping remaining stores gracefully.")
            return False
    except Exception as exc:  # noqa: BLE001
        Actor.log.debug(f"PPE charge skipped for '{event_name}' in local/non-PPE mode: {exc}")
    return True


async def main() -> None:
    # Standalone CLI mode when `apify` SDK is not installed locally
    if Actor is None:
        targets = sys.argv[1:] if len(sys.argv) > 1 else ["https://www.allbirds.com"]
        results = []
        for t in targets:
            res = analyze_shopify_store(t, max_products_per_store=25, include_collections=True, detect_apps_and_theme=True)
            results.append({"summary": res["summary"], "productsCount": len(res["products"]), "sampleProducts": res["products"][:3]})
        print(json.dumps(results, indent=2, ensure_ascii=False))
        return

    async with Actor:
        actor_input = await Actor.get_input() or {}
        store_urls = _extract_store_urls(actor_input)
        max_products = max(0, min(5000, int(actor_input.get("maxProductsPerStore", 100))))
        include_collections = bool(actor_input.get("includeCollections", True))
        detect_apps = bool(actor_input.get("detectAppsAndTheme", actor_input.get("includeAppsAndTheme", True)))
        include_variants = bool(actor_input.get("includeVariants", False))
        only_in_stock = bool(actor_input.get("onlyInStock", False))
        max_concurrency = max(1, min(15, int(actor_input.get("maxConcurrency", 5))))
        timeout_secs = max(5, min(45, int(actor_input.get("timeoutSecs", 15))))

        Actor.log.info(
            f"Starting Shopify Store Analyzer for {len(store_urls)} store(s) "
            f"(maxProductsPerStore={max_products}, detectAppsAndTheme={detect_apps}, onlyInStock={only_in_stock})"
        )

        sem = asyncio.Semaphore(max_concurrency)
        limit_reached = False

        async def _process_store(url: str) -> None:
            nonlocal limit_reached
            if limit_reached:
                return
            async with sem:
                if limit_reached:
                    return
                Actor.log.info(f"Analyzing store: {url}")
                res = await asyncio.to_thread(
                    analyze_shopify_store,
                    url,
                    max_products_per_store=max_products,
                    include_collections=include_collections,
                    detect_apps_and_theme=detect_apps,
                    include_variants=include_variants,
                    only_in_stock=only_in_stock,
                    timeout_secs=timeout_secs,
                )

                summary = res["summary"]
                products = res["products"]

                # Honest PPE billing: strictly $0 charged for non-Shopify or unreachable domains
                if res.get("billable") and res.get("isShopify"):
                    if not await _safe_charge("store-analyzed", 1):
                        limit_reached = True

                    if products and not limit_reached:
                        if not await _safe_charge("product-extracted", len(products)):
                            limit_reached = True

                    await Actor.push_data(summary)
                    if products:
                        await Actor.push_data(products)
                else:
                    Actor.log.warning(f"Skipped billing for non-Shopify/unreachable URL {url}: {res.get('error')}")
                    await Actor.push_data(summary)

        await asyncio.gather(*(_process_store(u) for u in store_urls))
        Actor.log.info("Shopify Store Analyzer run completed.")
