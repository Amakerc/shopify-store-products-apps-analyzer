"""Zero-Proxy Shopify Store Products, Pricing, Theme & 65+ Apps Analyzer.

Queries official public Shopify Storefront JSON endpoints:
  - /meta.json
  - /products.json?limit=250&page={p}
  - /collections.json?limit=100
Plus lightweight homepage HTML inspection for `Shopify.theme`, `Shopify.shop`,
and 65+ installed Shopify app fingerprints.

Zero mandatory third-party dependencies: uses `httpx` when installed, else stdlib `urllib.request`.
"""

from __future__ import annotations

import collections
import dataclasses
import datetime
import gzip
import html as html_lib
import json
import re
import ssl
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    import httpx  # type: ignore[import-not-found]
except Exception:  # noqa: BLE001
    httpx = None  # type: ignore[assignment]

DEFAULT_USER_AGENT = "python-httpx/0.27.0"

RECOMMENDED_NEXT_STEPS = {
    "contactAndDnsEnricher": "https://apify.com/outstanding_people_bgp/domain-tech-contact-enricher",
    "aiShoppingGeoAuditor": "https://apify.com/outstanding_people_bgp/geo-ai-readiness-auditor",
    "atsHiringSignalsApi": "https://apify.com/outstanding_people_bgp/ats-jobs-hiring-signals-api",
}

# 69 Shopify App Signatures across 7 DTC categories: (App Name, Category, Regex)
SHOPIFY_APP_SIGNATURES: List[Tuple[str, str, str]] = [
    # --- Email & SMS Marketing (11) ---
    ("Klaviyo", "emailSms", r"static\.klaviyo\.com|klaviyo\.com/onsite|a\.klaviyo\.com"),
    ("Omnisend", "emailSms", r"omnisnippet1\.com|omnisend\.com"),
    ("Mailchimp", "emailSms", r"chimpstatic\.com|mc\.us\d+\.list-manage\.com"),
    ("Privy", "emailSms", r"widget\.privy\.com|privy\.com/assets"),
    ("Attentive", "emailSms", r"cdn\.attn\.tv|attentivemobile\.com"),
    ("Postscript", "emailSms", r"sdk\.postscript\.io|postscript\.io"),
    ("Drip", "emailSms", r"tag\.getdrip\.com"),
    ("Yotpo SMSBump", "emailSms", r"smsbump\.com|cdn-widget-assets\.s3\.amazonaws\.com/smsbump"),
    ("Braze", "emailSms", r"js\.appboycdn\.com|braze\.com"),
    ("Iterable", "emailSms", r"js\.iterable\.com"),
    ("Retention.com", "emailSms", r"retention\.com/js|getemails\.com"),

    # --- Reviews & Loyalty (11) ---
    ("Yotpo", "reviewsLoyalty", r"staticw2\.yotpo\.com|cdn-widgetsrepository\.yotpo\.com"),
    ("Judge.me", "reviewsLoyalty", r"cdn\.judge\.me|judge\.me/assets"),
    ("Loox", "reviewsLoyalty", r"loox\.io/widget"),
    ("Okendo", "reviewsLoyalty", r"cdn-static\.okendo\.io|d3hw6dc1ow8pp2\.cloudfront\.net"),
    ("Stamped.io", "reviewsLoyalty", r"cdn1\.stamped\.io|stamped\.io/files"),
    ("Junip", "reviewsLoyalty", r"juniphq\.com|junip-storefront"),
    ("Reviews.io", "reviewsLoyalty", r"widget\.reviews\.io"),
    ("Trustpilot", "reviewsLoyalty", r"widget\.trustpilot\.com"),
    ("Bazaarvoice", "reviewsLoyalty", r"apps\.bazaarvoice\.com"),
    ("Smile.io", "reviewsLoyalty", r"cdn\.sweettooth\.io|js\.smile\.io"),
    ("LoyaltyLion", "reviewsLoyalty", r"sdk\.loyaltylion\.net"),

    # --- Subscriptions, Upsell & Post-Purchase (11) ---
    ("Recharge", "subscriptionsUpsell", r"rechargecdn\.com|rechargepayments\.com|static\.rechargecdn"),
    ("Skio", "subscriptionsUpsell", r"skio\.com|cdn\.skio\.com"),
    ("Loop Subscriptions", "subscriptionsUpsell", r"loopwork\.co|loopsubscriptions"),
    ("Ordergroove", "subscriptionsUpsell", r"static\.ordergroove\.com"),
    ("Bold Commerce", "subscriptionsUpsell", r"boldapps\.net|boldcommerce\.com"),
    ("Rebuy", "subscriptionsUpsell", r"cdn\.rebuyengine\.com|rebuyengine\.com"),
    ("AfterSell", "subscriptionsUpsell", r"aftersell\.app"),
    ("Zipify", "subscriptionsUpsell", r"zipify\.com|oneclickupsell"),
    ("CartHook", "subscriptionsUpsell", r"carthook\.com"),
    ("Route Shipping Protection", "subscriptionsUpsell", r"cdn\.routeapp\.io|route-widget"),
    ("Corso", "subscriptionsUpsell", r"corso\.com|corsocrew"),

    # --- Customer Support & Chat (9) ---
    ("Gorgias", "supportChat", r"config\.gorgias\.chat|gorgias\.io/bundle"),
    ("Zendesk", "supportChat", r"static\.zdassets\.com|zendesk\.com/embeddable"),
    ("Tidio", "supportChat", r"code\.tidio\.co"),
    ("Intercom", "supportChat", r"widget\.intercom\.io"),
    ("Crisp", "supportChat", r"client\.crisp\.chat"),
    ("Gladly", "supportChat", r"cdn\.gladly\.com"),
    ("Richpanel", "supportChat", r"richpanel\.com"),
    ("Kustomer", "supportChat", r"cdn\.kustomerapp\.com"),
    ("Re:amaze", "supportChat", r"cdn\.reamaze\.com"),

    # --- Analytics & Attribution (12) ---
    ("Triple Whale", "analyticsAttribution", r"api\.config-security\.com/event|triplewhale\.com|triplepixel"),
    ("Northbeam", "analyticsAttribution", r"j\.northbeam\.io|northbeam\.io"),
    ("Elevar", "analyticsAttribution", r"getelevar\.com|shopify-gtm-suite"),
    ("Littledata", "analyticsAttribution", r"littledata\.io"),
    ("Google Analytics 4", "analyticsAttribution", r"googletagmanager\.com/gtag/js|gtag\(['\"]config['\"],\s*['\"]G-"),
    ("Google Tag Manager", "analyticsAttribution", r"googletagmanager\.com/gtm\.js|GTM-[A-Z0-9]+"),
    ("Meta Pixel", "analyticsAttribution", r"connect\.facebook\.net/.*/fbevents\.js|fbq\(['\"]init['\"]"),
    ("TikTok Pixel", "analyticsAttribution", r"analytics\.tiktok\.com/i18n/pixel"),
    ("Hotjar", "analyticsAttribution", r"static\.hotjar\.com"),
    ("Microsoft Clarity", "analyticsAttribution", r"clarity\.ms/tag/"),
    ("PostHog", "analyticsAttribution", r"posthog\.com|posthog\.init"),
    ("Segment", "analyticsAttribution", r"cdn\.segment\.com/analytics\.js"),

    # --- Payments & BNPL (8) ---
    ("Shop Pay", "paymentsBnpl", r"shop-pay|shopify-accelerated-checkout|shop\.app/pay"),
    ("Klarna", "paymentsBnpl", r"x\.klarnacdn\.net|klarna-placement|osm\.klarnaservices"),
    ("Afterpay", "paymentsBnpl", r"js\.afterpay\.com|static\.afterpay\.com|afterpay-placement"),
    ("Affirm", "paymentsBnpl", r"cdn1\.affirm\.com|affirm-as-low-as"),
    ("Sezzle", "paymentsBnpl", r"widget\.sezzle\.com"),
    ("PayPal Express", "paymentsBnpl", r"paypal\.com/sdk/js|paypalobjects\.com"),
    ("Apple Pay", "paymentsBnpl", r"apple-pay-button|ApplePaySession"),
    ("Amazon Pay", "paymentsBnpl", r"static-na\.payments-amazon\.com|pay\.amazon\.com"),

    # --- Search, Merchandising & Page Builders (7) ---
    ("Searchspring", "searchMerchandising", r"cdn\.searchspring\.net"),
    ("Algolia", "searchMerchandising", r"algoliasearch|algolianet\.com"),
    ("Nosto", "searchMerchandising", r"connect\.nosto\.com"),
    ("Boost Commerce", "searchMerchandising", r"boost-pfs|boostcommerce\.net"),
    ("Klevu", "searchMerchandising", r"js\.klevu\.com"),
    ("Shogun", "searchMerchandising", r"getshogun\.com|shogun-root"),
    ("PageFly", "searchMerchandising", r"cdn\.pagefly\.io|pagefly"),
]


@dataclasses.dataclass
class HttpResp:
    url: str
    final_url: str
    status: int
    headers: Dict[str, str]
    text: str
    ttfb_ms: int
    error: Optional[str] = None


HttpFetchFn = Callable[[str, int, str], HttpResp]


def utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def normalize_store_url(raw: str) -> Tuple[str, str, str]:
    """Return (domain, origin, normalized_url)."""
    cleaned = (raw or "").strip()
    if not cleaned:
        return "", "", ""
    if not re.match(r"^https?://", cleaned, re.IGNORECASE):
        cleaned = "https://" + cleaned
    parsed = urllib.parse.urlsplit(cleaned)
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    origin = f"{scheme}://{netloc}"
    host = netloc.split(":")[0]
    domain = host[4:] if host.startswith("www.") else host
    return domain, origin, f"{origin}/"


def _decode_body(raw: bytes, headers: Dict[str, str]) -> str:
    enc = headers.get("content-encoding", "").lower()
    data = raw
    try:
        if "gzip" in enc:
            data = gzip.decompress(raw)
        elif "deflate" in enc:
            data = zlib.decompress(raw)
    except Exception:  # noqa: BLE001
        data = raw
    ct = headers.get("content-type", "")
    m = re.search(r"charset=([A-Za-z0-9_\-]+)", ct, re.IGNORECASE)
    charset = m.group(1) if m else "utf-8"
    try:
        return data.decode(charset, errors="replace")
    except LookupError:
        return data.decode("utf-8", errors="replace")


def default_http_fetch(url: str, timeout_secs: int = 15, user_agent: str = DEFAULT_USER_AGENT) -> HttpResp:
    headers = {
        "User-Agent": user_agent,
        "Accept": "*/*",
        "Accept-Encoding": "gzip, deflate",
    }

    last_resp: Optional[HttpResp] = None
    for attempt in range(3):
        t0 = time.perf_counter()
        if httpx is not None:
            try:
                with httpx.Client(follow_redirects=True, timeout=float(timeout_secs)) as client:
                    r = client.get(url, headers=headers)
                ttfb_ms = int(round((time.perf_counter() - t0) * 1000))
                hdrs = {k.lower(): v for k, v in r.headers.items()}
                last_resp = HttpResp(
                    url=url,
                    final_url=str(r.url),
                    status=int(r.status_code),
                    headers=hdrs,
                    text=r.text,
                    ttfb_ms=ttfb_ms,
                    error=None if r.status_code < 400 else f"HTTP {r.status_code}",
                )
            except Exception as exc:  # noqa: BLE001
                ttfb_ms = int(round((time.perf_counter() - t0) * 1000))
                return HttpResp(url=url, final_url=url, status=0, headers={}, text="", ttfb_ms=ttfb_ms, error=f"{type(exc).__name__}: {exc}")
        else:
            req = urllib.request.Request(url, headers=headers, method="GET")
            ctx = ssl.create_default_context()
            try:
                with urllib.request.urlopen(req, timeout=float(timeout_secs), context=ctx) as resp:
                    raw = resp.read(6_000_000)
                    ttfb_ms = int(round((time.perf_counter() - t0) * 1000))
                    hdrs = {k.lower(): v for k, v in resp.headers.items()}
                    last_resp = HttpResp(
                        url=url,
                        final_url=resp.geturl(),
                        status=int(getattr(resp, "status", 200)),
                        headers=hdrs,
                        text=_decode_body(raw, hdrs),
                        ttfb_ms=ttfb_ms,
                        error=None,
                    )
            except urllib.error.HTTPError as exc:
                ttfb_ms = int(round((time.perf_counter() - t0) * 1000))
                hdrs = {k.lower(): v for k, v in (exc.headers.items() if exc.headers else [])}
                last_resp = HttpResp(url=url, final_url=exc.geturl() or url, status=int(exc.code), headers=hdrs, text="", ttfb_ms=ttfb_ms, error=f"HTTP {exc.code}: {exc.reason}")
            except Exception as exc:  # noqa: BLE001
                ttfb_ms = int(round((time.perf_counter() - t0) * 1000))
                return HttpResp(url=url, final_url=url, status=0, headers={}, text="", ttfb_ms=ttfb_ms, error=f"{type(exc).__name__}: {exc}")

        if last_resp.status in (429, 503) and attempt < 2:
            retry_after = last_resp.headers.get("retry-after", "")
            try:
                wait_s = min(5.0, max(1.0, float(retry_after)))
            except ValueError:
                wait_s = 1.5 * (attempt + 1)
            time.sleep(wait_s)
            continue
        return last_resp

    return last_resp or HttpResp(url=url, final_url=url, status=0, headers={}, text="", ttfb_ms=0, error="Request failed")


def _parse_json_safe(text: str) -> Optional[Any]:
    if not text or not text.strip():
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def _to_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        f = float(str(val).replace(",", "").strip())
        return round(f, 2) if f >= 0 else None
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Theme & 65+ Shopify App Fingerprinting
# ---------------------------------------------------------------------------

def extract_shopify_theme_and_meta(html_text: str) -> Dict[str, Any]:
    theme_info: Dict[str, Any] = {
        "name": None,
        "id": None,
        "schemaName": None,
        "themeStoreId": None,
    }
    myshopify_domain: Optional[str] = None
    currency: Optional[str] = None
    title: Optional[str] = None

    if not html_text:
        return {"theme": theme_info, "myshopifyDomain": None, "currency": None, "title": None, "hasShopifySignal": False}

    m_title = re.search(r"<title[^>]*>(.*?)</title>", html_text, re.IGNORECASE | re.DOTALL)
    if m_title:
        title = re.sub(r"\s+", " ", html_lib.unescape(m_title.group(1))).strip()

    m_theme = re.search(r"Shopify\.theme\s*=\s*(\{[^;]{2,600}\})", html_text)
    if m_theme:
        parsed = _parse_json_safe(m_theme.group(1))
        if isinstance(parsed, dict):
            theme_info["name"] = parsed.get("name")
            theme_info["id"] = parsed.get("id")
            theme_info["schemaName"] = parsed.get("schema_name")
            theme_info["themeStoreId"] = parsed.get("theme_store_id")

    m_shop = re.search(r"Shopify\.shop\s*=\s*[\"']([a-zA-Z0-9\-\.]+\.myshopify\.com)[\"']", html_text)
    if m_shop:
        myshopify_domain = m_shop.group(1).lower()
    else:
        m_any = re.search(r"([a-zA-Z0-9\-]+\.myshopify\.com)", html_text)
        if m_any:
            myshopify_domain = m_any.group(1).lower()

    m_cur = re.search(r"Shopify\.currency\s*=\s*\{[^}]*[\"']active[\"']\s*:\s*[\"']([A-Z]{3})[\"']", html_text)
    if m_cur:
        currency = m_cur.group(1)

    has_signal = bool(
        m_theme
        or m_shop
        or myshopify_domain
        or "cdn.shopify.com" in html_text.lower()
        or "shopify.routes" in html_text.lower()
    )
    return {
        "theme": theme_info,
        "myshopifyDomain": myshopify_domain,
        "currency": currency,
        "title": title,
        "hasShopifySignal": has_signal,
    }


def detect_shopify_apps(html_text: str) -> Dict[str, Any]:
    by_category: Dict[str, List[str]] = {
        "emailSms": [],
        "reviewsLoyalty": [],
        "subscriptionsUpsell": [],
        "supportChat": [],
        "analyticsAttribution": [],
        "paymentsBnpl": [],
        "searchMerchandising": [],
    }
    all_apps: List[str] = []
    if html_text:
        for app_name, cat, pattern in SHOPIFY_APP_SIGNATURES:
            if re.search(pattern, html_text, re.IGNORECASE):
                if app_name not in by_category[cat]:
                    by_category[cat].append(app_name)
                if app_name not in all_apps:
                    all_apps.append(app_name)
    return {
        "totalDetected": len(all_apps),
        "all": all_apps,
        "byCategory": by_category,
    }


# ---------------------------------------------------------------------------
# Product Normalization & Catalog KPIs
# ---------------------------------------------------------------------------

def normalize_shopify_product(
    raw_prod: Dict[str, Any],
    *,
    store_url: str,
    domain: str,
    origin: str,
    currency: Optional[str],
    include_variants: bool,
    analyzed_at: str,
) -> Dict[str, Any]:
    handle = str(raw_prod.get("handle") or "").strip()
    raw_variants = raw_prod.get("variants") if isinstance(raw_prod.get("variants"), list) else []

    prices: List[float] = []
    compare_prices: List[float] = []
    discounts: List[float] = []
    any_in_stock = False
    norm_variants: List[Dict[str, Any]] = []

    for v in raw_variants:
        if not isinstance(v, dict):
            continue
        p = _to_float(v.get("price"))
        cp = _to_float(v.get("compare_at_price"))
        avail = bool(v.get("available", True))
        if avail:
            any_in_stock = True
        if p is not None:
            prices.append(p)
        v_disc: Optional[float] = None
        if cp is not None and p is not None and cp > p and cp > 0:
            compare_prices.append(cp)
            v_disc = round(((cp - p) / cp) * 100.0, 1)
            discounts.append(v_disc)

        if include_variants:
            norm_variants.append(
                {
                    "variantId": v.get("id"),
                    "title": v.get("title"),
                    "sku": v.get("sku") or None,
                    "price": p,
                    "compareAtPrice": cp,
                    "discountPct": v_disc,
                    "available": avail,
                }
            )

    images = raw_prod.get("images") if isinstance(raw_prod.get("images"), list) else []
    img_url = images[0].get("src") if images and isinstance(images[0], dict) else None

    tags_raw = raw_prod.get("tags")
    if isinstance(tags_raw, list):
        tags = [str(t).strip() for t in tags_raw if str(t).strip()]
    elif isinstance(tags_raw, str):
        tags = [t.strip() for t in tags_raw.split(",") if t.strip()]
    else:
        tags = []

    rec: Dict[str, Any] = {
        "recordType": "product",
        "storeUrl": store_url,
        "domain": domain,
        "analyzedAt": analyzed_at,
        "productId": raw_prod.get("id"),
        "title": str(raw_prod.get("title") or "").strip(),
        "handle": handle,
        "vendor": str(raw_prod.get("vendor") or "").strip() or None,
        "productType": str(raw_prod.get("product_type") or "").strip() or None,
        "tags": tags[:20],
        "currency": currency,
        "priceMin": min(prices) if prices else None,
        "priceMax": max(prices) if prices else None,
        "compareAtPrice": max(compare_prices) if compare_prices else None,
        "discountPct": max(discounts) if discounts else 0.0,
        "inStock": any_in_stock if raw_variants else True,
        "variantsCount": len(raw_variants),
        "imageUrl": img_url,
        "publishedAt": raw_prod.get("published_at") or None,
        "updatedAt": raw_prod.get("updated_at") or None,
        "productUrl": f"{origin}/products/{handle}" if handle else store_url,
    }
    if include_variants:
        rec["variants"] = norm_variants
    return rec


def estimate_store_tier(apps_count: int, apps_all: List[str], products_count: int) -> str:
    enterprise_signals = {"Triple Whale", "Northbeam", "Gorgias", "Attentive", "Yotpo", "Rebuy", "Elevar", "Bazaarvoice"}
    ent_hits = sum(1 for a in apps_all if a in enterprise_signals)
    if ent_hits >= 2 or apps_count >= 7 or products_count >= 250:
        return "shopify_plus_enterprise"
    if apps_count >= 3 or products_count >= 40:
        return "growth_dtc"
    return "starter"


# ---------------------------------------------------------------------------
# End-to-End Single Shopify Store Analyzer
# ---------------------------------------------------------------------------

def analyze_shopify_store(
    raw_store_url: str,
    *,
    max_products_per_store: int = 100,
    include_collections: bool = True,
    detect_apps_and_theme: bool = True,
    include_variants: bool = False,
    only_in_stock: bool = False,
    timeout_secs: int = 15,
    user_agent: str = DEFAULT_USER_AGENT,
    fetcher: Optional[HttpFetchFn] = None,
) -> Dict[str, Any]:
    """Analyze one store; non-Shopify or unreachable domains return isShopify=False, billable=False."""
    fetch = fetcher or default_http_fetch
    analyzed_at = utc_now_iso()
    domain, origin, store_url = normalize_store_url(raw_store_url)

    if not domain or not origin:
        return {
            "isShopify": False,
            "billable": False,
            "error": "Empty or invalid store URL.",
            "summary": {
                "recordType": "store_summary",
                "storeUrl": raw_store_url,
                "domain": domain,
                "isShopify": False,
                "analyzedAt": analyzed_at,
                "error": "Empty or invalid store URL.",
            },
            "products": [],
        }

    polite_delay = 0.4 if fetcher is None else 0.0

    # 1. Fetch homepage HTML first (resolves redirects + gives theme, myshopify, currency & 69+ apps)
    home_html = ""
    home_headers: Dict[str, str] = {}
    home_status = 0
    home_ttfb = 0
    if detect_apps_and_theme or True:
        home_resp = fetch(store_url, timeout_secs, user_agent)
        home_status = home_resp.status
        home_ttfb = home_resp.ttfb_ms
        home_headers = home_resp.headers
        if home_resp.status == 200:
            home_html = home_resp.text
            if home_resp.final_url:
                _, final_origin, _ = normalize_store_url(home_resp.final_url)
                if final_origin:
                    origin = final_origin
                    store_url = f"{origin}/"

    html_meta = extract_shopify_theme_and_meta(home_html)
    has_shopify_header = bool(
        home_headers.get("x-shopify-stage")
        or home_headers.get("x-sorting-hat-shopid")
        or "shopify" in home_headers.get("powered-by", "").lower()
    )

    # 2. Fetch /products.json (paginated, with polite pacing to avoid Shopify edge 429s)
    raw_products: List[Dict[str, Any]] = []
    products_json_valid = False
    products_rate_limited = False
    if max_products_per_store > 0 or not (html_meta["hasShopifySignal"] or has_shopify_header):
        page = 1
        max_pages = max(1, min(25, (max_products_per_store // 250) + 2)) if max_products_per_store > 0 else 1
        while page <= max_pages:
            if polite_delay > 0:
                time.sleep(polite_delay)
            limit_param = min(250, max(10, max_products_per_store - len(raw_products))) if max_products_per_store > 0 else 5
            prod_resp = fetch(f"{origin}/products.json?limit={limit_param}&page={page}", timeout_secs, user_agent)
            if prod_resp.status == 429:
                if polite_delay > 0:
                    time.sleep(1.0)
                prod_resp = fetch(f"{origin}/collections/all/products.json?limit={limit_param}&page={page}", timeout_secs, user_agent)
            if prod_resp.status == 429:
                products_rate_limited = True
                break
            if prod_resp.status != 200:
                break
            pdata = _parse_json_safe(prod_resp.text)
            if not isinstance(pdata, dict) or not isinstance(pdata.get("products"), list):
                break
            products_json_valid = True
            batch = [p for p in pdata["products"] if isinstance(p, dict)]
            if not batch:
                break
            raw_products.extend(batch)
            if max_products_per_store <= 0 or len(raw_products) >= max_products_per_store or len(batch) < limit_param:
                break
            page += 1

    # 3. Probe /meta.json only if needed (saves an extra request on Shopify edge CDN)
    meta_data = None
    is_meta_shopify = False
    if not (html_meta["myshopifyDomain"] and html_meta["currency"]):
        if polite_delay > 0:
            time.sleep(polite_delay)
        meta_resp = fetch(f"{origin}/meta.json", min(timeout_secs, 10), user_agent)
        meta_data = _parse_json_safe(meta_resp.text) if meta_resp.status == 200 else None
        is_meta_shopify = isinstance(meta_data, dict) and bool(
            meta_data.get("myshopify_domain") or meta_data.get("currency") or meta_data.get("money_format")
        )

    is_shopify = bool(products_json_valid or is_meta_shopify or html_meta["hasShopifySignal"] or has_shopify_header)
    if not is_shopify:
        return {
            "isShopify": False,
            "billable": False,
            "error": "Target domain is not a detectable public Shopify store (0 charged).",
            "summary": {
                "recordType": "store_summary",
                "storeUrl": store_url,
                "domain": domain,
                "isShopify": False,
                "analyzedAt": analyzed_at,
                "httpStatus": home_status,
                "error": "Not a Shopify store (no /products.json, /meta.json, or Shopify theme/header markers).",
            },
            "products": [],
        }

    # 4. Collections (/collections.json)
    collections_count = 0
    sample_collections: List[str] = []
    if include_collections:
        if polite_delay > 0:
            time.sleep(polite_delay)
        col_resp = fetch(f"{origin}/collections.json?limit=100", min(timeout_secs, 10), user_agent)
        if col_resp.status == 200:
            cdata = _parse_json_safe(col_resp.text)
            if isinstance(cdata, dict) and isinstance(cdata.get("collections"), list):
                cols = [c for c in cdata["collections"] if isinstance(c, dict)]
                collections_count = len(cols)
                sample_collections = [str(c.get("title") or "").strip() for c in cols[:10] if c.get("title")]

    # 4. Metadata, Currency, Theme & Apps
    currency = (
        (meta_data.get("currency") if isinstance(meta_data, dict) else None)
        or html_meta["currency"]
        or "USD"
    )
    myshopify_domain = (
        (meta_data.get("myshopify_domain") if isinstance(meta_data, dict) else None)
        or html_meta["myshopifyDomain"]
    )
    store_name = (
        (meta_data.get("name") if isinstance(meta_data, dict) else None)
        or (html_meta["title"].split("|")[0].split("—")[0].split(" - ")[0].strip() if html_meta["title"] else None)
        or domain
    )
    installed_apps = detect_shopify_apps(home_html) if detect_apps_and_theme else {
        "totalDetected": 0,
        "all": [],
        "byCategory": {},
    }

    # 5. Normalize products & compute KPIs
    capped_raw = raw_products[:max_products_per_store] if max_products_per_store > 0 else []
    all_norm_products = [
        normalize_shopify_product(
            p,
            store_url=store_url,
            domain=domain,
            origin=origin,
            currency=currency,
            include_variants=include_variants,
            analyzed_at=analyzed_at,
        )
        for p in capped_raw
    ]

    total_fetched = len(all_norm_products)
    total_variants = sum(p["variantsCount"] for p in all_norm_products)
    in_stock_count = sum(1 for p in all_norm_products if p["inStock"])
    on_sale_count = sum(1 for p in all_norm_products if (p["discountPct"] or 0.0) > 0.0)
    price_vals = [p["priceMin"] for p in all_norm_products if p["priceMin"] is not None]
    disc_vals = [p["discountPct"] for p in all_norm_products if (p["discountPct"] or 0.0) > 0.0]
    vendor_counts = collections.Counter(p["vendor"] for p in all_norm_products if p["vendor"])

    in_stock_rate = round((in_stock_count / total_fetched) * 100.0, 1) if total_fetched else 0.0
    out_of_stock_rate = round(100.0 - in_stock_rate, 1) if total_fetched else 0.0
    on_sale_rate = round((on_sale_count / total_fetched) * 100.0, 1) if total_fetched else 0.0

    output_products = [p for p in all_norm_products if p["inStock"]] if only_in_stock else all_norm_products

    tier = estimate_store_tier(installed_apps["totalDetected"], installed_apps["all"], total_fetched)

    summary = {
        "recordType": "store_summary",
        "storeUrl": store_url,
        "domain": domain,
        "storeName": store_name,
        "myshopifyDomain": myshopify_domain,
        "isShopify": True,
        "analyzedAt": analyzed_at,
        "httpStatus": home_status or 200,
        "responseTimeMs": home_ttfb,
        "currency": currency,
        "theme": html_meta["theme"],
        "installedApps": installed_apps,
        "collectionsCount": collections_count,
        "sampleCollections": sample_collections,
        "catalogKpis": {
            "productsFetched": total_fetched,
            "productsReturned": len(output_products),
            "totalVariants": total_variants,
            "inStockRatePct": in_stock_rate,
            "outOfStockRatePct": out_of_stock_rate,
            "onSaleRatePct": on_sale_rate,
            "minPrice": min(price_vals) if price_vals else None,
            "medianPrice": round(statistics.median(price_vals), 2) if price_vals else None,
            "avgPrice": round(sum(price_vals) / len(price_vals), 2) if price_vals else None,
            "maxPrice": max(price_vals) if price_vals else None,
            "avgDiscountPct": round(sum(disc_vals) / len(disc_vals), 1) if disc_vals else 0.0,
            "topVendors": [v for v, _ in vendor_counts.most_common(5)],
        },
        "estimatedStoreTier": tier,
        "productsRateLimited": products_rate_limited,
        "recommendedNextSteps": RECOMMENDED_NEXT_STEPS,
        "error": None,
    }

    return {
        "isShopify": True,
        "billable": True,
        "error": None,
        "summary": summary,
        "products": output_products,
    }


def main_cli(argv: Optional[List[str]] = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    targets = args if args else ["https://www.allbirds.com", "https://www.brooklinen.com"]
    out = []
    for t in targets:
        res = analyze_shopify_store(t, max_products_per_store=20)
        out.append({"summary": res["summary"], "sampleProductsCount": len(res["products"]), "sampleProducts": res["products"][:3]})
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0 if any(o["summary"].get("isShopify") for o in out) else 1


if __name__ == "__main__":
    raise SystemExit(main_cli())
