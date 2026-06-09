import streamlit as st
import requests
import pandas as pd
import time
from datetime import datetime, timedelta

# ==============================================================
# PAGE CONFIGURATION
# ==============================================================
st.set_page_config(
    page_title="Orivis Alpha – MT5 Analytics Dashboard",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ==============================================================
# CSS STYLING FOR PREMIUM GLASSMORPHIC DARK THEME
# ==============================================================
st.markdown("""
<style>
    /* Google Fonts Import */
    @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;700;800&family=Space+Grotesk:wght@400;700&display=swap');
    
    * {
        font-family: 'Outfit', sans-serif;
    }
    
    /* Main Background & Text Color */
    .stApp {
        background: linear-gradient(135deg, #0e1117 0%, #161a24 100%);
        color: #f3f4f6;
    }
    
    /* Premium Header Banner */
    .header-banner {
        background: linear-gradient(90deg, #6366f1 0%, #a855f7 50%, #ec4899 100%);
        padding: 30px;
        border-radius: 16px;
        margin-bottom: 25px;
        text-align: center;
        box-shadow: 0 8px 32px 0 rgba(99, 102, 241, 0.25);
    }
    
    .header-banner h1 {
        color: #ffffff !important;
        font-family: 'Space Grotesk', sans-serif !important;
        font-weight: 800 !important;
        margin: 0;
        font-size: 2.6rem !important;
        letter-spacing: -0.5px;
    }
    
    .header-banner p {
        color: rgba(255, 255, 255, 0.85) !important;
        margin: 6px 0 0 0;
        font-size: 1.1rem;
    }
    
    /* Glassmorphic Metrics Card */
    .metric-card-custom {
        background: rgba(255, 255, 255, 0.03);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 16px;
        padding: 20px;
        margin-bottom: 15px;
        backdrop-filter: blur(12px);
        -webkit-backdrop-filter: blur(12px);
        box-shadow: 0 4px 20px rgba(0, 0, 0, 0.2);
        transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
        text-align: center;
    }
    
    .metric-card-custom:hover {
        transform: translateY(-2px);
        border-color: rgba(139, 92, 246, 0.3);
        background: rgba(255, 255, 255, 0.05);
    }
    
    .metric-label-custom {
        font-size: 0.85rem;
        color: rgba(255, 255, 255, 0.5);
        text-transform: uppercase;
        letter-spacing: 1.2px;
        margin-bottom: 6px;
    }
    
    .metric-value-custom {
        font-size: 1.8rem;
        font-weight: 700;
        color: #ffffff;
    }
    
    .metric-value-profit {
        color: #10b981 !important;
    }
    
    .metric-value-loss {
        color: #ef4444 !important;
    }
    
    /* Glassmorphic Table/Section Wrapper */
    .section-card {
        background: rgba(255, 255, 255, 0.02);
        border: 1px solid rgba(255, 255, 255, 0.05);
        border-radius: 16px;
        padding: 24px;
        margin-bottom: 25px;
        box-shadow: 0 4px 20px rgba(0, 0, 0, 0.15);
    }
    
    .section-title {
        font-family: 'Space Grotesk', sans-serif;
        font-size: 1.4rem;
        font-weight: 700;
        color: #ffffff;
        margin-bottom: 18px;
        border-bottom: 1px solid rgba(255, 255, 255, 0.08);
        padding-bottom: 8px;
    }

    /* Currency List Formatting */
    .currency-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 10px 14px;
        border-radius: 8px;
        margin-bottom: 8px;
        background: rgba(255, 255, 255, 0.02);
        border: 1px solid rgba(255, 255, 255, 0.04);
    }

    .currency-row.profit {
        border-left: 4px solid #10b981;
    }

    .currency-row.loss {
        border-left: 4px solid #ef4444;
    }
    
    .currency-symbol {
        font-weight: 700;
        font-size: 1.1rem;
        color: #ffffff;
    }
    
    .currency-val {
        font-weight: 700;
    }
    
    .currency-val.profit {
        color: #34d399;
    }
    
    .currency-val.loss {
        color: #f87171;
    }
    
</style>
""", unsafe_allow_html=True)

# ==============================================================
# SESSION STATE INITIALIZATION
# ==============================================================
if "credentials" not in st.session_state:
    st.session_state.credentials = None

if "last_data" not in st.session_state:
    st.session_state.last_data = None

if "last_fetched" not in st.session_state:
    st.session_state.last_fetched = None

# ==============================================================
# SIDEBAR CONTROLS
# ==============================================================
st.sidebar.title("📈 Orivis Dashboard")
st.sidebar.markdown("---")

# API URL configurations
API_URL = st.sidebar.text_input("Backend API URL", value="http://217.154.154.252:8001")

# Auto-update controls
st.sidebar.subheader("🔄 Refresh Settings")
auto_refresh = st.sidebar.checkbox("Auto-Refresh Data", value=True)
refresh_secs = st.sidebar.slider("Interval (seconds)", min_value=15, max_value=300, value=120)

# Sidebar date filtering controls
st.sidebar.subheader("📅 Date Filters")
date_filter = st.sidebar.selectbox(
    "Date Range",
    [
        "Last Day",
        "Last Week",
        "Last Month",
        "Last 3 Months",
        "Last 6 Months",
        "Custom Date Filter"
    ],
    index=2  # Default: Last Month
)

custom_start = None
custom_end = None
if date_filter == "Custom Date Filter":
    col_s, col_e = st.sidebar.columns(2)
    with col_s:
        custom_start = st.date_input("Start Date", value=datetime.today() - timedelta(days=30))
    with col_e:
        custom_end = st.date_input("End Date", value=datetime.today())

st.sidebar.markdown("---")

# ==============================================================
# CONNECTION SCREEN
# ==============================================================
def connection_screen():
    st.markdown("<div style='height: 50px;'></div>", unsafe_allow_html=True)
    col1, col2, col3 = st.columns([1, 1.5, 1])
    
    with col2:
        st.markdown("""
        <div style='background: rgba(255, 255, 255, 0.03); border: 1px solid rgba(255, 255, 255, 0.08); border-radius: 16px; padding: 35px; box-shadow: 0 8px 32px rgba(0,0,0,0.3); text-align: center; margin-bottom: 25px;'>
            <h2 style='font-family: Space Grotesk, sans-serif; font-weight: 800; color: #fff; margin-bottom: 8px;'>🔌 Connect MetaTrader 5</h2>
            <p style='color: rgba(255, 255, 255, 0.6); margin: 0;'>Sync with VPS uvicorn service to load trade history & positions</p>
        </div>
        """, unsafe_allow_html=True)
        
        with st.form("mt5_conn_form"):
            login_id = st.number_input("MT5 Login ID / Account Number", step=1, format="%d", value=415763999)
            password = st.text_input("Investor / Master Password", type="password", value="Sarbo1998@")
            server = st.text_input("Broker Server", value="Exness-MT5Trial14")
            path = st.text_input("Terminal Path (Optional override for terminal64.exe)", value="", placeholder="e.g. C:\\Program Files\\MT5\\terminal64.exe")
            
            submit = st.form_submit_button("Submit & Connect", use_container_width=True)
            
            if submit:
                # Prepare credentials
                payload = {
                    "login": int(login_id),
                    "password": str(password),
                    "server": str(server)
                }
                if path.strip() != "":
                    payload["path"] = path.strip()
                
                with st.spinner("Connecting to MT5 via Backend API..."):
                    try:
                        r = requests.post(f"{API_URL}/api/connect", json=payload, timeout=20)
                        if r.status_code == 200:
                            res = r.json()
                            st.success(f"Successfully Connected! Account Mode: {res.get('account_info', {}).get('trade_mode')}")
                            st.session_state.credentials = payload
                            st.session_state.last_data = None
                            time.sleep(1)
                            st.rerun()
                        else:
                            detail = r.json().get("detail", r.text)
                            st.error(f"Connection failed: {detail}")
                    except Exception as e:
                        st.error(f"Failed to reach FastAPI backend: {str(e)}")

# ==============================================================
# HELPERS FOR METRICS GENERATION
# ==============================================================
def draw_custom_metric(label, value, is_profit_loss=0):
    val_class = ""
    if is_profit_loss == 1:
        val_class = "metric-value-profit"
    elif is_profit_loss == -1:
        val_class = "metric-value-loss"
        
    return f"""
    <div class="metric-card-custom">
        <div class="metric-label-custom">{label}</div>
        <div class="metric-value-custom {val_class}">{value}</div>
    </div>
    """

# ==============================================================
# MAIN DASHBOARD SCREEN
# ==============================================================
if st.session_state.credentials is None:
    connection_screen()
else:
    # Sidebar Connection Status
    st.sidebar.success(f"🟢 Connected\n\nAcc: {st.session_state.credentials['login']}\n\nServer: {st.session_state.credentials['server']}")
    
    if st.sidebar.button("Disconnect / Switch Account", use_container_width=True):
        st.session_state.credentials = None
        st.session_state.last_data = None
        st.session_state.last_fetched = None
        st.rerun()

    # HEADER
    st.markdown("""
    <div class="header-banner">
        <h1>Institutional MT5 Portfolio Analytics</h1>
        <p>Live trading performance summaries, closed deals audits, and floating risk exposure</p>
    </div>
    """, unsafe_allow_html=True)

    # FETCH DATA
    data_loaded = False
    with st.spinner("Loading portfolio stats from MT5..."):
        try:
            r = requests.post(f"{API_URL}/api/dashboard_data", json=st.session_state.credentials, timeout=25)
            if r.status_code == 200:
                payload = r.json()
                st.session_state.last_data = payload
                st.session_state.last_fetched = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                data_loaded = True
            else:
                st.error(f"Backend reported an error: {r.json().get('detail', r.text)}")
        except Exception as e:
            st.warning(f"Could not fetch fresh data. Displaying cached dashboard if available. Error: {e}")

    # Fallback to cache if request failed
    if not data_loaded and st.session_state.last_data is not None:
        payload = st.session_state.last_data
        data_loaded = True
        st.info(f"⚠️ Showing offline cached data from {st.session_state.last_fetched}")

    if data_loaded:
        acc = payload["account_info"]
        positions_raw = payload["positions"]
        trades_raw = payload["trades"]
        
        # Display backend timestamp
        st.markdown(f"<div style='text-align: right; margin-top: -15px; margin-bottom: 20px; color: rgba(255,255,255,0.4); font-size: 0.85rem;'>🕒 Last API Sync: {st.session_state.last_fetched if st.session_state.last_fetched else 'N/A'}</div>", unsafe_allow_html=True)
        
        # ==============================================================
        # DATA PROCESSING & FILTERING
        # ==============================================================
        df_trades = pd.DataFrame(trades_raw)
        
        # Filter logic (done on client-side)
        if not df_trades.empty:
            df_trades['close_time'] = pd.to_datetime(df_trades['close_time'])
            
            # Filter boundary definitions
            now = datetime.now()
            if date_filter == "Last Day":
                cutoff = now - timedelta(days=1)
                df_filtered = df_trades[df_trades['close_time'] >= cutoff]
            elif date_filter == "Last Week":
                cutoff = now - timedelta(days=7)
                df_filtered = df_trades[df_trades['close_time'] >= cutoff]
            elif date_filter == "Last Month":
                cutoff = now - timedelta(days=30)
                df_filtered = df_trades[df_trades['close_time'] >= cutoff]
            elif date_filter == "Last 3 Months":
                cutoff = now - timedelta(days=90)
                df_filtered = df_trades[df_trades['close_time'] >= cutoff]
            elif date_filter == "Last 6 Months":
                cutoff = now - timedelta(days=180)
                df_filtered = df_trades[df_trades['close_time'] >= cutoff]
            elif date_filter == "Custom Date Filter":
                if custom_start and custom_end:
                    start_dt = pd.to_datetime(custom_start)
                    end_dt = pd.to_datetime(custom_end) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)
                    df_filtered = df_trades[(df_trades['close_time'] >= start_dt) & (df_trades['close_time'] <= end_dt)]
                else:
                    df_filtered = df_trades
        else:
            df_filtered = pd.DataFrame()

        # ==============================================================
        # PERFORMANCE METRICS CALCULATION
        # ==============================================================
        currency_sym = acc.get("currency", "USD")
        
        # Open positions metrics
        open_profit = round(sum(p["net_profit"] for p in positions_raw), 2)
        open_dir = 1 if open_profit > 0 else (-1 if open_profit < 0 else 0)
        open_pct = (open_profit / acc['balance'] * 100) if acc['balance'] > 0 else 0.0
        
        # Closed trades metrics
        total_trades_count = len(df_filtered)
        if total_trades_count > 0:
            total_net_pl = round(df_filtered['net_profit'].sum(), 2)
            
            # Profit making trades
            profit_trades_df = df_filtered[df_filtered['net_profit'] > 0]
            total_profit_trades = len(profit_trades_df)
            total_profit_sum = round(profit_trades_df['net_profit'].sum(), 2)
            
            # Loss making trades
            loss_trades_df = df_filtered[df_filtered['net_profit'] < 0]
            total_loss_trades = len(loss_trades_df)
            total_loss_sum = round(loss_trades_df['net_profit'].sum(), 2)
            
            # Win Rate & Profit Factor
            win_rate = round((total_profit_trades / total_trades_count) * 100, 2)
            profit_factor = round(total_profit_sum / abs(total_loss_sum), 2) if total_loss_sum != 0 else "N/A"
        else:
            total_net_pl = 0.0
            total_profit_trades = 0
            total_profit_sum = 0.0
            total_loss_trades = 0
            total_loss_sum = 0.0
            win_rate = 0.0
            profit_factor = "N/A"

        pl_dir = 1 if total_net_pl > 0 else (-1 if total_net_pl < 0 else 0)

        # Percentage returns relative to starting balance of the period
        start_bal = acc['balance'] - total_net_pl
        closed_pct = (total_net_pl / start_bal * 100) if start_bal > 0 else (total_net_pl / acc['balance'] * 100 if acc['balance'] > 0 else 0.0)
        gross_profit_pct = (total_profit_sum / start_bal * 100) if start_bal > 0 else (total_profit_sum / acc['balance'] * 100 if acc['balance'] > 0 else 0.0)
        gross_loss_pct = (total_loss_sum / start_bal * 100) if start_bal > 0 else (total_loss_sum / acc['balance'] * 100 if acc['balance'] > 0 else 0.0)

        # ==============================================================
        # TABS NAVIGATION
        # ==============================================================
        tab1, tab2, tab3 = st.tabs(["📊 Analytics Overview", "🎯 Floating Positions", "📜 Closed History Log"])

        # --------------------------------------------------------------
        # TAB 1: ANALYTICS OVERVIEW
        # --------------------------------------------------------------
        with tab1:
            st.subheader("💡 Account & History Summary")
            
            # Account Info Metrics Grid
            col_a, col_b, col_c, col_d = st.columns(4)
            with col_a:
                st.markdown(draw_custom_metric("Balance", f"{acc['balance']:,.2f} {currency_sym}"), unsafe_allow_html=True)
            with col_b:
                st.markdown(draw_custom_metric("Equity", f"{acc['equity']:,.2f} {currency_sym}"), unsafe_allow_html=True)
            with col_c:
                st.markdown(draw_custom_metric("Floating Profit", f"{open_profit:+.2f} {currency_sym} ({open_pct:+.2f}%)", open_dir), unsafe_allow_html=True)
            with col_d:
                margin_lvl = f"{acc['margin_level']:.1f}%" if acc['margin'] > 0 else "N/A"
                st.markdown(draw_custom_metric("Margin Level", margin_lvl), unsafe_allow_html=True)

            # Filtered Trade performance Grid
            col_e, col_f, col_g, col_h = st.columns(4)
            with col_e:
                st.markdown(draw_custom_metric("Total Closed P/L", f"{total_net_pl:+.2f} {currency_sym} ({closed_pct:+.2f}%)", pl_dir), unsafe_allow_html=True)
            with col_f:
                st.markdown(draw_custom_metric("Total Trades Count", f"{total_trades_count}"), unsafe_allow_html=True)
            with col_g:
                st.markdown(draw_custom_metric("Win Rate", f"{win_rate}%"), unsafe_allow_html=True)
            with col_h:
                st.markdown(draw_custom_metric("Profit Factor", f"{profit_factor}"), unsafe_allow_html=True)

            # Secondary breakdown metrics
            col_ea, col_eb, col_ec, col_ed = st.columns(4)
            with col_ea:
                st.markdown(draw_custom_metric("Gross Profit", f"{total_profit_sum:+.2f} {currency_sym} ({gross_profit_pct:+.2f}%)", 1), unsafe_allow_html=True)
            with col_eb:
                st.markdown(draw_custom_metric("Gross Loss", f"{total_loss_sum:+.2f} {currency_sym} ({gross_loss_pct:+.2f}%)", -1), unsafe_allow_html=True)
            with col_ec:
                st.markdown(draw_custom_metric("Profit Trades Count", f"{total_profit_trades}"), unsafe_allow_html=True)
            with col_ed:
                st.markdown(draw_custom_metric("Loss Trades Count", f"{total_loss_trades}"), unsafe_allow_html=True)

            st.markdown("---")

            # Chart and currency columns
            chart_col, currency_col = st.columns([1.5, 1])

            with chart_col:
                st.markdown('<div class="section-card"><div class="section-title">📉 Cumulative Net Profit Curve</div></div>', unsafe_allow_html=True)
                
                if total_trades_count > 0:
                    # Sort by close time to trace equity curve
                    df_sorted = df_filtered.sort_values(by='close_time').copy()
                    df_sorted['cumulative_profit'] = df_sorted['net_profit'].cumsum()
                    
                    # Prepare for chart
                    chart_df = df_sorted[['close_time', 'cumulative_profit']].copy()
                    chart_df = chart_df.rename(columns={'close_time': 'Time', 'cumulative_profit': f'Net Profit ({currency_sym})'})
                    
                    st.line_chart(
                        chart_df.set_index('Time'),
                        use_container_width=True
                    )
                else:
                    st.info("No closed trades recorded in the selected date range to calculate equity trajectory.")

            with currency_col:
                st.markdown('<div class="section-card"><div class="section-title">💱 Currency Pair Performance</div></div>', unsafe_allow_html=True)
                
                if total_trades_count > 0:
                    # Group by symbol and aggregate net profit
                    symbol_perf = df_filtered.groupby('symbol')['net_profit'].sum().reset_index()
                    
                    # Profit pairs
                    profit_pairs = symbol_perf[symbol_perf['net_profit'] > 0].sort_values(by='net_profit', ascending=False)
                    # Loss pairs
                    loss_pairs = symbol_perf[symbol_perf['net_profit'] <= 0].sort_values(by='net_profit', ascending=True)

                    tab_prof, tab_loss = st.tabs(["🏆 Profit Makers", "⚠️ Loss Makers"])
                    
                    with tab_prof:
                        if not profit_pairs.empty:
                            for idx, row in profit_pairs.iterrows():
                                st.markdown(f"""
                                <div class="currency-row profit">
                                    <span class="currency-symbol">{row['symbol']}</span>
                                    <span class="currency-val profit">+{row['net_profit']:,.2f} {currency_sym}</span>
                                </div>
                                """, unsafe_allow_html=True)
                        else:
                            st.write("*No profit-making currency pairs found in this period.*")
                            
                    with tab_loss:
                        if not loss_pairs.empty:
                            for idx, row in loss_pairs.iterrows():
                                st.markdown(f"""
                                <div class="currency-row loss">
                                    <span class="currency-symbol">{row['symbol']}</span>
                                    <span class="currency-val loss">{row['net_profit']:,.2f} {currency_sym}</span>
                                </div>
                                """, unsafe_allow_html=True)
                        else:
                            st.write("*No loss-making currency pairs found in this period.*")
                else:
                    st.info("No trade data available to compute currency breakdown.")

        # --------------------------------------------------------------
        # TAB 2: ACTIVE FLOATING POSITIONS
        # --------------------------------------------------------------
        with tab2:
            st.subheader(f"🎯 Active Positions ({len(positions_raw)} open)")
            if len(positions_raw) == 0:
                st.info("No active positions currently running in the account.")
            else:
                df_pos = pd.DataFrame(positions_raw)
                
                # Format column headers and order
                df_pos_show = df_pos[[
                    "ticket", "symbol", "type", "volume", 
                    "open_price", "current_price", "sl", "tp", 
                    "swap", "commission", "profit", "net_profit", "time"
                ]].copy()
                
                df_pos_show.columns = [
                    "Ticket", "Symbol", "Type", "Volume (Lots)", 
                    "Open Price", "Current Price", "SL", "TP", 
                    "Swap", "Commission", "Gross Profit", "Net Profit", "Open Time"
                ]
                
                # Render beautifully
                st.dataframe(
                    df_pos_show.sort_values(by="Open Time", ascending=False),
                    use_container_width=True,
                    hide_index=True
                )

        # --------------------------------------------------------------
        # TAB 3: CLOSED HISTORY LOG
        # --------------------------------------------------------------
        with tab3:
            st.subheader(f"📜 Closed Trades History ({len(df_filtered)} filtered of {len(df_trades)} total)")
            if df_filtered.empty:
                st.info("No closed trades found matching the selected date filters.")
            else:
                # Format closed trades for display
                df_history_show = df_filtered[[
                    "position_id", "symbol", "type", "volume", 
                    "open_price", "close_price", "profit", 
                    "swap", "commission", "net_profit", 
                    "open_time", "close_time"
                ]].copy()
                
                df_history_show.columns = [
                    "Position ID", "Symbol", "Type", "Volume (Lots)", 
                    "Open Price", "Close Price", "Gross Profit", 
                    "Swap", "Commission", "Net Profit", 
                    "Open Time", "Close Time"
                ]
                
                # User search filtering
                search_query = st.text_input("🔍 Filter by Symbol name (e.g. EURUSD)", "")
                if search_query.strip() != "":
                    df_history_show = df_history_show[
                        df_history_show['Symbol'].str.contains(search_query.strip(), case=False)
                    ]
                
                st.dataframe(
                    df_history_show,
                    use_container_width=True,
                    hide_index=True
                )

    # ==============================================================
    # AUTO-REFRESH TRIGGER
    # ==============================================================
    if auto_refresh:
        time.sleep(refresh_secs)
        st.rerun()
