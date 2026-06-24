"""
Forex News Sentiment & Impact Analysis — Backend API

Fetches news from MT Newswires (EDGE) and RSS feeds, analyzes each article
with Claude AI for sentiment and forex-pair impact, and aggregates results
into a per-pair summary.

Environment variables
---------------------
ANTHROPIC_API_KEY       Claude API key for AI sentiment analysis (required for
                        AI mode; falls back to keyword analysis if absent)
MT_NEWSWIRES_API_KEY    MT Newswires EDGE subscription key (optional)
MT_NEWSWIRES_BASE_URL   MT Newswires API base URL
                        (default: https://api.mtnewswires.com/v1)
"""

import os
import re
import json
import asyncio
import logging
import hashlib
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any

import httpx
import feedparser
import anthropic
import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# ──────────────────────────────────────────────────────────────
# LOGGING
# ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("ForexNewsBackend")

# ──────────────────────────────────────────────────────────────
# FASTAPI APP
# ──────────────────────────────────────────────────────────────
app = FastAPI(
    title="Forex News Sentiment API",
    description=(
        "Fetches financial news from MT Newswires and RSS feeds, "
        "performs Claude AI sentiment analysis, and maps impact to forex pairs."
    ),
    version="1.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ──────────────────────────────────────────────────────────────
# CONSTANTS
# ──────────────────────────────────────────────────────────────
FOREX_PAIRS = [
    "EURUSD", "GBPUSD", "USDJPY", "AUDUSD",
    "USDCAD", "USDCHF", "NZDUSD", "XAUUSD",
]

# Base currencies for each pair (first = quote currency driver)
PAIR_CURRENCIES: Dict[str, List[str]] = {
    "EURUSD": ["EUR", "USD"],
    "GBPUSD": ["GBP", "USD"],
    "USDJPY": ["USD", "JPY"],
    "AUDUSD": ["AUD", "USD"],
    "USDCAD": ["USD", "CAD"],
    "USDCHF": ["USD", "CHF"],
    "NZDUSD": ["NZD", "USD"],
    "XAUUSD": ["XAU", "USD"],
}

# Keywords that map text to a currency
CURRENCY_KEYWORDS: Dict[str, List[str]] = {
    "USD": [
        "dollar", "fed ", "federal reserve", "fomc", "us economy", "us gdp",
        "us inflation", "powell", "us treasury", "united states", "america",
        "us jobs", "nonfarm", "payroll", "us cpi", "us pce",
    ],
    "EUR": [
        "euro", "ecb", "european central bank", "eurozone", "lagarde",
        "germany", "german", "france", "french", "europe", "eu economy",
        "inflation in europe", "european commission",
    ],
    "GBP": [
        "pound", "sterling", "boe", "bank of england", "uk economy",
        "britain", "british", "brexit", "andrew bailey", "uk inflation",
        "uk gdp", "uk jobs",
    ],
    "JPY": [
        "yen", "boj", "bank of japan", "japan", "japanese", "ueda",
        "nikkei", "japan gdp", "japan inflation",
    ],
    "AUD": [
        "australian dollar", " aud", "rba", "reserve bank of australia",
        "australia", "australian economy", "aussie",
    ],
    "CAD": [
        "canadian dollar", " cad", "boc", "bank of canada",
        "canada", "canadian economy", "loonie",
    ],
    "CHF": [
        "swiss franc", " chf", "snb", "swiss national bank",
        "switzerland", "swiss economy",
    ],
    "NZD": [
        "new zealand", " nzd", "rbnz", "reserve bank of new zealand",
        "kiwi dollar",
    ],
    "XAU": [
        "gold price", "gold rally", "gold falls", "xau", "bullion",
        "precious metal", "gold demand", "gold sell",
    ],
}

# RSS feeds — ordered by reliability / forex relevance
RSS_FEEDS: Dict[str, str] = {
    "forexlive":          "https://www.forexlive.com/feed/news",
    "fxstreet":           "https://www.fxstreet.com/rss/news",
    "investing_forex":    "https://www.investing.com/rss/news_25.rss",
    "reuters_business":   "https://feeds.reuters.com/reuters/businessNews",
    "marketwatch":        "https://feeds.content.dowjones.io/public/rss/mw_realtimeheadlines",
    "cnbc_forex":         "https://www.cnbc.com/id/15839069/device/rss/rss.html",
    "ft_markets":         "https://www.ft.com/markets?format=rss",
    "dailyfx":            "https://www.dailyfx.com/feeds/all",
}

MT_NEWSWIRES_BASE_URL = os.getenv(
    "MT_NEWSWIRES_BASE_URL", "https://api.mtnewswires.com/v1"
)
MT_NEWSWIRES_API_KEY = os.getenv("MT_NEWSWIRES_API_KEY", "")

# Shared HTTP headers to mimic a browser (some feeds require this)
HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; ForexNewsSentimentBot/1.0; "
        "+https://github.com/sarbotrikbasu/analytics)"
    ),
    "Accept": "application/rss+xml, application/xml, text/xml, */*",
}

# ──────────────────────────────────────────────────────────────
# PYDANTIC MODELS
# ──────────────────────────────────────────────────────────────

class NewsArticle(BaseModel):
    id: str
    headline: str
    body: Optional[str] = None
    source: str
    published_at: str
    url: Optional[str] = None
    currencies_mentioned: List[str] = []


class PairImpact(BaseModel):
    pair: str
    direction: str        # UP | DOWN | NEUTRAL
    impact: str           # HIGH | MEDIUM | LOW
    reasoning: str


class SentimentResult(BaseModel):
    article_id: str
    headline: str
    source: str
    published_at: str
    sentiment: str        # BULLISH | BEARISH | NEUTRAL
    confidence: float     # 0.0 – 1.0
    summary: str
    affected_pairs: List[PairImpact] = []
    economic_themes: List[str] = []


class ForexImpactSummary(BaseModel):
    pair: str
    overall_sentiment: str      # BULLISH | BEARISH | NEUTRAL
    sentiment_score: float      # -1.0 (very bearish) → +1.0 (very bullish)
    article_count: int
    key_drivers: List[str]
    recommendation: str


class NewsAnalysisResponse(BaseModel):
    status: str
    timestamp: str
    source_mode: str            # "mt_newswires" | "rss" | "mixed"
    total_articles: int
    analysis_mode: str          # "claude_ai" | "keyword_fallback"
    articles: List[SentimentResult]
    forex_impact: List[ForexImpactSummary]


# ──────────────────────────────────────────────────────────────
# UTILITY HELPERS
# ──────────────────────────────────────────────────────────────

def _article_id(source: str, title: str) -> str:
    digest = hashlib.md5(f"{source}:{title}".encode()).hexdigest()[:12]
    return f"{source}_{digest}"


def detect_currencies(text: str) -> List[str]:
    """Return a list of currencies whose keywords appear in *text*."""
    text_lower = text.lower()
    return [
        ccy for ccy, keywords in CURRENCY_KEYWORDS.items()
        if any(kw in text_lower for kw in keywords)
    ]


def _is_forex_relevant(article: NewsArticle) -> bool:
    return bool(article.currencies_mentioned)


# ──────────────────────────────────────────────────────────────
# NEWS FETCHING — MT NEWSWIRES
# ──────────────────────────────────────────────────────────────

async def fetch_mt_newswires(
    dataset: str = "mt_newswires_global",
    last: int = 1,
    limit: int = 20,
) -> List[NewsArticle]:
    """
    Fetch from MT Newswires EDGE via their REST API.
    Requires MT_NEWSWIRES_API_KEY env var and an active EDGE subscription.
    """
    if not MT_NEWSWIRES_API_KEY:
        logger.info("MT_NEWSWIRES_API_KEY not set — skipping MT Newswires source")
        return []

    url = f"{MT_NEWSWIRES_BASE_URL}/data/EDGE/{dataset}"
    params = {"last": last, "limit": limit}
    headers = {**HTTP_HEADERS, "Authorization": f"Bearer {MT_NEWSWIRES_API_KEY}"}

    try:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            r = await client.get(url, params=params, headers=headers)
            r.raise_for_status()
            rows = r.json()
            if isinstance(rows, dict):
                rows = rows.get("data", rows.get("results", []))

            articles: List[NewsArticle] = []
            for row in rows:
                headline = row.get("headline") or ""
                body = row.get("body") or ""
                text = headline + " " + body
                articles.append(
                    NewsArticle(
                        id=_article_id("mt_newswires", headline),
                        headline=headline,
                        body=body or None,
                        source="mt_newswires",
                        published_at=row.get("releaseTime", row.get("date", "")),
                        url=None,
                        currencies_mentioned=detect_currencies(text),
                    )
                )
            logger.info(f"MT Newswires: fetched {len(articles)} articles from {dataset}")
            return articles

    except httpx.HTTPStatusError as e:
        logger.warning(f"MT Newswires HTTP error {e.response.status_code}: {e}")
    except Exception as e:
        logger.warning(f"MT Newswires fetch failed: {e}")
    return []


# ──────────────────────────────────────────────────────────────
# NEWS FETCHING — RSS FEEDS
# ──────────────────────────────────────────────────────────────

async def _fetch_single_rss(
    name: str,
    url: str,
    limit: int,
    client: httpx.AsyncClient,
) -> List[NewsArticle]:
    try:
        r = await client.get(url, headers=HTTP_HEADERS)
        feed = feedparser.parse(r.text)
        articles = []
        for entry in feed.entries[:limit]:
            headline = entry.get("title", "").strip()
            body = entry.get("summary", entry.get("description", "")) or ""
            # Strip HTML tags from body
            body_clean = re.sub(r"<[^>]+>", " ", body).strip() or None
            text = headline + " " + (body_clean or "")
            published = (
                entry.get("published")
                or entry.get("updated")
                or datetime.utcnow().isoformat()
            )
            articles.append(
                NewsArticle(
                    id=_article_id(name, headline),
                    headline=headline,
                    body=body_clean,
                    source=name,
                    published_at=str(published),
                    url=entry.get("link") or None,
                    currencies_mentioned=detect_currencies(text),
                )
            )
        logger.info(f"RSS [{name}]: {len(articles)} articles")
        return articles
    except Exception as e:
        logger.warning(f"RSS [{name}] failed: {e}")
        return []


async def fetch_rss_news(
    sources: Optional[List[str]] = None,
    limit_per_feed: int = 10,
) -> List[NewsArticle]:
    feeds = RSS_FEEDS
    if sources:
        feeds = {k: v for k, v in RSS_FEEDS.items() if k in sources}

    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
        tasks = [
            _fetch_single_rss(name, url, limit_per_feed, client)
            for name, url in feeds.items()
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

    all_articles: List[NewsArticle] = []
    for r in results:
        if isinstance(r, list):
            all_articles.extend(r)
    return all_articles


# ──────────────────────────────────────────────────────────────
# COMBINED NEWS FETCH
# ──────────────────────────────────────────────────────────────

async def fetch_all_news(
    sources: Optional[List[str]] = None,
    limit_per_source: int = 10,
) -> tuple[List[NewsArticle], str]:
    """
    Returns (articles, source_mode).
    Tries MT Newswires first; falls back to RSS feeds.
    """
    mt_articles: List[NewsArticle] = []

    if MT_NEWSWIRES_API_KEY:
        mt_articles = await fetch_mt_newswires(
            dataset="mt_newswires_global",
            last=1,
            limit=limit_per_source * 2,
        )

    rss_articles = await fetch_rss_news(
        sources=sources, limit_per_feed=limit_per_source
    )

    if mt_articles and rss_articles:
        source_mode = "mixed"
        combined = mt_articles + rss_articles
    elif mt_articles:
        source_mode = "mt_newswires"
        combined = mt_articles
    else:
        source_mode = "rss"
        combined = rss_articles

    # Deduplicate by id, keep forex-relevant only
    seen: set[str] = set()
    unique: List[NewsArticle] = []
    for a in combined:
        if a.id not in seen and _is_forex_relevant(a):
            seen.add(a.id)
            unique.append(a)

    return unique, source_mode


# ──────────────────────────────────────────────────────────────
# SENTIMENT ANALYSIS — CLAUDE AI
# ──────────────────────────────────────────────────────────────

_ANALYSIS_PROMPT = """\
You are a senior forex market analyst. Analyze the news article below and respond
with ONLY a valid JSON object — no markdown, no extra text.

Article Headline: {headline}
Article Body: {body}

JSON format (strict):
{{
  "sentiment": "BULLISH" | "BEARISH" | "NEUTRAL",
  "confidence": <float 0.0-1.0>,
  "summary": "<2-sentence market impact summary>",
  "affected_pairs": [
    {{
      "pair": "<one of: EURUSD GBPUSD USDJPY AUDUSD USDCAD USDCHF NZDUSD XAUUSD>",
      "direction": "UP" | "DOWN" | "NEUTRAL",
      "impact": "HIGH" | "MEDIUM" | "LOW",
      "reasoning": "<one concise sentence>"
    }}
  ],
  "economic_themes": ["<theme1>", "<theme2>"]
}}

Rules:
- Only include pairs that are genuinely affected by this news.
- "BULLISH" means positive for USD-denominated risk assets broadly.
  For each pair, "UP" means the pair's price goes up (e.g. EUR appreciates vs USD for EURUSD).
- economic_themes examples: inflation, rate hike, rate cut, recession, risk-off,
  geopolitical, central bank, employment, GDP, trade balance, commodity prices.
"""


async def _analyze_with_claude(
    article: NewsArticle,
    client: anthropic.AsyncAnthropic,
) -> SentimentResult:
    body_text = (article.body or "")[:1500] or "No article body available."
    try:
        msg = await client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1024,
            messages=[{
                "role": "user",
                "content": _ANALYSIS_PROMPT.format(
                    headline=article.headline,
                    body=body_text,
                ),
            }],
        )
        raw = msg.content[0].text.strip()
        # Extract JSON even if Claude wrapped it in markdown
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        data = json.loads(m.group() if m else raw)

        return SentimentResult(
            article_id=article.id,
            headline=article.headline,
            source=article.source,
            published_at=article.published_at,
            sentiment=data.get("sentiment", "NEUTRAL"),
            confidence=float(data.get("confidence", 0.5)),
            summary=data.get("summary", ""),
            affected_pairs=[PairImpact(**p) for p in data.get("affected_pairs", [])],
            economic_themes=data.get("economic_themes", []),
        )

    except Exception as e:
        logger.error(f"Claude analysis failed [{article.id}]: {e}")
        return _keyword_sentiment(article)


def _keyword_sentiment(article: NewsArticle) -> SentimentResult:
    """Rule-based keyword fallback when Claude is unavailable."""
    text = f"{article.headline} {article.body or ''}".lower()

    bullish_words = [
        "rise", "rises", "gain", "gains", "surge", "surges", "rally", "rallies",
        "strong", "strength", "growth", "beat", "beats", "exceed", "positive",
        "recovery", "hawkish", "rate hike", "tightening", "better than expected",
        "record high", "upgrade", "outperform",
    ]
    bearish_words = [
        "fall", "falls", "drop", "drops", "decline", "declines", "plunge",
        "weak", "weakness", "miss", "misses", "below", "negative", "recession",
        "rate cut", "dovish", "easing", "concern", "risk-off", "lower than expected",
        "record low", "downgrade", "underperform", "crisis", "default",
    ]

    b_score = sum(1 for w in bullish_words if w in text)
    br_score = sum(1 for w in bearish_words if w in text)
    gap = b_score - br_score

    if gap > 0:
        sentiment, confidence = "BULLISH", min(0.75, 0.35 + gap * 0.08)
    elif gap < 0:
        sentiment, confidence = "BEARISH", min(0.75, 0.35 + abs(gap) * 0.08)
    else:
        sentiment, confidence = "NEUTRAL", 0.40

    direction_map = {"BULLISH": "UP", "BEARISH": "DOWN", "NEUTRAL": "NEUTRAL"}
    direction = direction_map[sentiment]

    affected_pairs = []
    for pair, currencies in PAIR_CURRENCIES.items():
        if any(c in article.currencies_mentioned for c in currencies):
            # For USD-quoted pairs, USD bullish = pair DOWN
            if sentiment == "BULLISH" and pair.startswith("USD"):
                dir_adj = "DOWN"
            elif sentiment == "BEARISH" and pair.startswith("USD"):
                dir_adj = "UP"
            else:
                dir_adj = direction
            affected_pairs.append(
                PairImpact(
                    pair=pair,
                    direction=dir_adj,
                    impact="LOW",
                    reasoning="Keyword-based inference from article text.",
                )
            )

    return SentimentResult(
        article_id=article.id,
        headline=article.headline,
        source=article.source,
        published_at=article.published_at,
        sentiment=sentiment,
        confidence=round(confidence, 2),
        summary=f"Keyword analysis infers {sentiment.lower()} market sentiment.",
        affected_pairs=affected_pairs,
        economic_themes=[],
    )


async def analyze_articles(
    articles: List[NewsArticle],
) -> tuple[List[SentimentResult], str]:
    """Returns (results, analysis_mode)."""
    api_key = os.getenv("ANTHROPIC_API_KEY")

    if api_key:
        client = anthropic.AsyncAnthropic(api_key=api_key)
        results: List[SentimentResult] = []
        # Batch to respect rate limits (5 concurrent)
        for i in range(0, len(articles), 5):
            batch = articles[i : i + 5]
            batch_results = await asyncio.gather(
                *[_analyze_with_claude(a, client) for a in batch]
            )
            results.extend(batch_results)
            if i + 5 < len(articles):
                await asyncio.sleep(0.5)
        return results, "claude_ai"

    logger.warning("ANTHROPIC_API_KEY not set — using keyword fallback analysis")
    return [_keyword_sentiment(a) for a in articles], "keyword_fallback"


# ──────────────────────────────────────────────────────────────
# FOREX IMPACT AGGREGATION
# ──────────────────────────────────────────────────────────────

_IMPACT_WEIGHTS = {"HIGH": 1.0, "MEDIUM": 0.6, "LOW": 0.3}


def aggregate_forex_impact(
    results: List[SentimentResult],
) -> List[ForexImpactSummary]:
    pair_buckets: Dict[str, Dict] = {
        p: {"scores": [], "themes": [], "count": 0} for p in FOREX_PAIRS
    }

    for result in results:
        for pi in result.affected_pairs:
            if pi.pair not in pair_buckets:
                continue
            weight = _IMPACT_WEIGHTS.get(pi.impact, 0.3) * result.confidence
            score = (
                weight if pi.direction == "UP"
                else (-weight if pi.direction == "DOWN" else 0.0)
            )
            pair_buckets[pi.pair]["scores"].append(score)
            pair_buckets[pi.pair]["themes"].extend(result.economic_themes)
            pair_buckets[pi.pair]["count"] += 1

    summaries: List[ForexImpactSummary] = []
    for pair, data in pair_buckets.items():
        if data["count"] == 0:
            continue

        avg = sum(data["scores"]) / len(data["scores"])

        if avg > 0.15:
            overall, rec = (
                "BULLISH",
                f"News flow supports {pair} upside. Watch for breakout above resistance.",
            )
        elif avg < -0.15:
            overall, rec = (
                "BEARISH",
                f"Negative news flow weighs on {pair}. Monitor support levels.",
            )
        else:
            overall, rec = (
                "NEUTRAL",
                f"Mixed signals for {pair}. Await a clearer directional catalyst.",
            )

        # Top 3 most-mentioned themes
        theme_freq: Dict[str, int] = {}
        for t in data["themes"]:
            theme_freq[t] = theme_freq.get(t, 0) + 1
        top_themes = sorted(theme_freq, key=theme_freq.get, reverse=True)[:3]  # type: ignore[arg-type]

        summaries.append(
            ForexImpactSummary(
                pair=pair,
                overall_sentiment=overall,
                sentiment_score=round(avg, 4),
                article_count=data["count"],
                key_drivers=top_themes,
                recommendation=rec,
            )
        )

    # Sort by absolute score magnitude (most impactful first)
    summaries.sort(key=lambda x: abs(x.sentiment_score), reverse=True)
    return summaries


# ──────────────────────────────────────────────────────────────
# API ENDPOINTS
# ──────────────────────────────────────────────────────────────

@app.get("/", tags=["Health"])
def root():
    return {
        "status": "online",
        "service": "Forex News Sentiment API",
        "version": "1.0.0",
        "endpoints": {
            "GET /api/news":                  "Raw news articles (no analysis)",
            "GET /api/analyze":               "Fetch + analyze → sentiment + forex impact",
            "GET /api/forex_impact/{pair}":   "Focused analysis for one pair",
            "GET /api/sources":               "Configured news sources",
        },
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }


@app.get("/api/sources", tags=["Meta"])
def list_sources():
    return {
        "rss_feeds": list(RSS_FEEDS.keys()),
        "mt_newswires_enabled": bool(MT_NEWSWIRES_API_KEY),
        "claude_ai_enabled": bool(os.getenv("ANTHROPIC_API_KEY")),
    }


@app.get("/api/news", tags=["News"])
async def get_raw_news(
    sources: Optional[str] = Query(None, description="Comma-separated RSS source names"),
    limit: int = Query(10, ge=1, le=50),
    pair: Optional[str] = Query(None, description="Filter by pair, e.g. EURUSD"),
):
    """Return raw news articles without sentiment analysis."""
    source_list = sources.split(",") if sources else None
    articles, mode = await fetch_all_news(
        sources=source_list, limit_per_source=limit
    )

    if pair:
        pair = pair.upper()
        if pair in PAIR_CURRENCIES:
            c = PAIR_CURRENCIES[pair]
            articles = [a for a in articles if any(x in a.currencies_mentioned for x in c)]

    return {
        "status": "success",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "source_mode": mode,
        "total": len(articles),
        "articles": [a.model_dump() for a in articles],
    }


@app.get("/api/analyze", response_model=NewsAnalysisResponse, tags=["Analysis"])
async def analyze_forex_news(
    sources: Optional[str] = Query(None, description="Comma-separated RSS source names"),
    limit: int = Query(8, ge=1, le=25, description="Articles per source"),
    pair: Optional[str] = Query(None, description="Filter to a specific pair"),
    max_articles: int = Query(20, ge=1, le=50, description="Total article cap for analysis"),
):
    """
    Full pipeline: fetch news → filter forex-relevant → AI sentiment + impact analysis
    → aggregate per-pair forex impact summary.
    """
    source_list = sources.split(",") if sources else None
    articles, source_mode = await fetch_all_news(
        sources=source_list, limit_per_source=limit
    )

    if not articles:
        raise HTTPException(status_code=404, detail="No forex-relevant articles found.")

    if pair:
        pair = pair.upper()
        if pair in PAIR_CURRENCIES:
            c = PAIR_CURRENCIES[pair]
            articles = [a for a in articles if any(x in a.currencies_mentioned for x in c)]

    articles = articles[:max_articles]

    sentiment_results, analysis_mode = await analyze_articles(articles)
    forex_impact = aggregate_forex_impact(sentiment_results)

    return NewsAnalysisResponse(
        status="success",
        timestamp=datetime.utcnow().isoformat() + "Z",
        source_mode=source_mode,
        total_articles=len(sentiment_results),
        analysis_mode=analysis_mode,
        articles=sentiment_results,
        forex_impact=forex_impact,
    )


@app.get("/api/forex_impact/{pair}", tags=["Analysis"])
async def get_pair_impact(
    pair: str,
    limit: int = Query(10, ge=1, le=25),
):
    """Focused sentiment analysis and impact report for a single forex pair."""
    pair = pair.upper()
    if pair not in PAIR_CURRENCIES:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown pair '{pair}'. Valid: {', '.join(FOREX_PAIRS)}",
        )

    pair_currencies = PAIR_CURRENCIES[pair]
    articles, source_mode = await fetch_all_news(limit_per_source=limit)
    relevant = [
        a for a in articles
        if any(c in a.currencies_mentioned for c in pair_currencies)
    ][:15]

    if not relevant:
        return {
            "status": "success",
            "pair": pair,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "message": f"No forex-relevant articles found for {pair}.",
            "articles": [],
            "impact": None,
        }

    results, analysis_mode = await analyze_articles(relevant)
    forex_impact = aggregate_forex_impact(results)
    pair_impact = next((f for f in forex_impact if f.pair == pair), None)

    return {
        "status": "success",
        "pair": pair,
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "source_mode": source_mode,
        "analysis_mode": analysis_mode,
        "article_count": len(results),
        "articles": [r.model_dump() for r in results],
        "impact": pair_impact.model_dump() if pair_impact else None,
    }


# ──────────────────────────────────────────────────────────────
# MAIN
# ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8001, reload=False)
