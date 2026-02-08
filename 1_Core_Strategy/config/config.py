# ╔══════════════════════════════════════════════════════════════════╗
# ║  Dhan_Yog_Algo — Scanner Configuration (V2 — LIVE DATA)       ║
# ║  Now powered by Dhan API for REAL-TIME market data!            ║
# ║  Edit these values to customize your scanner                   ║
# ╚══════════════════════════════════════════════════════════════════╝

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# DHAN API SETUP (FREE — Real-Time Market Data):
#
# 1. Login to https://developer.dhanhq.co/
# 2. Generate an Access Token
# 3. Paste it below
# 4. Your Dhan Client ID is on your Dhan profile page
#
# Features you get for FREE:
#   ✅ Real-time WebSocket tick data (no delay!)
#   ✅ REST API for LTP / OHLC / Market Depth
#   ✅ Historical candle data (1min to Monthly)
#   ✅ Up to 5,000 instruments via WebSocket
#   ✅ Official Python SDK: pip install dhanhq
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

import os

# ── Dhan API Credentials ──
DHAN_CLIENT_ID   = os.environ.get("DHAN_CLIENT_ID", "2601081563")
DHAN_ACCESS_TOKEN = os.environ.get("DHAN_ACCESS_TOKEN", "eyJhbGciOiJIUzUxMiIsInR5cCI6IkpXVCJ9.eyJ0b2tlbkNvbnN1bWVyVHlwZSI6IlNFTEYiLCJwYXJ0bmVySWQiOiIiLCJkaGFuQ2xpZW50SWQiOiIyNjAxMDgxNTYzIiwid2ViaG9va1VybCI6IiIsImlzcyI6ImRoYW4iLCJleHAiOjE3NzA0NTU2ODV9.L8_qaQqBcMsrrZKxyq13tfDmUeNf8kdoLzNdKmHimktUtSUYDk2gMWwMKLidUhxDzTIRgmO8f0OvtQLvtaRw0w")

# ── Data Source Priority ──
# "angel"  = Angel One SmartAPI — REAL-TIME live data (FREE, RECOMMENDED)
# "dhan"   = Dhan API — REAL-TIME live data (paid data plan required)
# "yahoo"  = Yahoo Finance — 15-20 min delayed (old/fallback)
DATA_SOURCE = "angel"

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# ANGEL ONE SMARTAPI SETUP (FREE — Real-Time Market Data):
#
# Features you get for FREE:
#   ✅ Real-time WebSocket streaming (LTP, Quote, SnapQuote)
#   ✅ REST API for LTP / OHLC / Market Data
#   ✅ Historical candle data (1min to Daily)
#   ✅ Up to 1,000 tokens per WebSocket session × 3 sessions
#   ✅ Official Python SDK: pip install smartapi-python
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

# ── Angel One SmartAPI Credentials ──
ANGEL_API_KEY     = os.environ.get("ANGEL_API_KEY", "yZuOgzHE")
ANGEL_API_SECRET  = os.environ.get("ANGEL_API_SECRET", "2523")  # Angel One trading PIN
ANGEL_TOTP_SECRET = os.environ.get("ANGEL_TOTP_SECRET", "3W5F6F2JVU5PVFCV5BHEF7ANTI")
ANGEL_CLIENT_CODE = os.environ.get("ANGEL_CLIENT_CODE", "P63523679")

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# TELEGRAM BOT SETUP (Already configured):
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "8039354232:AAEkWVynzTj0f8Xhzp0G069h_GpHlNaM5mc")
TELEGRAM_CHAT_ID   = os.environ.get("TELEGRAM_CHAT_ID", "7579196864")

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SCANNER SETTINGS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

# ── Scan Mode ──
# "smart"  = Adaptive scanning — fast during volatile hours, slower during quiet hours (RECOMMENDED)
# "fixed"  = Fixed interval scanning (old behavior)
SCAN_MODE = "smart"

# Fixed interval (used when SCAN_MODE = "fixed")
SCAN_INTERVAL_MINUTES = 15

# Smart scan settings (used when SCAN_MODE = "smart")
# Market open rush (9:15-10:30) → scan every 3 min (catches opening breakouts)
# Mid-day (10:30-14:00)        → scan every 8 min (normal activity)
# Closing hour (14:00-15:30)   → scan every 3 min (catches closing moves)
SMART_SCAN_FAST_INTERVAL = 3   # Minutes — during high-activity windows
SMART_SCAN_NORMAL_INTERVAL = 8 # Minutes — during normal hours

# ── Multi-Timeframe Scanning ──
# Scan multiple timeframes to catch signals you'd miss with just one
# Each timeframe runs independently — you get alerts from ALL of them
MULTI_TIMEFRAME = True         # True = scan 15m + 1h together, False = single TF
TIMEFRAMES = ["15m", "1h"]     # List of timeframes to scan (when MULTI_TIMEFRAME = True)
TIMEFRAME = "1h"               # Single timeframe (when MULTI_TIMEFRAME = False)

# Market hours (IST, HHMM format)
SCAN_START_TIME = 915          # 9:15 AM IST
SCAN_END_TIME   = 1530         # 3:30 PM IST

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# INDICATOR SETTINGS (Match these with your TradingView V4 settings)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

VOLUME_MULTIPLIER = 1.5        # Volume must be 1.5x above average
SWING_LOOKBACK    = 10         # Bars for swing high/low detection
ATR_LENGTH        = 14         # ATR period
MIN_GAP_ATR       = 0.3        # Minimum FVG size (as fraction of ATR)
MAX_GAP_ATR       = 5.0        # Maximum FVG size (filter news spikes)
EMA_FAST          = 21         # Fast EMA length
EMA_SLOW          = 50         # Slow EMA length

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# SIGNAL FILTER
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

# Only alert signals with this many stars or more (1-5)
MIN_SIGNAL_STRENGTH = 3        # 3 = Good, 4 = Strong, 5 = Very Strong

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# STOCK UNIVERSE
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

# "nifty500" = Scan all NIFTY 500 stocks (recommended)
# "custom"   = Scan only stocks listed in CUSTOM_WATCHLIST below
WATCHLIST_MODE = "nifty500"

# Your personal watchlist (used when WATCHLIST_MODE = "custom")
CUSTOM_WATCHLIST = [
    # ── ETFs ──
    "SILVERBEES",
    "GOLDBEES",
    "NIFTYBEES",
    "BANKBEES",
    # ── Large Cap ──
    "RELIANCE",
    "TCS",
    "HDFCBANK",
    "INFY",
    "ICICIBANK",
    "SBIN",
    "BHARTIARTL",
    "ITC",
    "LT",
    "TATAMOTORS",
    # ── Your favorites — add more here ──
    # "SYMBOL",
]
