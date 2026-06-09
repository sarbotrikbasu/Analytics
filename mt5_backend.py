import logging
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import uvicorn
import MetaTrader5 as mt5

# ==============================================================
# LOGGING SETUP
# ==============================================================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("MT5Backend")

# ==============================================================
# FASTAPI APP INITIALIZATION
# ==============================================================
app = FastAPI(
    title="MT5 Analytics Dashboard API",
    description="Backend API to connect to MetaTrader 5 and retrieve account metrics, open positions, and closed trades history.",
    version="1.0.0"
)

# CORS configuration to allow local & remote frontend access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==============================================================
# PYDANTIC SCHEMAS
# ==============================================================
class MT5Credentials(BaseModel):
    login: int = Field(..., description="MT5 Account Number/Login ID", example=415763999)
    password: str = Field(..., description="MT5 Investor/Trading Password", example="Password123")
    server: str = Field(..., description="MT5 Server Name", example="Exness-MT5Trial14")
    path: Optional[str] = Field(None, description="Optional path to terminal64.exe on the system", example="C:\\Program Files\\MetaTrader 5\\terminal64.exe")

class ConnectionResponse(BaseModel):
    status: str
    message: str
    account_info: Optional[Dict[str, Any]] = None

class DashboardDataResponse(BaseModel):
    status: str
    account_info: Dict[str, Any]
    positions: List[Dict[str, Any]]
    trades: List[Dict[str, Any]]
    timestamp: str

# ==============================================================
# HELPER FUNCTIONS
# ==============================================================
def check_and_connect(creds: MT5Credentials) -> bool:
    """
    Checks if already initialized and connected to the requested account.
    If not, attempts to initialize and log in.
    """
    try:
        # Check if terminal is already initialized
        terminal_info = mt5.terminal_info()
        if terminal_info is not None:
            acc_info = mt5.account_info()
            if acc_info is not None:
                # If connected to the correct account and server, we are ready
                if acc_info.login == creds.login and acc_info.server == creds.server:
                    logger.info(f"Already connected to MT5 Account {creds.login} on {creds.server}")
                    return True
            
            # If connected to a different account, clean up first
            logger.info("Switching account; shutting down previous connection...")
            mt5.shutdown()

        # Build initialization kwargs
        kwargs = {
            "login": creds.login,
            "password": creds.password,
            "server": creds.server
        }
        if creds.path:
            kwargs["path"] = creds.path

        logger.info(f"Attempting to initialize MT5 for account {creds.login} on server {creds.server}...")
        if not mt5.initialize(**kwargs):
            err_code = mt5.last_error()
            logger.error(f"mt5.initialize() failed. Error code: {err_code}")
            return False

        logger.info("MT5 connection initialized successfully!")
        return True

    except Exception as e:
        logger.exception(f"Unhandled error in check_and_connect: {str(e)}")
        return False


def get_formatted_account_info() -> Dict[str, Any]:
    """Retrieves and formats mt5.account_info()"""
    acc = mt5.account_info()
    if acc is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch account info from MT5 terminal."
        )
    return {
        "login": acc.login,
        "name": acc.name,
        "server": acc.server,
        "company": acc.company,
        "currency": acc.currency,
        "balance": acc.balance,
        "equity": acc.equity,
        "profit": acc.profit,
        "margin": acc.margin,
        "margin_free": acc.margin_free,
        "margin_level": acc.margin_level,
        "leverage": acc.leverage,
        "trade_allowed": acc.trade_allowed,
        "margin_so_mode": acc.margin_so_mode,
        "trade_mode": acc.trade_mode
    }


def get_formatted_positions() -> List[Dict[str, Any]]:
    """Retrieves and formats current open positions from MT5"""
    positions = mt5.positions_get()
    if positions is None:
        return []

    formatted = []
    for p in positions:
        # Determine position type
        pos_type = "BUY" if p.type == mt5.POSITION_TYPE_BUY else "SELL"
        formatted.append({
            "ticket": p.ticket,
            "symbol": p.symbol,
            "type": pos_type,
            "volume": p.volume,
            "open_price": p.price_open,
            "current_price": p.price_current,
            "sl": p.sl,
            "tp": p.tp,
            "profit": p.profit,
            "swap": p.swap,
            "commission": p.commission,
            "net_profit": round(p.profit + p.swap + p.commission, 2),
            "time": datetime.fromtimestamp(p.time).isoformat()
        })
    return formatted


def get_formatted_trades() -> List[Dict[str, Any]]:
    """
    Fetches history deals from 2000 to now and reconstructs closed trades.
    A closed trade is represented by grouping deals by position_id and identifying exit details.
    """
    # Fetch from 2000-01-01 to tomorrow (to handle any local timezone shifts)
    from_date = datetime(2000, 1, 1)
    to_date = datetime.now() + timedelta(days=1)
    
    deals = mt5.history_deals_get(from_date, to_date)
    if deals is None or len(deals) == 0:
        logger.info("No historical deals found in the MT5 terminal database.")
        return []

    # Group deals by position_id, skipping position_id == 0 (which are balance operations/deposits/withdrawals)
    deals_by_pos: Dict[int, List[Any]] = {}
    for d in deals:
        if d.position_id == 0:
            continue
        # Only process standard buy/sell deals
        if d.type not in (mt5.DEAL_TYPE_BUY, mt5.DEAL_TYPE_SELL):
            continue
        
        if d.position_id not in deals_by_pos:
            deals_by_pos[d.position_id] = []
        deals_by_pos[d.position_id].append(d)

    closed_trades = []

    for pid, p_deals in deals_by_pos.items():
        # Sort deals by order of execution
        p_deals.sort(key=lambda x: x.time_msc)

        # Check if we have an exit deal (DEAL_ENTRY_OUT, DEAL_ENTRY_INOUT, DEAL_ENTRY_OUT_BY)
        exit_deals = [
            d for d in p_deals 
            if d.entry in (mt5.DEAL_ENTRY_OUT, mt5.DEAL_ENTRY_INOUT, mt5.DEAL_ENTRY_OUT_BY)
        ]
        
        # If there are no exit deals, this position is still open. Skip it for closed trades list.
        if not exit_deals:
            continue

        entry_deals = [d for d in p_deals if d.entry == mt5.DEAL_ENTRY_IN]
        
        first_deal = p_deals[0]
        last_deal = p_deals[-1]

        # Calculate totals across all deals of this position
        total_profit = sum(d.profit for d in p_deals)
        total_commission = sum(d.commission for d in p_deals)
        total_swap = sum(d.swap for d in p_deals)
        net_profit = round(total_profit + total_commission + total_swap, 2)

        # Reconstruct times
        open_time = datetime.fromtimestamp(entry_deals[0].time).isoformat() if entry_deals else datetime.fromtimestamp(first_deal.time).isoformat()
        close_time = datetime.fromtimestamp(exit_deals[-1].time).isoformat()

        # Reconstruct prices
        open_price = entry_deals[0].price if entry_deals else first_deal.price
        close_price = exit_deals[-1].price

        # Volume (use the total closed volume from exit deals)
        volume = sum(d.volume for d in exit_deals)
        
        # Symbol
        symbol = first_deal.symbol

        # Direction (BUY or SELL based on the entry deal direction)
        # In MT5 history:
        # If the entry deal was BUY (0), the position direction was BUY.
        # If the entry deal was SELL (1), the position direction was SELL.
        entry_type = entry_deals[0].type if entry_deals else first_deal.type
        direction = "BUY" if entry_type == mt5.DEAL_TYPE_BUY else "SELL"

        closed_trades.append({
            "position_id": pid,
            "symbol": symbol,
            "type": direction,
            "volume": volume,
            "open_time": open_time,
            "close_time": close_time,
            "open_price": open_price,
            "close_price": close_price,
            "profit": round(total_profit, 2),
            "commission": round(total_commission, 2),
            "swap": round(total_swap, 2),
            "net_profit": net_profit
        })

    # Sort trades by close time descending (latest first)
    closed_trades.sort(key=lambda x: x["close_time"], reverse=True)
    return closed_trades

# ==============================================================
# ENDPOINTS
# ==============================================================
@app.get("/")
def home():
    return {
        "status": "online",
        "message": "MT5 Dashboard API is active.",
        "local_time": datetime.now().isoformat()
    }


@app.post("/api/connect", response_model=ConnectionResponse)
def connect_mt5(creds: MT5Credentials):
    """
    Attempts to connect to MT5 with specified credentials.
    Returns account summary upon successful connection.
    """
    if not check_and_connect(creds):
        err = mt5.last_error()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Failed to connect to MT5 server. Code: {err}"
        )
    
    try:
        acc_info = get_formatted_account_info()
        return ConnectionResponse(
            status="success",
            message=f"Connected to MT5 account {creds.login} on {creds.server}.",
            account_info=acc_info
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Connection succeeded, but failed to retrieve account info: {str(e)}"
        )


@app.post("/api/dashboard_data", response_model=DashboardDataResponse)
def get_dashboard_data(creds: MT5Credentials):
    """
    Authenticates/connects to MT5 and fetches all metrics:
    - Account balance, equity, margin level
    - Current open positions
    - Reconstructed history of closed trades
    """
    if not check_and_connect(creds):
        err = mt5.last_error()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Failed to connect to MT5. Verify credentials. Code: {err}"
        )

    try:
        acc_info = get_formatted_account_info()
        positions = get_formatted_positions()
        trades = get_formatted_trades()

        return DashboardDataResponse(
            status="success",
            account_info=acc_info,
            positions=positions,
            trades=trades,
            timestamp=datetime.utcnow().isoformat() + "Z"
        )
    except Exception as e:
        logger.exception("Error gathering dashboard data")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error compiling MT5 data: {str(e)}"
        )

# ==============================================================
# MAIN RUNNER
# ==============================================================
if __name__ == "__main__":
    # Standard local port is 8000. Combined_Frontend uses 8000 as default COMBINED_API_URL.
    # Let's run on 8010 to prevent overlapping with other indicators, or 8000 if needed.
    # We will use 8000 as it's the standard, but configurable.
    logger.info("Starting FastAPI service...")
    uvicorn.run(app, host="0.0.0.0", port=8000)
