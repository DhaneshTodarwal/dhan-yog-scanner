# ╔══════════════════════════════════════════════════════════════════╗
# ║  Dhan_Yog_Algo — NSE Stock Scanner + Telegram Alert Bot        ║
# ║  Scans ALL NSE stocks using the same logic as your indicator   ║
# ║  Sends FREE Telegram alerts with full trade details            ║
# ║  100% Free — No TradingView premium needed                    ║
# ╚══════════════════════════════════════════════════════════════════╝
#
# SETUP (One-time, 10 minutes):
# 1. Create Telegram Bot (see instructions below)
# 2. Install requirements: pip install -r requirements.txt
# 3. Edit config.py with your Telegram Bot Token & Chat ID
# 4. Run: python scanner.py
# 5. (Optional) Deploy free on Render.com / Railway.app for 24/7

import time
import datetime
import logging
import json
import os
import sys
import requests
import pandas as pd
import numpy as np
from concurrent.futures import ThreadPoolExecutor, as_completed

# ── Add parent directory to path for imports ──
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

# ── Local imports ──
from config.config import (
    TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID,
    SCAN_INTERVAL_MINUTES, TIMEFRAME,
    VOLUME_MULTIPLIER, SWING_LOOKBACK, ATR_LENGTH,
    MIN_GAP_ATR, MAX_GAP_ATR, EMA_FAST, EMA_SLOW,
    WATCHLIST_MODE, CUSTOM_WATCHLIST,
    MIN_SIGNAL_STRENGTH, SCAN_START_TIME, SCAN_END_TIME,
    SCAN_MODE, SMART_SCAN_FAST_INTERVAL, SMART_SCAN_NORMAL_INTERVAL,
    MULTI_TIMEFRAME, TIMEFRAMES, DATA_SOURCE
)

# ── Logging ──
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s',
    handlers=[
        logging.FileHandler('scanner.log'),
        logging.StreamHandler()
    ]
)
log = logging.getLogger("DhanYogScanner")

# ── Machine Learning Signal Quality Filter ──
try:
    from signal_quality_scorer import SignalQualityScorer
    USE_ML_FILTER = True
    ML_QUALITY_THRESHOLD = 80  # Minimum 4 stars (≥80%) - Only high-confidence signals
    log.info("✅ ML Signal Quality Filter: ENABLED (Threshold: 80%)")
except Exception as e:
    USE_ML_FILTER = False
    log.warning(f"⚠️ ML Signal Quality Filter: DISABLED ({e})")

# ── Trade Tracker for Automated Entry/Exit Alerts ──
try:
    from trade_tracker import TradeTracker
    USE_TRADE_TRACKER = True
    log.info("✅ Trade Tracker: ENABLED (Automated entry/exit alerts)")
except Exception as e:
    USE_TRADE_TRACKER = False
    log.warning(f"⚠️ Trade Tracker: DISABLED ({e})")

# ══════════════════════════════════════════════════════════════════
# DATA FETCHING (Free APIs)
# ══════════════════════════════════════════════════════════════════

def get_nse_stock_list():
    """Fetch all NSE listed stocks — free from NSE India"""
    try:
        # Method 1: NSE official (may need headers)
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
        }
        session = requests.Session()
        session.get("https://www.nseindia.com", headers=headers, timeout=10)

        # Get NIFTY 500 (covers all major tradeable stocks)
        url = "https://www.nseindia.com/api/equity-stockIndices?index=NIFTY%20500"
        resp = session.get(url, headers=headers, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            symbols = [item['symbol'] for item in data.get('data', []) if item.get('symbol')]
            log.info(f"Fetched {len(symbols)} stocks from NSE NIFTY 500")
            return symbols
    except Exception as e:
        log.warning(f"NSE API failed: {e}")

    # Method 2: Fallback — Load from local CSV
    try:
        if os.path.exists('nse_stocks.csv'):
            df = pd.read_csv('nse_stocks.csv')
            symbols = df['Symbol'].tolist()
            log.info(f"Loaded {len(symbols)} stocks from local CSV")
            return symbols
    except Exception as e:
        log.warning(f"CSV fallback failed: {e}")

    # Method 3: Hardcoded popular stocks
    log.warning("Using hardcoded popular stock list")
    return [
        "RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "HINDUNILVR",
        "SBIN", "BHARTIARTL", "ITC", "KOTAKBANK", "LT", "AXISBANK",
        "ASIANPAINT", "MARUTI", "BAJFINANCE", "TITAN", "SUNPHARMA",
        "ULTRACEMCO", "WIPRO", "HCLTECH", "TATAMOTORS", "TATASTEEL",
        "POWERGRID", "NTPC", "ONGC", "ADANIENT", "ADANIPORTS",
        "COALINDIA", "BPCL", "IOC", "GRASIM", "TECHM", "INDUSINDBK",
        "CIPLA", "DRREDDY", "DIVISLAB", "EICHERMOT", "HEROMOTOCO",
        "BAJAJFINSV", "APOLLOHOSP", "NESTLEIND", "SBILIFE",
        "SILVERM", "GOLDBEES", "SILVERBEES", "NIFTYBEES",
    ]


# ── Yahoo Finance symbol mapping for known NSE → Yahoo mismatches ──
YAHOO_SYMBOL_MAP = {
    'TATAMOTORS': 'TMCV',       # Tata Motors merged with DVR → new symbol
    'NIFTY': '^NSEI',
    'NIFTY50': '^NSEI',
    'BANKNIFTY': '^NSEBANK',
    # Add more if you find mismatches:
    # 'NSE_SYMBOL': 'YAHOO_SYMBOL',
}


def fetch_ohlcv_data(symbol, timeframe='1h', days=30):
    """
    Fetch OHLCV data for a stock using multiple data sources.
    Priority: Angel One (real-time, FREE) → Yahoo Finance (delayed, FREE).
    """
    
    # ── Source 1: Angel One SmartAPI (REAL-TIME, FREE) ──
    if DATA_SOURCE == "angel":
        try:
            from angel_api import fetch_angel_data
            df = fetch_angel_data(symbol, timeframe, days)
            if df is not None and len(df) >= 50:
                log.info(f"✅ {symbol}: Got {len(df)} candles from Angel One (real-time)")
                return df
        except Exception as e:
            log.warning(f"Angel One API failed for {symbol}: {e}")
    
    # ── Source 2: Dhan API (REAL-TIME, PAID) ──
    elif DATA_SOURCE == "dhan":
        try:
            # TODO: Implement Dhan API fetcher when token issues are resolved
            pass
        except Exception as e:
            log.warning(f"Dhan API failed for {symbol}: {e}")
    
    # ── Fallback: Yahoo Finance (DELAYED, FREE) ──
    log.info(f"Falling back to Yahoo Finance for {symbol}")
    return fetch_yahoo_data(symbol, timeframe, days)


def fetch_yahoo_data(symbol, timeframe='1h', days=30):
    """
    Original Yahoo Finance data fetcher (15-20 min delayed).
    Kept as fallback when real-time APIs fail.
    """
    import yfinance as yf

    interval_map = {'5m': '5m', '15m': '15m', '1h': '1h', '1d': '1d'}
    yf_interval = interval_map.get(timeframe, '1h')
    period = '30d' if timeframe in ['5m', '15m', '1h'] else '1y'

    # Build Yahoo symbol (.NS suffix for NSE, unless it's an index ^)
    yf_base = YAHOO_SYMBOL_MAP.get(symbol, symbol)
    yf_symbol = f"{yf_base}.NS" if not yf_base.startswith('^') else yf_base

    # ── Source 1: yfinance library (most reliable) ──
    try:
        ticker = yf.Ticker(yf_symbol)
        df = ticker.history(period=period, interval=yf_interval, prepost=False)

        if df is not None and len(df) >= 50:
            df = df.reset_index()
            # Rename columns to match our expected format
            col_map = {}
            for col in df.columns:
                lower = col.lower()
                if lower in ('date', 'datetime'):
                    col_map[col] = 'timestamp'
                elif lower in ('open', 'high', 'low', 'close', 'volume'):
                    col_map[col] = lower
            df = df.rename(columns=col_map)

            # Ensure required columns exist
            required = ['timestamp', 'open', 'high', 'low', 'close', 'volume']
            if all(c in df.columns for c in required):
                df = df[required].dropna()
                # Convert timezone-aware timestamps to naive
                if hasattr(df['timestamp'].dtype, 'tz') and df['timestamp'].dt.tz is not None:
                    df['timestamp'] = df['timestamp'].dt.tz_localize(None)
                if len(df) >= 50:
                    return df

    except Exception as e:
        pass  # Silently try fallback

    # ── Source 2: Raw Yahoo Finance URL (backup) ──
    try:
        raw_interval_map = {'5m': '5m', '15m': '15m', '1h': '60m', '1d': '1d'}
        raw_interval = raw_interval_map.get(timeframe, '60m')

        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yf_symbol}"
        params = {
            'interval': raw_interval,
            'range': period,
            'includePrePost': 'false'
        }
        headers = {'User-Agent': 'Mozilla/5.0'}
        resp = requests.get(url, params=params, headers=headers, timeout=15)

        if resp.status_code == 200:
            data = resp.json()
            result = data['chart']['result'][0]
            timestamps = result.get('timestamp')
            if timestamps:
                quote = result['indicators']['quote'][0]
                df = pd.DataFrame({
                    'timestamp': pd.to_datetime(timestamps, unit='s'),
                    'open': quote['open'],
                    'high': quote['high'],
                    'low': quote['low'],
                    'close': quote['close'],
                    'volume': quote['volume']
                })
                df = df.dropna()
                if len(df) >= 50:
                    return df

    except Exception as e:
        pass

    # ── Source 3: Try BSE (.BO) suffix as last resort ──
    try:
        bo_symbol = f"{yf_base}.BO"
        ticker = yf.Ticker(bo_symbol)
        df = ticker.history(period=period, interval=yf_interval, prepost=False)

        if df is not None and len(df) >= 50:
            df = df.reset_index()
            col_map = {}
            for col in df.columns:
                lower = col.lower()
                if lower in ('date', 'datetime'):
                    col_map[col] = 'timestamp'
                elif lower in ('open', 'high', 'low', 'close', 'volume'):
                    col_map[col] = lower
            df = df.rename(columns=col_map)
            required = ['timestamp', 'open', 'high', 'low', 'close', 'volume']
            if all(c in df.columns for c in required):
                df = df[required].dropna()
                if hasattr(df['timestamp'].dtype, 'tz') and df['timestamp'].dt.tz is not None:
                    df['timestamp'] = df['timestamp'].dt.tz_localize(None)
                if len(df) >= 50:
                    return df

    except Exception as e:
        pass

    return None


# ══════════════════════════════════════════════════════════════════
# INDICATOR LOGIC (Exact same as your Pine Script V4)
# ══════════════════════════════════════════════════════════════════

def calculate_ema(series, period):
    """Exponential Moving Average"""
    return series.ewm(span=period, adjust=False).mean()


def calculate_atr(df, period=14):
    """Average True Range"""
    high = df['high']
    low = df['low']
    close = df['close']
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(window=period).mean()


def calculate_rsi(series, period=14):
    """Relative Strength Index"""
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.rolling(window=period).mean()
    avg_loss = loss.rolling(window=period).mean()
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def detect_swing_points(df, lookback):
    """Detect swing highs and lows using pivot logic"""
    highs = df['high']
    lows = df['low']
    n = len(df)

    swing_highs = [np.nan] * n
    swing_lows = [np.nan] * n

    for i in range(lookback, n - lookback):
        # Swing high: highest in window
        if highs.iloc[i] == highs.iloc[i - lookback:i + lookback + 1].max():
            swing_highs[i] = highs.iloc[i]
        # Swing low: lowest in window
        if lows.iloc[i] == lows.iloc[i - lookback:i + lookback + 1].min():
            swing_lows[i] = lows.iloc[i]

    return swing_highs, swing_lows


def scan_stock(symbol, df):
    """
    Run the Dhan_Yog_Algo V4 logic on a stock's data.
    Returns list of active signals found on the latest bars.
    """
    if df is None or len(df) < 60:
        return []

    signals = []

    # ── Indicators ──
    df['ema_fast'] = calculate_ema(df['close'], EMA_FAST)
    df['ema_slow'] = calculate_ema(df['close'], EMA_SLOW)
    df['atr'] = calculate_atr(df, ATR_LENGTH)
    df['avg_vol'] = df['volume'].rolling(20).mean()
    df['rsi'] = calculate_rsi(df['close'], 14)
    df['vwap'] = (df['volume'] * (df['high'] + df['low'] + df['close']) / 3).cumsum() / df['volume'].cumsum()

    # ── Swing Points ──
    swing_highs, swing_lows = detect_swing_points(df, SWING_LOOKBACK)
    df['swing_high'] = swing_highs
    df['swing_low'] = swing_lows

    # Track last swing high/low
    last_swing_high = np.nan
    last_swing_low = np.nan

    for i in range(len(df)):
        if not np.isnan(df['swing_high'].iloc[i]):
            last_swing_high = df['swing_high'].iloc[i]
        if not np.isnan(df['swing_low'].iloc[i]):
            last_swing_low = df['swing_low'].iloc[i]
        df.loc[df.index[i], 'last_swing_high'] = last_swing_high
        df.loc[df.index[i], 'last_swing_low'] = last_swing_low

    # ── Only check the last 3 bars for fresh signals ──
    for i in range(-3, 0):
        try:
            idx = len(df) + i
            if idx < 3:
                continue

            row = df.iloc[idx]
            prev1 = df.iloc[idx - 1]
            prev2 = df.iloc[idx - 2]

            atr = row['atr']
            avg_vol = prev1.get('avg_vol', 0)

            if pd.isna(atr) or pd.isna(avg_vol) or avg_vol == 0 or atr == 0:
                continue

            # ── Volume spike ──
            vol_spike = prev1['volume'] > avg_vol * VOLUME_MULTIPLIER

            # ── Trend ──
            ema_bullish = row['ema_fast'] > row['ema_slow']
            ema_bearish = row['ema_fast'] < row['ema_slow']
            bull_trend = row['close'] > row['ema_slow'] and ema_bullish
            bear_trend = row['close'] < row['ema_slow'] and ema_bearish

            # ── FVG Detection ──
            bull_fvg = row['low'] > prev2['high'] and prev1['close'] > prev1['open'] and vol_spike
            bear_fvg = row['high'] < prev2['low'] and prev1['close'] < prev1['open'] and vol_spike

            # ── Gap Size Filter ──
            if bull_fvg:
                gap_size = row['low'] - prev2['high']
                if gap_size < atr * MIN_GAP_ATR or gap_size > atr * MAX_GAP_ATR:
                    bull_fvg = False

            if bear_fvg:
                gap_size = prev2['low'] - row['high']
                if gap_size < atr * MIN_GAP_ATR or gap_size > atr * MAX_GAP_ATR:
                    bear_fvg = False

            # ── MSS Detection ──
            lsh = row.get('last_swing_high', np.nan)
            lsl = row.get('last_swing_low', np.nan)

            mss_bull = bull_fvg and bull_trend and not np.isnan(lsh) and row['close'] > lsh
            mss_bear = bear_fvg and bear_trend and not np.isnan(lsl) and row['close'] < lsl

            # ── Signal Strength ──
            if mss_bull or mss_bear:
                is_bull = mss_bull
                strength = 0

                # MSS = +1
                strength += 1
                # EMA aligned = +1
                if is_bull and ema_bullish or not is_bull and ema_bearish:
                    strength += 1
                # Volume strong = +1
                rel_vol = row['volume'] / avg_vol if avg_vol > 0 else 1
                if rel_vol > 1.5:
                    strength += 1
                # VWAP aligned = +1
                vwap = row.get('vwap', row['close'])
                if (is_bull and row['close'] > vwap) or (not is_bull and row['close'] < vwap):
                    strength += 1
                # RSI healthy = +1
                rsi_val = row.get('rsi', 50)
                if (is_bull and 40 < rsi_val < 75) or (not is_bull and 25 < rsi_val < 60):
                    strength += 1

                strength = min(strength, 5)

                if strength >= MIN_SIGNAL_STRENGTH:
                    # Calculate SL/TP
                    gap_top = row['low'] if is_bull else prev2['low']
                    gap_bot = prev2['high'] if is_bull else row['high']
                    sl_price = (gap_bot - atr * 0.5) if is_bull else (gap_top + atr * 0.5)
                    risk = abs(gap_top - sl_price) if is_bull else abs(sl_price - gap_bot)
                    tp1_price = (gap_top + risk * 1.5) if is_bull else (gap_bot - risk * 1.5)
                    tp2_price = (gap_top + risk * 3.0) if is_bull else (gap_bot - risk * 3.0)

                    signal = {
                        'symbol': symbol,
                        'type': 'BULLISH MSS+FVG' if is_bull else 'BEARISH MSS+FVG',
                        'direction': '🟢 BUY' if is_bull else '🔴 SELL',
                        'price': round(row['close'], 2),
                        'strength': strength,
                        'stars': '★' * strength + '☆' * (5 - strength),
                        'ema_trend': '✓ Bullish' if ema_bullish else '✗ Bearish' if ema_bearish else '— Neutral',
                        'vwap': '✓ Above' if row['close'] > vwap else '✗ Below',
                        'rel_volume': round(rel_vol, 1),
                        'rsi': round(rsi_val, 1),
                        'sl': round(sl_price, 2),
                        'tp1': round(tp1_price, 2),
                        'tp2': round(tp2_price, 2),
                        'gap_top': round(gap_top, 2),
                        'gap_bot': round(gap_bot, 2),
                        'time': row['timestamp'].strftime('%d-%b %H:%M') if hasattr(row['timestamp'], 'strftime') else str(row['timestamp']),
                        'timeframe': TIMEFRAME,
                    }
                    signals.append(signal)

            # ── Liquidity Sweep ──
            if idx >= SWING_LOOKBACK + 5:
                recent_high = df['high'].iloc[idx - SWING_LOOKBACK:idx].max()
                recent_low = df['low'].iloc[idx - SWING_LOOKBACK:idx].min()

                if row['high'] > recent_high and row['close'] < recent_high and row['close'] < row['open']:
                    signals.append({
                        'symbol': symbol,
                        'type': '🔻 LIQUIDITY SWEEP (Highs)',
                        'direction': '⚠️ SELL TRAP',
                        'price': round(row['close'], 2),
                        'strength': 0,
                        'stars': '',
                        'time': row['timestamp'].strftime('%d-%b %H:%M') if hasattr(row['timestamp'], 'strftime') else str(row['timestamp']),
                        'timeframe': TIMEFRAME,
                        'sl': 0, 'tp1': 0, 'tp2': 0,
                        'ema_trend': '', 'vwap': '', 'rel_volume': 0, 'rsi': 0,
                        'gap_top': 0, 'gap_bot': 0,
                    })

                if row['low'] < recent_low and row['close'] > recent_low and row['close'] > row['open']:
                    signals.append({
                        'symbol': symbol,
                        'type': '🔺 LIQUIDITY SWEEP (Lows)',
                        'direction': '⚠️ BUY TRAP',
                        'price': round(row['close'], 2),
                        'strength': 0,
                        'stars': '',
                        'time': row['timestamp'].strftime('%d-%b %H:%M') if hasattr(row['timestamp'], 'strftime') else str(row['timestamp']),
                        'timeframe': TIMEFRAME,
                        'sl': 0, 'tp1': 0, 'tp2': 0,
                        'ema_trend': '', 'vwap': '', 'rel_volume': 0, 'rsi': 0,
                        'gap_top': 0, 'gap_bot': 0,
                    })

        except Exception as e:
            continue

    return signals


# ══════════════════════════════════════════════════════════════════
# TELEGRAM BOT
# ══════════════════════════════════════════════════════════════════

def send_telegram(message):
    """Send message to Telegram channel/group"""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        log.warning("Telegram not configured! Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in config.py")
        print(f"\n📱 ALERT (would send to Telegram):\n{message}\n")
        return False

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        'chat_id': TELEGRAM_CHAT_ID,
        'text': message,
        'parse_mode': 'HTML'
    }
    try:
        resp = requests.post(url, json=payload, timeout=10)
        if resp.status_code == 200:
            log.info("✅ Telegram alert sent")
            return True
        else:
            log.error(f"Telegram error: {resp.text}")
            return False
    except Exception as e:
        log.error(f"Telegram send failed: {e}")
        return False


def format_mss_alert(signal):
    """Format a rich MSS+FVG alert message"""
    emoji = "🟢" if "BULLISH" in signal['type'] else "🔴"
    action = "STRONG BUY" if signal['strength'] >= 4 and "BULLISH" in signal['type'] else \
             "STRONG SELL" if signal['strength'] >= 4 and "BEARISH" in signal['type'] else \
             "BUY" if "BULLISH" in signal['type'] else "SELL"

    # Add ML quality info if available
    ml_line = ""
    if signal.get('ml_quality', 0) > 0:
        quality = signal['ml_quality']
        label = signal.get('ml_label', 'UNKNOWN')
        quality_emoji = "🟢" if quality >= 70 else "🟡" if quality >= 60 else "🔴"
        ml_line = f"🤖 ML Quality: {quality_emoji} {quality:.1f}% ({label})\n"

    msg = f"""
{emoji} <b>{signal['type']}</b>
━━━━━━━━━━━━━━━━━━━
📍 <b>Stock: {signal['symbol']}</b>
⏰ Timeframe: {signal['timeframe']}
🕐 Time: {signal['time']}
💰 Price: ₹{signal['price']}

⭐ Strength: {signal['stars']} ({signal['strength']}/5)
{ml_line}📊 EMA Trend: {signal['ema_trend']}
📈 VWAP: {signal['vwap']}
🔊 Volume: {signal['rel_volume']}x avg
📉 RSI: {signal['rsi']}
━━━━━━━━━━━━━━━━━━━
🛑 SL: ₹{signal['sl']}
🎯 TP1: ₹{signal['tp1']}
🏆 TP2: ₹{signal['tp2']}
━━━━━━━━━━━━━━━━━━━
⚡ <b>ACTION: {action}</b>
Wait for RETEST into FVG zone (₹{signal['gap_bot']} - ₹{signal['gap_top']}) for entry.

#DhanYogAlgo #{signal['symbol']} #{signal['timeframe']}
"""
    return msg.strip()


def format_sweep_alert(signal):
    """Format liquidity sweep alert"""
    msg = f"""
{signal['type']}
━━━━━━━━━━━━━━━━━━━
📍 <b>Stock: {signal['symbol']}</b>
⏰ Timeframe: {signal['timeframe']}
💰 Price: ₹{signal['price']}
━━━━━━━━━━━━━━━━━━━
⚡ <b>{signal['direction']}</b>
Smart money activity detected. Watch for reversal!

#DhanYogAlgo #LiquiditySweep #{signal['symbol']}
"""
    return msg.strip()


# ══════════════════════════════════════════════════════════════════
# MAIN SCANNER LOOP
# ══════════════════════════════════════════════════════════════════

def is_market_hours():
    """Check if we're in Indian market hours (IST)"""
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
    current_hhmm = now.hour * 100 + now.minute
    weekday = now.weekday()  # 0=Mon, 6=Sun

    if weekday >= 5:  # Saturday/Sunday
        return False
    if current_hhmm < SCAN_START_TIME or current_hhmm > SCAN_END_TIME:
        return False
    return True


def get_smart_interval():
    """
    Adaptive scan interval based on market activity windows.
    Fast during open/close (when most breakouts happen), normal otherwise.
    """
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
    hhmm = now.hour * 100 + now.minute

    # Market open rush: 9:15 - 10:30 → FAST scan
    if 915 <= hhmm <= 1030:
        return SMART_SCAN_FAST_INTERVAL

    # Closing hour: 14:00 - 15:30 → FAST scan
    if 1400 <= hhmm <= 1530:
        return SMART_SCAN_FAST_INTERVAL

    # Mid-day: 10:30 - 14:00 → NORMAL scan
    return SMART_SCAN_NORMAL_INTERVAL


def scan_all_stocks(stocks, timeframe, ml_scorer=None):
    """Scan a list of stocks for a given timeframe. Returns list of signals."""
    all_signals = []
    scanned = 0
    errors = 0
    ml_filtered = 0  # Track how many signals were filtered by ML

    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {}
        for symbol in stocks:
            future = executor.submit(fetch_ohlcv_data, symbol, timeframe)
            futures[future] = symbol

        for future in as_completed(futures):
            symbol = futures[future]
            try:
                df = future.result()
                if df is not None:
                    signals = scan_stock(symbol, df)
                    
                    # Apply ML quality filter if enabled
                    if USE_ML_FILTER and ml_scorer and signals:
                        filtered_signals = []
                        for s in signals:
                            # Only score MSS+FVG signals (not liquidity sweeps)
                            if 'MSS' in s['type']:
                                quality_score = ml_scorer.score_signal(s, df)
                                quality_label = ml_scorer.get_quality_label(quality_score)
                                
                                # Add quality info to signal
                                s['ml_quality'] = quality_score
                                s['ml_label'] = quality_label
                                
                                # Filter low quality signals
                                if quality_score >= ML_QUALITY_THRESHOLD:
                                    filtered_signals.append(s)
                                else:
                                    ml_filtered += 1
                                    log.debug(f"🚫 Filtered: {symbol} (Quality: {quality_score}%)")
                            else:
                                # Keep liquidity sweeps without filtering
                                s['ml_quality'] = 0
                                s['ml_label'] = 'N/A'
                                filtered_signals.append(s)
                        
                        signals = filtered_signals
                    
                    # Tag each signal with its timeframe
                    for s in signals:
                        s['timeframe'] = timeframe
                    all_signals.extend(signals)
                    scanned += 1
                else:
                    errors += 1
            except Exception:
                errors += 1

    return all_signals, scanned, errors, ml_filtered


def run_scanner():
    """Main scanner — smart adaptive scanning with multi-timeframe support"""

    scan_mode_label = "Smart Adaptive" if SCAN_MODE == "smart" else f"Fixed {SCAN_INTERVAL_MINUTES}min"
    tf_label = " + ".join(TIMEFRAMES) if MULTI_TIMEFRAME else TIMEFRAME

    log.info("=" * 60)
    log.info("⚡ Dhan_Yog_Algo — NSE Scanner Started")
    log.info(f"   Timeframes: {tf_label}")
    log.info(f"   Scan Mode: {scan_mode_label}")
    log.info(f"   Min Strength: {MIN_SIGNAL_STRENGTH}★")
    log.info(f"   Market Hours: {SCAN_START_TIME} - {SCAN_END_TIME}")
    
    # Initialize ML Quality Scorer
    ml_scorer = None
    if USE_ML_FILTER:
        try:
            ml_scorer = SignalQualityScorer(quality_threshold=ML_QUALITY_THRESHOLD)
            log.info(f"   ML Filter: ACTIVE (≥{ML_QUALITY_THRESHOLD}% quality = 87.85% WR)")
        except Exception as e:
            log.warning(f"   ML Filter: FAILED TO LOAD ({e})")
    else:
        log.info(f"   ML Filter: DISABLED")
    
    # Initialize Trade Tracker for automated entry/exit alerts
    trade_tracker = None
    if USE_TRADE_TRACKER:
        try:
            trade_tracker = TradeTracker(TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID)
            log.info(f"   Trade Tracker: ACTIVE (Automated entry/exit alerts)")
        except Exception as e:
            log.warning(f"   Trade Tracker: FAILED TO LOAD ({e})")
    else:
        log.info(f"   Trade Tracker: DISABLED")
    
    log.info("=" * 60)

    # Send startup message
    ml_status = f"🤖 ML Filter: Active (≥{ML_QUALITY_THRESHOLD}% quality)\n" if USE_ML_FILTER and ml_scorer else ""
    tracker_status = f"📱 Auto Alerts: Entry/TP1/TP2/SL alerts enabled\n" if USE_TRADE_TRACKER and trade_tracker else ""
    startup_msg = (
        f"⚡ <b>Dhan_Yog_Algo Scanner Started</b>\n\n"
        f"📊 Timeframes: {tf_label}\n"
        f"🔄 Mode: {scan_mode_label}\n"
        f"⭐ Min Strength: {MIN_SIGNAL_STRENGTH}/5\n"
        f"{ml_status}"
        f"{tracker_status}"
        f"🔍 Universe: {'Custom Watchlist' if WATCHLIST_MODE == 'custom' else 'NIFTY 500'}\n\n"
        f"{'⚡ Smart Mode: 3min scans at open/close, 8min mid-day' if SCAN_MODE == 'smart' else ''}"
    )
    send_telegram(startup_msg)

    # Track sent alerts to avoid duplicates
    sent_alerts = set()

    while True:
        try:
            if not is_market_hours():
                log.info("⏸ Market closed. Waiting...")
                time.sleep(300)  # Check every 5 mins
                continue

            # Get stock list
            if WATCHLIST_MODE == 'custom':
                stocks = CUSTOM_WATCHLIST
            else:
                stocks = get_nse_stock_list()

            # Determine which timeframes to scan
            timeframes_to_scan = TIMEFRAMES if MULTI_TIMEFRAME else [TIMEFRAME]

            # Determine scan interval
            if SCAN_MODE == "smart":
                interval = get_smart_interval()
            else:
                interval = SCAN_INTERVAL_MINUTES

            log.info(f"🔍 Scanning {len(stocks)} stocks × {len(timeframes_to_scan)} TFs | Next in {interval}min")

            all_signals = []
            total_scanned = 0
            total_errors = 0
            total_ml_filtered = 0

            # Scan each timeframe
            for tf in timeframes_to_scan:
                signals, scanned, errors, ml_filtered = scan_all_stocks(stocks, tf, ml_scorer)
                all_signals.extend(signals)
                total_scanned += scanned
                total_errors += errors
                total_ml_filtered += ml_filtered
                
                ml_info = f" | ML Filtered: {ml_filtered}" if USE_ML_FILTER and ml_scorer else ""
                log.info(f"  [{tf:>3s}] Scanned: {scanned} | Errors: {errors} | Signals: {len(signals)}{ml_info}")

            ml_summary = f" | ML Filtered: {total_ml_filtered}" if USE_ML_FILTER and ml_scorer else ""
            log.info(f"✅ Total: {total_scanned} scans | {total_errors} errors | {len(all_signals)} signals{ml_summary}")

            # Deduplicate: If same stock has signals on multiple timeframes, keep only highest timeframe
            # Priority: 1h > 30m > 15m > 5m (higher TF = stronger signal)
            timeframe_priority = {'1h': 4, '30m': 3, '15m': 2, '5m': 1}
            unique_signals = {}
            for signal in all_signals:
                symbol = signal['symbol']
                signal_type = signal['type']
                key = f"{symbol}_{signal_type}"
                
                if key not in unique_signals:
                    unique_signals[key] = signal
                else:
                    # Keep signal with higher timeframe priority
                    current_priority = timeframe_priority.get(unique_signals[key]['timeframe'], 0)
                    new_priority = timeframe_priority.get(signal['timeframe'], 0)
                    if new_priority > current_priority:
                        unique_signals[key] = signal
                        log.debug(f"🔄 Dedup: Upgraded {symbol} to {signal['timeframe']} (better TF)")
            
            all_signals = list(unique_signals.values())
            log.info(f"🎯 After deduplication: {len(all_signals)} unique signals")

            # Filter: Only send MSS signals (skip liquidity sweeps to reduce noise)
            all_signals = [s for s in all_signals if 'MSS' in s['type']]
            log.info(f"📊 MSS signals only: {len(all_signals)} (liquidity sweeps disabled)")

            # Send alerts for new signals
            new_alert_count = 0
            for signal in all_signals:
                alert_key = f"{signal['symbol']}_{signal['type']}_{signal['timeframe']}_{signal['time']}"
                if alert_key in sent_alerts:
                    continue

                sent_alerts.add(alert_key)
                new_alert_count += 1

                # Add to trade tracker for automated entry/exit alerts
                if USE_TRADE_TRACKER and trade_tracker and 'MSS' in signal['type']:
                    try:
                        trade_tracker.add_trade(signal)
                        log.info(f"📊 Trade added to tracker: {signal['symbol']}")
                    except Exception as e:
                        log.error(f"Trade tracker error: {e}")
                        # Still send regular alert if tracker fails
                        if 'MSS' in signal['type']:
                            msg = format_mss_alert(signal)
                        else:
                            msg = format_sweep_alert(signal)
                        send_telegram(msg)
                else:
                    # Regular alerts (no tracking) for liquidity sweeps
                    if 'MSS' in signal['type']:
                        msg = format_mss_alert(signal)
                    else:
                        msg = format_sweep_alert(signal)
                    send_telegram(msg)

                log.info(f"🔔 ALERT: {signal['symbol']} [{signal['timeframe']}] — {signal['type']} ({signal['strength']}★)")
                time.sleep(1)  # Don't flood Telegram
            
            # Update trade tracker - check for entry/tp1/tp2/sl hits
            if USE_TRADE_TRACKER and trade_tracker:
                try:
                    # Cleanup old trades (>24 hours)
                    trade_tracker.cleanup_old_trades()
                    
                    # Check active trades for price hits
                    # TODO: Fetch current prices and check each active trade
                    # This would require implementing price monitoring
                    # For now, trade tracker waits for next scan cycle
                except Exception as e:
                    log.error(f"Trade tracker update error: {e}")

            # Clean old alerts (keep last 1000)
            if len(sent_alerts) > 1000:
                sent_alerts = set(list(sent_alerts)[-500:])

            # NOTE: Scan summary disabled to reduce noise
            # Users get detailed individual alerts instead
            
            log.info(f"💤 Next scan in {interval} minutes...")
            time.sleep(interval * 60)

        except KeyboardInterrupt:
            log.info("🛑 Scanner stopped by user")
            send_telegram("🛑 <b>Dhan_Yog_Algo Scanner Stopped</b>")
            break
        except Exception as e:
            log.error(f"Scanner error: {e}")
            time.sleep(60)  # Wait 1 min on error, then retry


def run_test_mode():
    """Quick test: scan a few stocks and print results (no Telegram)"""
    test_stocks = [
        "RELIANCE", "TCS", "SBIN", "INFY", "HDFCBANK",
        "ITC", "TATAMOTORS", "TATASTEEL", "M&M", "BAJFINANCE",
        "ADANIENT", "WIPRO", "TITAN", "SUNPHARMA", "LT",
    ]

    print("=" * 65)
    print("⚡ Dhan_Yog_Algo Scanner — TEST MODE")
    print(f"   Timeframe: {TIMEFRAME} | Min Strength: {MIN_SIGNAL_STRENGTH}★")
    print("=" * 65)

    all_signals = []
    for symbol in test_stocks:
        df = fetch_ohlcv_data(symbol, TIMEFRAME)
        if df is not None:
            signals = scan_stock(symbol, df)
            status = f"🎯 {len(signals)} signal(s)" if signals else "— No signals"
            print(f"  ✅ {symbol:15s} | {len(df):4d} candles | {status}")
            for s in signals:
                stars = '★' * s['strength'] if s['strength'] else ''
                print(f"     → {s['type']} | {s['direction']} | ₹{s['price']} {stars}")
            all_signals.extend(signals)
        else:
            print(f"  ❌ {symbol:15s} | No data (symbol may not exist on Yahoo)")

    print("=" * 65)
    print(f"✅ Test complete: {len(all_signals)} signals from {len(test_stocks)} stocks")

    if all_signals:
        print("\n📱 Sample Telegram Alerts:")
        print("-" * 65)
        for s in all_signals[:3]:  # Show first 3 alerts
            if 'MSS' in s['type']:
                print(format_mss_alert(s))
            else:
                print(format_sweep_alert(s))
            print("-" * 65)

    return all_signals


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] in ('--test', '-t', 'test'):
        run_test_mode()
    else:
        run_scanner()
