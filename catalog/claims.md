# Facts that expire

Prices, limits and rules that shipkit depends on. Skills and agents cite the id instead of repeating the value, so a wrong
number is wrong in one place. After 90 days a row counts as stale: check its source again before relying on it. A
correction replaces the row.

| id | claim | checked | source |
|---|---|---|---|
| `apple-sdk-now` | iPhone and iPad uploads need Xcode 26 and the iOS 26 SDK or later. No macOS SDK minimum is stated. | 2026-12-23 | [requirements](https://developer.apple.com/news/upcoming-requirements/) |
| `apple-sdk-next` | From April 2027, iPhone and iPad uploads need the iOS 27 SDK and must target iOS 15 or later. | 2026-12-23 | [submissions](https://developer.apple.com/app-store/submissions/) |
| `apple-app-record` | The App Store Connect API cannot create an app record. Use the website. | 2026-12-23 | [apps](https://developer.apple.com/documentation/appstoreconnectapi/apps.md) |
| `apple-trader` | Apps without a verified trader status are removed from the EU App Store. | 2026-12-23 | [requirements](https://developer.apple.com/news/upcoming-requirements/) |
| `apple-quarantine` | Mac uploads must not contain files with the com.apple.quarantine attribute. | 2026-12-23 | [requirements](https://developer.apple.com/news/upcoming-requirements/) |
| `apple-sbp` | Small Business Program: 15% commission up to USD 1 million a year. Starts 15 days after the end of the fiscal month of approval. | 2026-12-23 | [program](https://developer.apple.com/app-store/small-business-program/) |
| `apple-pcc` | Private Cloud Compute models have no API cost for Small Business Program members with under 2 million first-time downloads who hold the entitlement. Daily limits apply; no number is published. | 2026-12-23 | [PCC](https://developer.apple.com/private-cloud-compute/) |
| `apple-screens-iphone` | iPhone screenshots: 1206x2622 or 1179x2556, and 1 to 10 of them. Read from a summary of the page, so confirm in App Store Connect. | 2026-12-23 | [sizes](https://developer.apple.com/help/app-store-connect/reference/app-information/screenshot-specifications) |
| `apple-screens-ipad` | iPad screenshots, if the app runs on iPad: 2064x2752 or 2048x2732. Read from a summary of the page. | 2026-12-23 | [sizes](https://developer.apple.com/help/app-store-connect/reference/app-information/screenshot-specifications) |
| `apple-screens-mac` | Mac screenshots: 1280x800, 1440x900, 2560x1600 or 2880x1800. Read from a summary of the page. | 2026-12-23 | [sizes](https://developer.apple.com/help/app-store-connect/reference/app-information/screenshot-specifications) |
| `gemini-regions` | Apps offered to users in the EEA, Switzerland or the UK may use only Gemini's paid services. | 2026-12-23 | [terms](https://ai.google.dev/gemini-api/terms) |
| `gemini-age` | Gemini may not be used in apps directed at, or likely to be accessed by, under-18s. | 2026-12-23 | [terms](https://ai.google.dev/gemini-api/terms) |
| `gemini-training` | Google uses free-tier content to improve its products, and people may read it. | 2026-12-23 | [terms](https://ai.google.dev/gemini-api/terms) |
| `cf-workers` | Workers Free: 100,000 requests a day, 10 ms CPU each. Requests over the limit fail. | 2026-12-23 | [limits](https://developers.cloudflare.com/workers/platform/limits/) |
| `cf-d1` | D1 Free: 5 million rows read and 100,000 written a day, 5 GB in total. Queries over the limit fail. | 2026-12-23 | [pricing](https://developers.cloudflare.com/d1/platform/pricing/) |
| `sb-free` | Supabase Free: 500 MB database, 5 GB egress, 50,000 monthly users, 2 active projects. Pauses after a week without use. What happens over quota is not stated. | 2026-12-23 | [pricing](https://supabase.com/pricing) |
| `gha-macos` | GitHub Free: 2,000 minutes a month for private repositories, with macOS counted 10 times. Standard runners are free for public ones. | 2026-12-23 | [billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) |
