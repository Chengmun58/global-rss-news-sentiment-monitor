# Financial, Tech & Crypto News Scraper + Sentiment API

<p align="left"><img src="https://chengmun58.github.io/pulselab-studio-portfolio/icons/news-sentiment.png" alt="Financial, Tech & Crypto News Scraper + Sentiment API" width="72" height="72" style="border-radius:14px;" /></p>

Fast, zero-API-key breaking news intelligence feed that aggregates, deduplicates, filters, and sentiment-scores global headlines across **Finance, Tech/AI, Crypto, live Google News search queries, and custom RSS/Atom feeds**.

## Built-in News Sources
- **Finance:** CNBC Business, MarketWatch, Google News Business
- **Tech & AI:** Hacker News, TechCrunch, The Verge
- **Crypto:** Cointelegraph, Decrypt
- **Dynamic Google News Queries:** Pass any stock ticker, brand, or topic (`"Nvidia AI"`, `"Bitcoin ETF"`, `"Malaysia economy"`)
- **Custom Feeds:** Add any public RSS or Atom feed URL

## Input Parameters

| Parameter | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `categories` | array | `["finance","tech","crypto"]` | Built-in news categories to pull |
| `googleNewsQueries` | array | `[]` | Dynamic Google News RSS topic searches |
| `customFeeds` | array | `[]` | Any extra public RSS/Atom feed URLs |
| `keywords` | array | `[]` | Optional keyword filter across title, summary & source |
| `maxResults` | integer | `40` | Maximum deduplicated newest-first articles |

## Example Output

```json
{
  "category": "finance",
  "source": "CNBC Business",
  "title": "Our top 10 things to watch in the stock market Wednesday",
  "summary": "Futures are indicating a small gain for the S&P 500 at the open after back-to-back down sessions.",
  "sentiment": "bullish",
  "sentimentScore": 0.5,
  "sentimentSignals": ["gain"],
  "publishedAtUtc": "2026-12-30T14:17:33Z",
  "url": "https://www.cnbc.com/investingclub/2026/12/30/our-top-10-things-to-watch-in-the-stock-market-wednesday.html"
}
```

## Quick Integration (Python & n8n / MCP)

```python
from apify_client import ApifyClient

client = ApifyClient("<YOUR_APIFY_TOKEN>")
run = client.actor("pulselabbbb/global-rss-news-sentiment-monitor").call(run_input={
    "categories": ["finance", "crypto"],
    "googleNewsQueries": ["Bitcoin ETF", "AI agents"],
    "maxResults": 25,
})
for news in client.dataset(run["defaultDatasetId"]).iterate_items():
    print(news["sentiment"], news["sentimentScore"], news["title"])
```

## Pricing & FAQ
- **Zero Start Fee (Pay-Per-Result):** `$0.00` start fee + `$0.0015` per deduplicated, sentiment-scored article (`$1.50` per 1,000 headlines). Built-in `$2` default max-charge safety cap, zero API keys, and zero proxy fees.
- **MCP AI Agent Ready:** Ships with full input, output, and dataset schemas so trading bots, daily newsletter generators, and AI research agents can fetch fresh market sentiment in ~3 seconds.
