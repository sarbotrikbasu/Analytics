"""
Forex News Sentiment Dashboard — Streamlit Frontend

Connects to the forex_news_backend.py FastAPI service and renders:
  • Per-pair sentiment impact cards
  • Sentiment score bar chart
  • Full article list with expandable AI analysis details
  • Filtering by sentiment, pair, confidence

Usage:
  streamlit run forex_news_frontend.py

Environment variables:
  FOREX_NEWS_API_URL   Backend URL (default: http://localhost:8001)
"""

import os
import time
from datetime import datetime
from typing import Optional, List, Dict, Any

import requests
import pandas as pd
import streamlit as st

# ──────────────────────────────────────────────────────────────
# CONFIG
# ──────────────────────────────────────────────────────────────
API_URL = os.getenv("FOREX_NEWS_API_URL", "http://localhost:8001")

FOREX_PAIRS = [
    "EURUSD", "GBPUSD", "USDJPY", "AUDUSD",
    "USDCAD", "USDCHF", "NZDUSD", "XAUUSD",
]

SENTIMENT_COLOR = {
    "BULLISH": "#00C851",
    "BEARISH": "#FF4444",
    "NEUTRAL": "#AAAAAA",
}
SENTIMENT_ICON = {"BULLISH": "↑", "BEARISH": "↓", "NEUTRAL": "→"}
DIRECTION_COLOR = {"UP": "#00C851", "DOWN": "#FF4444", "NEUTRAL": "#AAAAAA"}
DIRECTION_ICON  = {"UP": "↑",      "DOWN": "↓",      "NEUTRAL": "→"}
IMPACT_ORDER    = {"HIGH": 3,       "MEDIUM": 2,      "LOW": 1}

st.set_page_config(
    page_title="Forex News Sentiment",
    page_icon="📰",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ──────────────────────────────────────────────────────────────
# API HELPERS
# ──────────────────────────────────────────────────────────────

def _api_get(path: str, params: Dict = None, timeout: int = 120) -> Optional[Dict]:
    try:
        r = requests.get(f"{API_URL}{path}", params=params or {}, timeout=timeout)
        r.raise_for_status()
        return r.json()
    except requests.exceptions.ConnectionError:
        st.error(
            f"Cannot reach backend at **{API_URL}**. "
            "Make sure `forex_news_backend.py` is running on port 8001."
        )
    except requests.exceptions.Timeout:
        st.error("Request timed out. The analysis may be processing many articles — try fewer.")
    except requests.exceptions.HTTPError as e:
        st.error(f"API error {e.response.status_code}: {e.response.text[:300]}")
    except Exception as e:
        st.error(f"Unexpected error: {e}")
    return None


def fetch_analysis(pair: Optional[str], limit: int) -> Optional[Dict]:
    params: Dict = {"limit": limit, "max_articles": min(limit * 4, 50)}
    if pair and pair != "All Pairs":
        params["pair"] = pair
    return _api_get("/api/analyze", params)


def fetch_sources() -> Optional[Dict]:
    return _api_get("/api/sources", timeout=10)


# ──────────────────────────────────────────────────────────────
# COMPONENT HELPERS
# ──────────────────────────────────────────────────────────────

def _badge(text: str, color: str, extra_style: str = "") -> str:
    return (
        f'<span style="background:{color};color:#fff;padding:2px 8px;'
        f'border-radius:4px;font-size:0.8em;font-weight:700;{extra_style}">'
        f"{text}</span>"
    )


def impact_card(impact: Dict) -> None:
    pair      = impact["pair"]
    sentiment = impact["overall_sentiment"]
    score     = impact["sentiment_score"]
    count     = impact["article_count"]
    rec       = impact["recommendation"]
    drivers   = impact.get("key_drivers", [])
    color     = SENTIMENT_COLOR[sentiment]
    icon      = SENTIMENT_ICON[sentiment]

    driver_html = ""
    if drivers:
        tags = " ".join(
            f'<span style="background:#1e2130;border:1px solid #333;color:#ccc;'
            f'padding:1px 6px;border-radius:3px;font-size:0.72em">{d}</span>'
            for d in drivers
        )
        driver_html = f'<div style="margin-top:6px">{tags}</div>'

    st.markdown(
        f"""
        <div style="border:1px solid {color};border-radius:10px;padding:14px 16px;
                    background:#0e1117;height:100%">
            <div style="display:flex;justify-content:space-between;align-items:center">
                <span style="font-size:1.15em;font-weight:700;color:#fff">{pair}</span>
                <span style="font-size:0.75em;color:#777">{count} art.</span>
            </div>
            <div style="color:{color};font-size:1.6em;font-weight:800;margin:4px 0">
                {icon} {sentiment}
            </div>
            <div style="font-size:1.1em;color:#ddd;font-weight:600">
                Score: <span style="color:{color}">{score:+.3f}</span>
            </div>
            <div style="color:#bbb;font-size:0.78em;margin-top:6px;line-height:1.4">
                {rec}
            </div>
            {driver_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def article_expander(article: Dict) -> None:
    sentiment  = article["sentiment"]
    confidence = article["confidence"]
    color      = SENTIMENT_COLOR[sentiment]
    icon       = SENTIMENT_ICON[sentiment]
    pairs      = article.get("affected_pairs", [])
    themes     = article.get("economic_themes", [])
    summary    = article.get("summary", "")
    source     = article.get("source", "")
    pub        = article.get("published_at", "")

    label = f"{icon} {article['headline'][:110]}{'…' if len(article['headline']) > 110 else ''}"

    with st.expander(label, expanded=False):
        col_main, col_score = st.columns([3, 1])

        with col_score:
            score_color = "#00C851" if confidence > 0.65 else ("#FFA500" if confidence > 0.4 else "#AAAAAA")
            st.markdown(
                f"""
                <div style="border:1px solid {color};border-radius:8px;padding:12px;
                            text-align:center;background:#0e1117">
                    <div style="font-size:2em;color:{color}">{icon}</div>
                    <div style="font-weight:700;color:{color};font-size:1em">{sentiment}</div>
                    <div style="color:#888;font-size:0.78em;margin-top:6px">Confidence</div>
                    <div style="font-size:1.3em;font-weight:700;color:{score_color}">
                        {confidence:.0%}
                    </div>
                    <div style="color:#666;font-size:0.7em;margin-top:8px">
                        {source}<br>{pub[:16]}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        with col_main:
            if summary:
                st.markdown(f"**Market Takeaway:** {summary}")

            if themes:
                tags = " ".join(
                    f'<code style="font-size:0.8em">{t}</code>' for t in themes
                )
                st.markdown(f"**Themes:** {tags}", unsafe_allow_html=True)

            if pairs:
                st.markdown("**Forex Pair Impact:**")
                pair_cols = st.columns(min(len(pairs), 4))
                for idx, pi in enumerate(pairs):
                    dc = DIRECTION_COLOR.get(pi["direction"], "#AAAAAA")
                    di = DIRECTION_ICON.get(pi["direction"], "→")
                    imp_size = {"HIGH": "1em", "MEDIUM": "0.85em", "LOW": "0.75em"}.get(pi["impact"], "0.8em")
                    with pair_cols[idx % 4]:
                        st.markdown(
                            f"""
                            <div style="border:1px solid {dc};border-radius:6px;
                                        padding:8px 6px;text-align:center;background:#0e1117;
                                        margin-bottom:4px">
                                <div style="font-weight:700;color:#fff;font-size:0.95em">
                                    {pi['pair']}
                                </div>
                                <div style="color:{dc};font-size:1.3em;font-weight:800">
                                    {di} {pi['direction']}
                                </div>
                                <div style="color:#888;font-size:{imp_size}">
                                    {pi['impact']}
                                </div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                # Show first reasoning note
                if pairs[0].get("reasoning"):
                    st.caption(f"e.g. {pairs[0]['reasoning']}")


# ──────────────────────────────────────────────────────────────
# PAGE LAYOUT
# ──────────────────────────────────────────────────────────────

st.title("Forex News Sentiment Dashboard")
st.markdown(
    "AI-powered news sentiment analysis and real-time impact mapping "
    "for major forex instruments. Data from **MT Newswires** & **RSS feeds**; "
    "analysis by **Claude AI**."
)

# ── Sidebar ──────────────────────────────────────────────────

with st.sidebar:
    st.header("Controls")

    pair_options = ["All Pairs"] + FOREX_PAIRS
    selected_pair = st.selectbox("Filter by Pair", pair_options, index=0)

    articles_per_source = st.slider(
        "Articles per source", min_value=3, max_value=20, value=8,
        help="Higher = more coverage but slower analysis",
    )

    st.divider()

    auto_refresh = st.toggle("Auto-refresh (5 min)", value=False)

    analyze_btn = st.button(
        "Analyze Now", type="primary", use_container_width=True
    )

    st.divider()

    # Source status
    src_data = fetch_sources()
    if src_data:
        st.markdown("**Source Status**")
        mt_status = "✅ Active" if src_data.get("mt_newswires_enabled") else "❌ No API key"
        ai_status = "✅ Active" if src_data.get("claude_ai_enabled") else "⚠️ Keyword fallback"
        st.caption(f"MT Newswires: {mt_status}")
        st.caption(f"Claude AI: {ai_status}")
        feeds = src_data.get("rss_feeds", [])
        with st.expander(f"RSS Feeds ({len(feeds)})"):
            for f in feeds:
                st.caption(f"• {f}")

# ── Session state ─────────────────────────────────────────────

if "analysis_data" not in st.session_state:
    st.session_state["analysis_data"] = None
if "last_refresh" not in st.session_state:
    st.session_state["last_refresh"] = None
if "trigger_fetch" not in st.session_state:
    st.session_state["trigger_fetch"] = True

# Auto-refresh check
if (
    auto_refresh
    and st.session_state["last_refresh"]
    and (datetime.now() - st.session_state["last_refresh"]).seconds >= 300
):
    st.session_state["trigger_fetch"] = True

if analyze_btn:
    st.session_state["trigger_fetch"] = True

# ── Fetch data ────────────────────────────────────────────────

if st.session_state["trigger_fetch"]:
    with st.spinner("Fetching news and running AI analysis… (may take 20–60 s)"):
        data = fetch_analysis(
            pair=selected_pair if selected_pair != "All Pairs" else None,
            limit=articles_per_source,
        )
    if data:
        st.session_state["analysis_data"] = data
        st.session_state["last_refresh"] = datetime.now()
    st.session_state["trigger_fetch"] = False

data: Optional[Dict] = st.session_state.get("analysis_data")

# Status bar
if st.session_state["last_refresh"]:
    col_ts, col_mode, col_ai = st.columns(3)
    ts = st.session_state["last_refresh"].strftime("%Y-%m-%d %H:%M:%S")
    col_ts.caption(f"Last updated: {ts} UTC")
    if data:
        col_mode.caption(f"Source: `{data.get('source_mode','–')}`")
        col_ai.caption(f"Analysis: `{data.get('analysis_mode','–')}`")

if not data:
    st.info("Click **Analyze Now** in the sidebar to fetch and analyze the latest forex news.")
    st.stop()

# ──────────────────────────────────────────────────────────────
# SECTION 1 — FOREX IMPACT CARDS
# ──────────────────────────────────────────────────────────────

impact_list: List[Dict] = data.get("forex_impact", [])
total_arts: int         = data.get("total_articles", 0)

st.subheader(f"Forex Pair Impact Summary  —  {total_arts} articles analyzed")

if impact_list:
    # Show 4 per row
    for row_start in range(0, len(impact_list), 4):
        row_items = impact_list[row_start : row_start + 4]
        cols = st.columns(len(row_items))
        for col, imp in zip(cols, row_items):
            with col:
                impact_card(imp)
    st.markdown("<br>", unsafe_allow_html=True)
else:
    st.info("No pair impact data — no articles matched the selected pair filter.")

# ──────────────────────────────────────────────────────────────
# SECTION 2 — SENTIMENT SCORE CHART
# ──────────────────────────────────────────────────────────────

if impact_list:
    st.subheader("Sentiment Score by Pair")
    st.caption("Score ranges from –1.0 (very bearish) to +1.0 (very bullish)")

    import altair as alt

    chart_df = pd.DataFrame(impact_list)[
        ["pair", "sentiment_score", "overall_sentiment", "article_count"]
    ].sort_values("sentiment_score")

    bar = (
        alt.Chart(chart_df)
        .mark_bar(cornerRadiusEnd=4)
        .encode(
            x=alt.X(
                "sentiment_score:Q",
                axis=alt.Axis(title="Sentiment Score  (↑ Bullish  /  ↓ Bearish)"),
                scale=alt.Scale(domainMin=-1, domainMax=1),
            ),
            y=alt.Y("pair:N", sort=None, axis=alt.Axis(title="")),
            color=alt.Color(
                "overall_sentiment:N",
                scale=alt.Scale(
                    domain=["BULLISH", "NEUTRAL", "BEARISH"],
                    range=["#00C851", "#AAAAAA", "#FF4444"],
                ),
                legend=alt.Legend(title="Sentiment"),
            ),
            tooltip=[
                alt.Tooltip("pair:N", title="Pair"),
                alt.Tooltip("sentiment_score:Q", title="Score", format="+.4f"),
                alt.Tooltip("overall_sentiment:N", title="Sentiment"),
                alt.Tooltip("article_count:Q", title="Articles"),
            ],
        )
        .properties(height=280)
    )

    zero_line = (
        alt.Chart(pd.DataFrame({"x": [0]}))
        .mark_rule(color="#555", strokeDash=[4, 4])
        .encode(x="x:Q")
    )

    st.altair_chart(bar + zero_line, use_container_width=True)

# ──────────────────────────────────────────────────────────────
# SECTION 3 — ARTICLE LIST
# ──────────────────────────────────────────────────────────────

articles: List[Dict] = data.get("articles", [])

st.subheader("Analyzed News Articles")

if not articles:
    st.info("No articles to display.")
    st.stop()

# Filter controls
f_col1, f_col2, f_col3, f_col4 = st.columns([2, 2, 2, 2])

with f_col1:
    sent_filter = st.multiselect(
        "Sentiment", ["BULLISH", "BEARISH", "NEUTRAL"],
        default=["BULLISH", "BEARISH", "NEUTRAL"],
    )
with f_col2:
    pair_filter = st.multiselect("Affected Pair", FOREX_PAIRS)
with f_col3:
    source_names = sorted({a.get("source", "") for a in articles})
    src_filter = st.multiselect("Source", source_names)
with f_col4:
    min_conf = st.slider("Min Confidence", 0.0, 1.0, 0.0, step=0.05)

# Apply filters
filtered = articles
if sent_filter:
    filtered = [a for a in filtered if a["sentiment"] in sent_filter]
if pair_filter:
    filtered = [
        a for a in filtered
        if any(p["pair"] in pair_filter for p in a.get("affected_pairs", []))
    ]
if src_filter:
    filtered = [a for a in filtered if a.get("source") in src_filter]
if min_conf > 0:
    filtered = [a for a in filtered if a["confidence"] >= min_conf]

# Sort options
sort_col, _ = st.columns([2, 3])
with sort_col:
    sort_by = st.selectbox(
        "Sort by", ["Confidence (high first)", "Sentiment (Bullish first)", "Default"],
        index=0,
    )

if sort_by == "Confidence (high first)":
    filtered = sorted(filtered, key=lambda x: x["confidence"], reverse=True)
elif sort_by == "Sentiment (Bullish first)":
    order = {"BULLISH": 0, "NEUTRAL": 1, "BEARISH": 2}
    filtered = sorted(filtered, key=lambda x: order.get(x["sentiment"], 1))

st.caption(f"Showing **{len(filtered)}** of **{len(articles)}** articles")

if not filtered:
    st.warning("No articles match the current filters.")
else:
    for article in filtered:
        article_expander(article)

# ──────────────────────────────────────────────────────────────
# FOOTER
# ──────────────────────────────────────────────────────────────

st.divider()
st.caption(
    "📰 Sources: ForexLive · FXStreet · Reuters · MarketWatch · CNBC · DailyFX · MT Newswires  |  "
    "🤖 AI Analysis: Claude (Anthropic)  |  "
    "⚠️ For informational purposes only — not financial advice."
)
