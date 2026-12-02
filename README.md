# Shopify Store Products, Pricing & Apps Analyzer (No Proxy)

**Extract full Shopify product catalogs, variants, pricing/discount/stock KPIs, theme details, and 69+ installed Shopify apps from any public store — zero proxies, zero headless browsers, ~1.5 seconds per store.**

Built for **e-commerce agencies, DTC brand analysts, Shopify app SaaS sales teams, Clay/n8n/Make workflows, and AI agents via Apify MCP**.

---

## Why Teams Use This Instead of Slow Browser Shopify Scrapers

| Feature | Legacy Browser Shopify Scrapers | This Zero-Proxy Analyzer (`$0.02/store` + `$0.001/product`) |
| :--- | :---: | :---: |
| **Full Storefront Catalog (`/products.json` pagination)** | Slow Playwright rendering + proxy costs | ✅ Pure HTTP JSON — ~10x faster, ~98% lower compute cost |
| **Pricing, Discount & Stock KPIs** (`min/median/avg/maxPrice`, `onSaleRatePct`, `outOfStockRatePct`) | Raw product dump only | ✅ Pre-computed `catalogKpis` per store |
| **69+ Installed Shopify App Fingerprints** (Klaviyo, Yotpo, Recharge, Gorgias, Triple Whale, Rebuy, Shop Pay, Klarna) | Not included | ✅ 7 DTC categories + `Shopify.theme` & `*.myshopify.com` |
| **Store Tier Estimation** (`starter` / `growth_dtc` / `shopify_plus_enterprise`) | Not included | ✅ Automatically scored from app stack & SKU count |
| **Honest Non-Shopify Protection** | Often charges for errors / non-Shopify sites | ✅ Returns `isShopify: false` and charges **$0.00** |

---

## Transparent Pay-Per-Event (PPE) Pricing

Zero proxy surcharges, zero browser memory overhead, and **honest billing** — non-Shopify or unreachable URLs are **never charged**.

| Event (`event_name`) | Price (USD) | When Charged |
| :--- | :---: | :--- |
| `apify-actor-start` | **`$0.0001`** | Once per Actor run startup |
| `store-analyzed` | **`$0.02`** | Per verified public Shopify store analyzed (includes theme, 69+ apps, collections & catalog KPIs) |
| `product-extracted` | **`$0.001`** | Per normalized product record extracted (`$1.00` per 1,000 products) |

> **Cost Example:** Analyzing **20 competitor Shopify stores** × 100 products each (2,000 products + 20 full app-stack & pricing KPI summaries) costs only **$2.40 total**! Or set `maxProductsPerStore: 0` to scan **1,000 Shopify stores for theme & installed apps** for just **$20.00**.

---

## Input Example

```json
{
  "storeUrls": [
    "https://www.allbirds.com",
    "https://www.brooklinen.com"
  ],
  "maxProductsPerStore": 100,
  "includeCollections": true,
  "detectAppsAndTheme": true,
  "includeVariants": false,
  "onlyInStock": false,
  "maxConcurrency": 5,
  "timeoutSecs": 15
}
```

---

## Output Examples (Dataset JSON)

### 1. Store Intelligence Summary (`recordType: "store_summary"`)

```json
{
  "recordType": "store_summary",
  "storeUrl": "https://ridge.com/",
  "domain": "ridge.com",
  "storeName": "The Ridge",
  "myshopifyDomain": "ridge-wallet.myshopify.com",
  "isShopify": true,
  "currency": "USD",
  "theme": {
    "name": "Ridge Production",
    "id": 142891024,
    "schemaName": "Custom"
  },
  "installedApps": {
    "totalDetected": 8,
    "all": ["Klaviyo", "Attentive", "Yotpo", "Gorgias", "Rebuy", "Triple Whale", "Shop Pay", "Afterpay"],
    "byCategory": {
      "emailSms": ["Klaviyo", "Attentive"],
      "reviewsLoyalty": ["Yotpo"],
      "subscriptionsUpsell": ["Rebuy"],
      "supportChat": ["Gorgias"],
      "analyticsAttribution": ["Triple Whale"],
      "paymentsBnpl": ["Shop Pay", "Afterpay"],
      "searchMerchandising": []
    }
  },
  "collectionsCount": 28,
  "catalogKpis": {
    "productsFetched": 100,
    "productsReturned": 100,
    "totalVariants": 342,
    "inStockRatePct": 91.0,
    "outOfStockRatePct": 9.0,
    "onSaleRatePct": 24.0,
    "minPrice": 15.0,
    "medianPrice": 95.0,
    "avgPrice": 108.4,
    "maxPrice": 395.0,
    "avgDiscountPct": 18.5,
    "topVendors": ["The Ridge"]
  },
  "estimatedStoreTier": "shopify_plus_enterprise",
  "recommendedNextSteps": {
    "contactAndDnsEnricher": "https://apify.com/outstanding_people_bgp/domain-tech-contact-enricher",
    "aiShoppingGeoAuditor": "https://apify.com/outstanding_people_bgp/geo-ai-readiness-auditor"
  }
}
```

### 2. Normalized Product Record (`recordType: "product"`)

```json
{
  "recordType": "product",
  "domain": "ridge.com",
  "productId": 7890123456,
  "title": "The Ridge Wallet — Matte Black",
  "handle": "matte-black-aluminum",
  "vendor": "The Ridge",
  "productType": "Wallets",
  "currency": "USD",
  "priceMin": 95.0,
  "priceMax": 95.0,
  "compareAtPrice": 115.0,
  "discountPct": 17.4,
  "inStock": true,
  "variantsCount": 2,
  "productUrl": "https://ridge.com/products/matte-black-aluminum"
}
```

---

## Use with AI Agents via Apify MCP (`mcp.apify.com`)

```json
{
  "mcpServers": {
    "apify-shopify-analyzer": {
      "url": "https://mcp.apify.com?actors=outstanding_people_bgp/shopify-store-products-apps-analyzer",
      "headers": {
        "Authorization": "Bearer YOUR_APIFY_TOKEN"
      }
    }
  }
}
```

---

## Complete 4-Actor Zero-Proxy Intelligence Suite & Support

- **DTC Store Contact, Email & DNS Enricher (Actor #2)**: [Website Tech Stack, Emails & Contacts Enricher](https://apify.com/outstanding_people_bgp/domain-tech-contact-enricher) — find store owner/support emails, Google Workspace vs. M365 MX, and DMARC health.
- **ChatGPT Shopping / AI Search Visibility (Actor #1)**: [GEO & AI Search Readiness Auditor](https://apify.com/outstanding_people_bgp/geo-ai-readiness-auditor) — audit whether ChatGPT, Claude & Perplexity can index your Shopify store (`robots.txt`, `/llms.txt`, JSON-LD).
- **Hiring Velocity & Expansion Signals (Actor #3)**: [ATS Jobs & Hiring Signals API](https://apify.com/outstanding_people_bgp/ats-jobs-hiring-signals-api) — track live open roles across Greenhouse, Lever, Ashby, SmartRecruiters & Workable.
- **Local MCP & AI Repo Auditor**: [AgentGuard CLI (hengfudev.xyz)](https://hengfudev.xyz/)
- **Support & Custom Signatures**: [support@hengfudev.xyz](mailto:support@hengfudev.xyz)
