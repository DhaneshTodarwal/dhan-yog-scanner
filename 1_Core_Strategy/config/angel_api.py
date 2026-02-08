# ╔══════════════════════════════════════════════════════════════════╗
# ║  Angel One SmartAPI — Real-Time Data Fetcher                   ║
# ║  FREE real-time market data via Angel One SmartAPI             ║
# ╚══════════════════════════════════════════════════════════════════╝

import pandas as pd
import numpy as np
import pyotp
import logging
from datetime import datetime, timedelta
from SmartApi import SmartConnect
from config import (
    ANGEL_API_KEY, ANGEL_API_SECRET, ANGEL_TOTP_SECRET, ANGEL_CLIENT_CODE
)

log = logging.getLogger("AngelAPI")

class AngelDataFetcher:
    """Angel One SmartAPI data fetcher for real-time market data"""
    
    def __init__(self):
        self.obj = None
        self.auth_token = None
        self.feed_token = None
        self.connected = False
        
    def connect(self):
        """Authenticate with Angel One SmartAPI"""
        try:
            # Generate TOTP
            if len(ANGEL_TOTP_SECRET) > 10:  # Proper base32 secret
                totp = pyotp.TOTP(ANGEL_TOTP_SECRET)
                totp_code = totp.now()
            else:  # Assume it's already a 6-digit code
                totp_code = ANGEL_TOTP_SECRET
                
            log.info(f"Connecting to Angel One with TOTP: {totp_code}")
            
            # Initialize SmartConnect
            self.obj = SmartConnect(api_key=ANGEL_API_KEY)
            
            # Login
            data = self.obj.generateSession(
                ANGEL_CLIENT_CODE, 
                ANGEL_API_SECRET, 
                totp_code
            )
            
            if data.get('status'):
                self.auth_token = data.get('data', {}).get('jwtToken')
                self.feed_token = data.get('data', {}).get('feedToken')
                self.connected = True
                log.info("✅ Angel One connected successfully")
                return True
            else:
                log.error(f"❌ Angel One login failed: {data}")
                return False
                
        except Exception as e:
            log.error(f"❌ Angel One connection error: {e}")
            return False
    
    def get_historical_data(self, symbol, timeframe='15m', days=30):
        """
        Fetch historical OHLCV data from Angel One
        
        Args:
            symbol: NSE symbol (e.g., 'RELIANCE')
            timeframe: '5m', '15m', '1h', '1d'
            days: Number of days of historical data
            
        Returns:
            DataFrame with columns: timestamp, open, high, low, close, volume
        """
        if not self.connected:
            if not self.connect():
                return None
                
        try:
            # Map timeframe to Angel One format
            interval_map = {
                '5m': 'FIVE_MINUTE',
                '15m': 'FIFTEEN_MINUTE', 
                '1h': 'ONE_HOUR',
                '1d': 'ONE_DAY'
            }
            interval = interval_map.get(timeframe, 'FIFTEEN_MINUTE')
            
            # Calculate date range
            to_date = datetime.now().strftime('%Y-%m-%d %H:%M')
            from_date = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d %H:%M')
            
            # Get token for symbol - we'll need to implement symbol lookup
            # For now, use hardcoded tokens for popular stocks
            token_map = {
                'RELIANCE': '2885',
                'TCS': '11536',
                'HDFCBANK': '1333',
                'INFY': '408',
                'ICICIBANK': '4963',
                'SBIN': '3045',
                'ITC': '424',
                'LT': '11483',
                'HINDUNILVR': '356',
                'BHARTIARTL': '10604'
            }
            
            token = token_map.get(symbol.upper())
            if not token:
                log.warning(f"Token not found for {symbol}")
                return None
                
            # Fetch historical data
            historicParam = {
                "exchange": "NSE",
                "symboltoken": token,
                "interval": interval,
                "fromdate": from_date,
                "todate": to_date
            }
            
            data = self.obj.getCandleData(historicParam)
            
            if data.get('status') and data.get('data'):
                candles = data['data']
                
                # Convert to DataFrame
                df = pd.DataFrame(candles, columns=[
                    'timestamp', 'open', 'high', 'low', 'close', 'volume'
                ])
                
                # Convert timestamp
                df['timestamp'] = pd.to_datetime(df['timestamp'])
                
                # Ensure numeric columns
                numeric_cols = ['open', 'high', 'low', 'close', 'volume']
                for col in numeric_cols:
                    df[col] = pd.to_numeric(df[col], errors='coerce')
                
                # Drop any rows with NaN values
                df = df.dropna()
                
                log.info(f"✅ Fetched {len(df)} candles for {symbol} ({timeframe})")
                return df
                
            else:
                log.error(f"❌ No data received for {symbol}: {data}")
                return None
                
        except Exception as e:
            log.error(f"❌ Error fetching data for {symbol}: {e}")
            return None
    
    def get_ltp(self, symbol):
        """Get Last Traded Price for a symbol"""
        if not self.connected:
            if not self.connect():
                return None
                
        try:
            token_map = {
                'RELIANCE': '2885',
                'TCS': '11536',
                'HDFCBANK': '1333',
                'INFY': '408',
                'ICICIBANK': '4963',
                'SBIN': '3045'
            }
            
            token = token_map.get(symbol.upper())
            if not token:
                return None
                
            data = self.obj.ltpData('NSE', symbol.upper(), token)
            
            if data.get('status') and data.get('data'):
                return data['data'].get('ltp')
                
        except Exception as e:
            log.error(f"❌ Error getting LTP for {symbol}: {e}")
            return None
    
    def disconnect(self):
        """Close connection"""
        if self.obj:
            try:
                self.obj.terminateSession(ANGEL_CLIENT_CODE)
                log.info("Angel One session terminated")
            except:
                pass
        self.connected = False


# Global instance
angel_fetcher = AngelDataFetcher()


def fetch_angel_data(symbol, timeframe='1h', days=30):
    """
    Main function to fetch data from Angel One API
    
    Returns:
        DataFrame or None
    """
    return angel_fetcher.get_historical_data(symbol, timeframe, days)


if __name__ == "__main__":
    # Test the API
    print("Testing Angel One API...")
    
    if angel_fetcher.connect():
        print("✅ Connected successfully")
        
        # Test data fetch
        df = angel_fetcher.get_historical_data('RELIANCE', '15m', 5)
        if df is not None:
            print(f"✅ Got {len(df)} candles for RELIANCE")
            print(df.head())
        else:
            print("❌ No data received")
            
        angel_fetcher.disconnect()
    else:
        print("❌ Connection failed")