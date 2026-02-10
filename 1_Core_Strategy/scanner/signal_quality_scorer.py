#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════
Random Forest Signal Quality Scorer - Live Scanner Integration
═══════════════════════════════════════════════════════════════════════════

Purpose:
    Calculate quality scores (0-100%) for live FVG signals using trained
    Random Forest model. Filter signals below 70% threshold to achieve
    87.85% target win rate.

Model Performance:
    - ROC-AUC: 0.7703 (Excellent)
    - High Quality (≥70%): 87.85% WR (+25.06% vs baseline)
    - Expected Signals: 30% of total volume
    - Top Features: recent_wins (49.64%), recent_win_rate (20.54%), volatility_5d (10.31%)

Usage:
    from signal_quality_scorer import SignalQualityScorer
    
    scorer = SignalQualityScorer()
    quality_score = scorer.score_signal(signal_dict, stock_history)
    
    if quality_score >= 70:
        # Take this trade (87.85% expected WR)
        pass

Author: Dhan_Yog_Algo
Version: 1.0
Created: 2024
═══════════════════════════════════════════════════════════════════════════
"""

import os
import json
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from pathlib import Path
import logging
import joblib

log = logging.getLogger("SignalQualityScorer")


class SignalQualityScorer:
    """
    Real-time signal quality scorer using trained Random Forest model.
    
    Tracks per-stock trade history to calculate:
    - recent_wins: Last 5 trade outcomes
    - recent_win_rate: Rolling 10-trade win rate
    - volatility_5d: 5-day price volatility
    
    Returns quality score 0-100% for each FVG signal.
    """
    
    def __init__(self, model_dir=None, quality_threshold=70):
        """
        Initialize scorer with trained Random Forest model.
        
        Args:
            model_dir: Path to ml_models directory (auto-detected if None)
            quality_threshold: Minimum quality % to accept signals (default: 70)
        """
        self.quality_threshold = quality_threshold
        self.model = None
        self.feature_columns = None
        self.rf_config = None
        
        # In-memory trade history tracking per stock
        # Format: {symbol: [trade1, trade2, ...], ...}
        # Each trade: {'timestamp': datetime, 'won': bool, 'close_price': float}
        self.trade_history = {}
        
        # Per-stock daily price history for volatility calculation
        # Format: {symbol: [price1, price2, ...], ...}
        self.price_history = {}
        
        # Find model directory
        if model_dir is None:
            # Look for model relative to scanner directory
            scanner_dir = Path(__file__).parent
            model_dir = scanner_dir.parent.parent / "3_Analysis_Results" / "ml_models"
        
        self.model_dir = Path(model_dir)
        self._load_model()
        
        log.info(f"✅ SignalQualityScorer initialized")
        log.info(f"   Quality Threshold: {quality_threshold}%")
        log.info(f"   Expected WR: 87.85% (for ≥{quality_threshold}% signals)")
        log.info(f"   Model: {len(self.feature_columns)} features")
    
    
    def _load_model(self):
        """Load trained Random Forest model and configuration."""
        try:
            # Load model
            model_path = self.model_dir / "random_forest_signal_quality.pkl"
            if not model_path.exists():
                raise FileNotFoundError(f"Model not found: {model_path}")
            
            self.model = joblib.load(model_path)
            
            # Load config
            config_path = self.model_dir / "model_config.json"
            with open(config_path, 'r') as f:
                config = json.load(f)
            
            self.feature_columns = config['feature_columns']
            self.rf_config = config['rf_config']
            
            log.info(f"✅ Loaded Random Forest model: {len(self.feature_columns)} features")
            log.info(f"   Trees: {self.rf_config['n_estimators']}, Depth: {self.rf_config['max_depth']}")
            
        except Exception as e:
            log.error(f"❌ Failed to load Random Forest model: {e}")
            raise
    
    
    def score_signal(self, signal, price_data=None, current_time=None):
        """
        Calculate quality score for a live FVG signal.
        
        Args:
            signal: Dict with signal details from scanner.py
                Required keys: 'symbol', 'direction', 'price', 'sl', 
                              'rel_volume', 'time' (or 'timestamp')
            price_data: DataFrame with recent OHLCV data (for volatility calc)
            current_time: datetime (default: now)
        
        Returns:
            float: Quality score 0-100%
            
        Example:
            signal = {
                'symbol': 'RELIANCE',
                'direction': '🟢 BUY',
                'price': 2450.50,
                'sl': 2438.25,
                'tp1': 2468.50,
                'tp2': 2495.00,
                'rel_volume': 2.1,
                'time': '15-Jan 10:30',
                'rsi': 55.5,
            }
            quality = scorer.score_signal(signal, df_ohlcv)
            # Returns: 78.5 (HIGH quality - take this trade)
        """
        try:
            symbol = signal.get('symbol', 'UNKNOWN')
            
            # Extract signal features
            features = self._extract_features(signal, price_data, current_time)
            
            # Get quality prediction (0-1 probability)
            feature_array = self._features_to_array(features)
            quality_prob = self.model.predict_proba(feature_array)[0][1]  # Prob of WIN
            quality_score = quality_prob * 100  # Convert to 0-100%
            
            return round(quality_score, 2)
            
        except Exception as e:
            import traceback
            log.error(f"❌ ML Scoring Error for {signal.get('symbol', 'UNKNOWN')}:")
            log.error(f"   Error: {e}")
            log.error(f"   Signal keys: {list(signal.keys())}")
            log.error(f"   Traceback: {traceback.format_exc()}")
            return 0.0
    
    
    def _extract_features(self, signal, price_data, current_time):
        """
        Extract all 21 features needed by Random Forest model.
        
        Feature List (matching training):
        1. volume_ratio: Current volume vs avg volume
        2. volume_spike: Log-scaled volume spike
        3. volume_spike_log: Log of volume spike
        4. sl_distance_pct: Stop loss distance as % of price
        5. hour: Hour of day (0-23)
        6. time_decimal: Hour + minute/60
        7. is_morning: 9:15-11:00
        8. is_afternoon: 14:00-15:30
        9. is_prime_time: 10:00-14:00
        10. day_of_week: Monday=0, Friday=4
        11. is_monday: Boolean
        12. is_friday: Boolean
        13. recent_wins: Last 5 trades won (0-5)
        14. recent_win_rate: Last 10 trades win rate (0-1)
        15. trades_today: Trades on this stock today
        16. signal_density: Trades in last 2 hours
        17. is_long: Boolean (1=buy, 0=sell)
        18. volatility_5d: 5-day price volatility
        19. volatility_20d: 20-day price volatility
        20. vol_ratio: volatility_5d / volatility_20d
        21. price_position: Current price position in recent range
        """
        symbol = signal['symbol']
        
        # Parse time - check both 'time' and 'timestamp' fields
        if current_time is None:
            # Try 'time' field first (used by scanner.py)
            if 'time' in signal:
                current_time = signal['time']
                if isinstance(current_time, str):
                    try:
                        current_time = datetime.strptime(current_time, '%d-%b %H:%M')
                        current_time = current_time.replace(year=datetime.now().year)
                    except Exception as e:
                        log.warning(f"Failed to parse time '{signal['time']}': {e}")
                        current_time = datetime.now()
            # Fallback to 'timestamp' field
            elif 'timestamp' in signal:
                current_time = signal['timestamp']
                if isinstance(current_time, str):
                    try:
                        current_time = datetime.strptime(current_time, '%d-%b %H:%M')
                        current_time = current_time.replace(year=datetime.now().year)
                    except Exception as e:
                        log.warning(f"Failed to parse timestamp '{signal['timestamp']}': {e}")
                        current_time = datetime.now()
            else:
                current_time = datetime.now()
        
        # Volume features (1-3)
        rel_volume = signal.get('rel_volume', 1.5)
        volume_ratio = rel_volume
        volume_spike = max(0, rel_volume - 1)
        volume_spike_log = np.log1p(volume_spike)
        
        # Stop loss feature (4)
        price = signal.get('price', 0)
        sl = signal.get('sl', price)
        sl_distance_pct = abs(price - sl) / price * 100 if price > 0 else 0.5
        
        # Time features (5-12)
        hour = current_time.hour
        minute = current_time.minute
        time_decimal = hour + minute / 60.0
        is_morning = 1 if 9.25 <= time_decimal <= 11.0 else 0
        is_afternoon = 1 if 14.0 <= time_decimal <= 15.5 else 0
        is_prime_time = 1 if 10.0 <= time_decimal <= 14.0 else 0
        day_of_week = current_time.weekday()
        is_monday = 1 if day_of_week == 0 else 0
        is_friday = 1 if day_of_week == 4 else 0
        
        # Recent performance features (13-16)
        recent_wins = self._get_recent_wins(symbol, n=5)
        recent_win_rate = self._get_recent_win_rate(symbol, n=10)
        trades_today = self._get_trades_today(symbol, current_time)
        signal_density = self._get_signal_density(symbol, current_time, hours=2)
        
        # Direction feature (17)
        direction = signal.get('direction', '🟢 BUY')
        is_long = 1 if '🟢' in direction or 'BUY' in direction.upper() else 0
        
        # Volatility features (18-21)
        if price_data is not None and len(price_data) >= 5:
            volatility_5d = price_data['close'].iloc[-5:].std() / price_data['close'].iloc[-5:].mean() * 100
            volatility_20d = price_data['close'].iloc[-20:].std() / price_data['close'].iloc[-20:].mean() * 100 if len(price_data) >= 20 else volatility_5d
            vol_ratio = volatility_5d / volatility_20d if volatility_20d > 0 else 1.0
            
            # Price position in recent range
            recent_high = price_data['high'].iloc[-20:].max() if len(price_data) >= 20 else price_data['high'].iloc[-5:].max()
            recent_low = price_data['low'].iloc[-20:].min() if len(price_data) >= 20 else price_data['low'].iloc[-5:].min()
            price_position = (price - recent_low) / (recent_high - recent_low) if recent_high > recent_low else 0.5
            
            # Update price history for future calculations
            self._update_price_history(symbol, price)
        else:
            # Use historical averages from training data if no price data
            volatility_5d = 2.5  # Typical NSE stock volatility
            volatility_20d = 2.5
            vol_ratio = 1.0
            price_position = 0.5
        
        # Build feature dict
        features = {
            'volume_ratio': volume_ratio,
            'volume_spike': volume_spike,
            'volume_spike_log': volume_spike_log,
            'sl_distance_pct': sl_distance_pct,
            'hour': hour,
            'time_decimal': time_decimal,
            'is_morning': is_morning,
            'is_afternoon': is_afternoon,
            'is_prime_time': is_prime_time,
            'day_of_week': day_of_week,
            'is_monday': is_monday,
            'is_friday': is_friday,
            'recent_wins': recent_wins,
            'recent_win_rate': recent_win_rate,
            'trades_today': trades_today,
            'signal_density': signal_density,
            'is_long': is_long,
            'volatility_5d': volatility_5d,
            'volatility_20d': volatility_20d,
            'vol_ratio': vol_ratio,
            'price_position': price_position,
        }
        
        return features
    
    
    def _features_to_array(self, features):
        """Convert feature dict to pandas DataFrame with correct feature names."""
        # Use DataFrame to preserve feature names (avoids sklearn warning)
        return pd.DataFrame([[features[col] for col in self.feature_columns]], 
                           columns=self.feature_columns)
    
    
    def _get_recent_wins(self, symbol, n=5):
        """Count wins in last N trades for this stock."""
        if symbol not in self.trade_history:
            return 3  # Default: assume moderate success
        
        recent = self.trade_history[symbol][-n:]
        return sum(1 for trade in recent if trade.get('won', False))
    
    
    def _get_recent_win_rate(self, symbol, n=10):
        """Calculate win rate over last N trades for this stock."""
        if symbol not in self.trade_history:
            return 0.61  # Default: baseline strategy win rate
        
        recent = self.trade_history[symbol][-n:]
        if not recent:
            return 0.61
        
        wins = sum(1 for trade in recent if trade.get('won', False))
        return wins / len(recent)
    
    
    def _get_trades_today(self, symbol, current_time):
        """Count trades on this stock today."""
        if symbol not in self.trade_history:
            return 0
        
        today_start = current_time.replace(hour=0, minute=0, second=0, microsecond=0)
        return sum(1 for trade in self.trade_history[symbol] 
                  if trade.get('timestamp', datetime.min) >= today_start)
    
    
    def _get_signal_density(self, symbol, current_time, hours=2):
        """Count signals in last N hours for this stock."""
        if symbol not in self.trade_history:
            return 0
        
        cutoff = current_time - timedelta(hours=hours)
        return sum(1 for trade in self.trade_history[symbol] 
                  if trade.get('timestamp', datetime.min) >= cutoff)
    
    
    def _update_price_history(self, symbol, price):
        """Update daily price history for volatility calculations."""
        if symbol not in self.price_history:
            self.price_history[symbol] = []
        
        # Keep last 30 days only
        self.price_history[symbol].append(price)
        if len(self.price_history[symbol]) > 30:
            self.price_history[symbol] = self.price_history[symbol][-30:]
    
    
    def record_trade_outcome(self, symbol, won, timestamp=None):
        """
        Record trade outcome for tracking recent_wins and recent_win_rate.
        
        Call this after each trade closes (TP or SL hit).
        
        Args:
            symbol: Stock symbol
            won: Boolean (True if TP hit, False if SL hit)
            timestamp: datetime of trade close (default: now)
        """
        if timestamp is None:
            timestamp = datetime.now()
        
        if symbol not in self.trade_history:
            self.trade_history[symbol] = []
        
        trade = {
            'timestamp': timestamp,
            'won': won,
        }
        
        self.trade_history[symbol].append(trade)
        
        # Keep last 50 trades per stock to avoid memory bloat
        if len(self.trade_history[symbol]) > 50:
            self.trade_history[symbol] = self.trade_history[symbol][-50:]
        
        log.debug(f"📊 {symbol}: Recorded {'WIN' if won else 'LOSS'} | Recent 5: {self._get_recent_wins(symbol, 5)}/5")
    
    
    def should_take_trade(self, signal, price_data=None):
        """
        Convenience method: Score signal and check if above threshold.
        
        Returns:
            tuple: (should_take: bool, quality_score: float)
        """
        quality_score = self.score_signal(signal, price_data)
        should_take = quality_score >= self.quality_threshold
        
        return should_take, quality_score
    
    
    def get_quality_label(self, quality_score):
        """
        Convert quality score to human-readable label.
        
        Returns:
            str: 'HIGH' (≥70%), 'MEDIUM' (≥60%), 'LOW' (≥50%), or 'REJECT' (<50%)
        """
        if quality_score >= 70:
            return 'HIGH'
        elif quality_score >= 60:
            return 'MEDIUM'
        elif quality_score >= 50:
            return 'LOW'
        else:
            return 'REJECT'
    
    
    def get_stats(self):
        """Get current scorer statistics."""
        total_stocks = len(self.trade_history)
        total_trades = sum(len(trades) for trades in self.trade_history.values())
        
        # Calculate overall win rate
        all_wins = sum(sum(1 for t in trades if t.get('won', False)) 
                      for trades in self.trade_history.values())
        overall_wr = all_wins / total_trades * 100 if total_trades > 0 else 0
        
        return {
            'stocks_tracked': total_stocks,
            'total_trades_recorded': total_trades,
            'overall_win_rate': round(overall_wr, 2),
            'quality_threshold': self.quality_threshold,
        }


# ═══════════════════════════════════════════════════════════════════
# Example Usage
# ═══════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    """Test scorer with sample signals."""
    
    print("\n" + "="*70)
    print("🤖 Random Forest Signal Quality Scorer - Test")
    print("="*70)
    
    # Initialize
    scorer = SignalQualityScorer(quality_threshold=70)
    
    # Sample signal (similar to scanner.py output)
    test_signal = {
        'symbol': 'RELIANCE',
        'direction': '🟢 BUY',
        'type': 'BULLISH MSS+FVG',
        'price': 2450.50,
        'sl': 2438.25,
        'tp1': 2468.50,
        'tp2': 2495.00,
        'rel_volume': 2.1,
        'rsi': 55.5,
        'time': '15-Jan 10:30',
        'strength': 4,
    }
    
    # Score signal
    quality_score = scorer.score_signal(test_signal)
    should_take, _ = scorer.should_take_trade(test_signal)
    quality_label = scorer.get_quality_label(quality_score)
    
    print(f"\n📊 Signal: {test_signal['symbol']} {test_signal['direction']}")
    print(f"   Price: ₹{test_signal['price']} | SL: ₹{test_signal['sl']} | TP1: ₹{test_signal['tp1']}")
    print(f"   Volume: {test_signal['rel_volume']}x | RSI: {test_signal['rsi']}")
    print(f"\n🎯 Quality Score: {quality_score}% ({quality_label})")
    print(f"   Decision: {'✅ TAKE TRADE' if should_take else '❌ SKIP TRADE'}")
    print(f"   Expected WR: {'87.85%' if quality_label == 'HIGH' else 'Lower'}")
    
    # Simulate recording some outcomes
    print(f"\n📝 Simulating trade outcomes...")
    scorer.record_trade_outcome('RELIANCE', won=True)
    scorer.record_trade_outcome('RELIANCE', won=True)
    scorer.record_trade_outcome('RELIANCE', won=False)
    scorer.record_trade_outcome('RELIANCE', won=True)
    
    # Re-score after building history
    quality_score2 = scorer.score_signal(test_signal)
    print(f"\n📊 After recording 4 trades (3 wins, 1 loss):")
    print(f"   New Quality Score: {quality_score2}% ({scorer.get_quality_label(quality_score2)})")
    
    # Stats
    stats = scorer.get_stats()
    print(f"\n📈 Scorer Stats:")
    print(f"   Stocks Tracked: {stats['stocks_tracked']}")
    print(f"   Total Trades: {stats['total_trades_recorded']}")
    print(f"   Overall WR: {stats['overall_win_rate']}%")
    print(f"   Threshold: {stats['quality_threshold']}%")
    
    print("\n" + "="*70)
    print("✅ Test Complete")
    print("="*70 + "\n")
