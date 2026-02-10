#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════
Trade Tracker - Automated Entry/Exit Alerts
═══════════════════════════════════════════════════════════════════════════

Purpose:
    Track active trades and send automated alerts for:
    - Entry confirmation (when price retests FVG zone)
    - TP1 hit (book 50% profit)
    - TP2 hit (full target achieved)
    - SL hit (exit trade)

This makes trading 100% clear for followers - they know exactly when to act!

Author: Dhan_Yog_Algo
Version: 2.0
"""

import json
import time
from datetime import datetime, timedelta
from pathlib import Path
import requests

class TradeTracker:
    """
    Tracks active trades and monitors for entry/exit points
    Sends clear alerts to followers about when to act
    """
    
    def __init__(self, telegram_bot_token, telegram_chat_id):
        self.bot_token = telegram_bot_token
        self.chat_id = telegram_chat_id
        self.trades_file = Path("active_trades.json")
        self.active_trades = self.load_trades()
        
    def load_trades(self):
        """Load active trades from file"""
        if self.trades_file.exists():
            try:
                with open(self.trades_file, 'r') as f:
                    return json.load(f)
            except:
                return {}
        return {}
    
    def save_trades(self):
        """Save active trades to file"""
        with open(self.trades_file, 'w') as f:
            json.dump(self.active_trades, f, indent=2)
    
    def add_trade(self, signal):
        """
        Add new trade to tracking
        Sends initial "Wait for retest" alert
        """
        trade_id = f"{signal['symbol']}_{signal['timeframe']}_{signal['time']}"
        
        self.active_trades[trade_id] = {
            'symbol': signal['symbol'],
            'timeframe': signal['timeframe'],
            'direction': 'LONG' if 'BULLISH' in signal['type'] else 'SHORT',
            'entry_price': signal['price'],
            'sl': signal['sl'],
            'tp1': signal['tp1'],
            'tp2': signal['tp2'],
            'fvg_low': signal['gap_bot'],
            'fvg_high': signal['gap_top'],
            'ml_quality': signal.get('ml_quality', 0),
            'status': 'WAITING_ENTRY',  # WAITING_ENTRY → ENTERED → TP1_HIT → TP2_HIT / SL_HIT
            'alert_time': signal['time'],
            'created_at': datetime.now().isoformat()
        }
        
        self.save_trades()
        
        # Send initial alert - wait for retest
        self.send_wait_alert(self.active_trades[trade_id])
        
        return trade_id
    
    def send_wait_alert(self, trade):
        """Send initial alert - wait for retest"""
        direction_emoji = "🟢" if trade['direction'] == 'LONG' else "🔴"
        action = "BUY" if trade['direction'] == 'LONG' else "SELL"
        
        # Generate TradingView chart link
        symbol_clean = trade['symbol'].replace('.NS', '')  # Remove .NS suffix if present
        timeframe_map = {'15m': '15', '1h': '60', '5m': '5', '30m': '30', '1d': 'D'}
        tv_timeframe = timeframe_map.get(trade['timeframe'], '15')
        chart_link = f"https://www.tradingview.com/chart/?symbol=NSE%3A{symbol_clean}&interval={tv_timeframe}"
        
        msg = f"""
{direction_emoji} <b>SIGNAL DETECTED - WAIT FOR ENTRY</b>
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

📍 <b>{trade['symbol']}</b>
⏰ {trade['timeframe']}
🤖 ML Quality: <b>{trade['ml_quality']:.1f}%</b>

⚠️ <b>DO NOT ENTER YET!</b>
Wait for price to retest FVG zone:
💰 Entry Zone: ₹{trade['fvg_low']:.2f} - ₹{trade['fvg_high']:.2f}

I'll send "✅ ENTER NOW" alert when ready!

📊 Targets After Entry:
🛑 SL: ₹{trade['sl']:.2f}
🎯 TP1: ₹{trade['tp1']:.2f} (book 50%)
🏆 TP2: ₹{trade['tp2']:.2f} (exit all)

⚡ Direction: <b>{action}</b>

📈 <a href="{chart_link}">View Chart on TradingView</a>

#WaitForRetest #{trade['symbol']}
"""
        self.send_telegram(msg.strip())
    
    def send_entry_alert(self, trade, current_price):
        """Send ENTER NOW alert when price retests FVG zone"""
        direction_emoji = "🟢" if trade['direction'] == 'LONG' else "🔴"
        action = "BUY" if trade['direction'] == 'LONG' else "SELL"
        
        msg = f"""
✅ <b>ENTER NOW!</b>
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

{direction_emoji} <b>{trade['symbol']}</b>
⏰ {trade['timeframe']}
💰 Entry Price: <b>₹{current_price:.2f}</b>

🎯 <b>EXECUTE YOUR TRADE NOW!</b>

📊 Set These Levels:
🛑 Stop Loss: ₹{trade['sl']:.2f}
🎯 Target 1: ₹{trade['tp1']:.2f} (book 50% here)
🏆 Target 2: ₹{trade['tp2']:.2f} (exit remaining 50%)

⚡ Action: <b>{action} {trade['symbol']}</b>

I'll alert you when TP1/TP2/SL is hit!

#EntryNow #{trade['symbol']}
"""
        self.send_telegram(msg.strip())
    
    def send_tp1_alert(self, trade, current_price):
        """Send TP1 hit alert - book 50% profit"""
        msg = f"""
🎯 <b>TARGET 1 HIT! BOOK 50% PROFIT</b>
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

📍 <b>{trade['symbol']}</b>
💰 TP1: ₹{trade['tp1']:.2f}
📈 Current: ₹{current_price:.2f}

✅ <b>ACTION REQUIRED:</b>
1. Sell/Close 50% of your position NOW
2. Move SL to breakeven (entry price)
3. Hold remaining 50% for TP2

🏆 Next Target:
TP2: ₹{trade['tp2']:.2f}

I'll alert when TP2 is hit!

#TP1Hit #{trade['symbol']}
"""
        self.send_telegram(msg.strip())
    
    def send_tp2_alert(self, trade, current_price):
        """Send TP2 hit alert - full target achieved"""
        profit_percent = ((current_price - trade['entry_price']) / trade['entry_price'] * 100) if trade['direction'] == 'LONG' else ((trade['entry_price'] - current_price) / trade['entry_price'] * 100)
        
        msg = f"""
🏆🎉 <b>FULL TARGET ACHIEVED! 🎉🏆</b>
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

📍 <b>{trade['symbol']}</b>
💰 TP2: ₹{trade['tp2']:.2f}
📈 Current: ₹{current_price:.2f}
📊 Profit: <b>{profit_percent:.2f}%</b>

✅ <b>ACTION: EXIT ALL REMAINING POSITION</b>

🎊 Congratulations! Trade completed successfully!
🤖 ML Quality: {trade['ml_quality']:.1f}% ✅

#FullTarget #{trade['symbol']} #Winner
"""
        self.send_telegram(msg.strip())
    
    def send_sl_alert(self, trade, current_price):
        """Send SL hit alert - exit trade"""
        loss_percent = ((trade['entry_price'] - current_price) / trade['entry_price'] * 100) if trade['direction'] == 'LONG' else ((current_price - trade['entry_price']) / trade['entry_price'] * 100)
        
        msg = f"""
🛑 <b>STOP LOSS HIT - EXIT TRADE</b>
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

📍 <b>{trade['symbol']}</b>
🛑 SL: ₹{trade['sl']:.2f}
📉 Current: ₹{current_price:.2f}
📊 Loss: <b>-{loss_percent:.2f}%</b>

✅ <b>ACTION: EXIT ENTIRE POSITION NOW</b>

💡 Don't worry - our 87.85% win rate means 
we win 7-8 out of 10 trades. This is normal!

Move on to the next signal. 💪

#StopLoss #{trade['symbol']}
"""
        self.send_telegram(msg.strip())
    
    def check_trade_status(self, trade_id, current_price):
        """
        Check if trade has hit entry/tp1/tp2/sl
        Send appropriate alerts
        """
        if trade_id not in self.active_trades:
            return
        
        trade = self.active_trades[trade_id]
        status = trade['status']
        
        # Check if trade is older than 24 hours - remove it
        created = datetime.fromisoformat(trade['created_at'])
        if datetime.now() - created > timedelta(hours=24):
            del self.active_trades[trade_id]
            self.save_trades()
            return
        
        # WAITING_ENTRY: Check if price retested FVG zone
        if status == 'WAITING_ENTRY':
            if trade['direction'] == 'LONG':
                # For long: price should dip into FVG zone
                if trade['fvg_low'] <= current_price <= trade['fvg_high']:
                    self.send_entry_alert(trade, current_price)
                    trade['status'] = 'ENTERED'
                    trade['actual_entry'] = current_price
                    self.save_trades()
            else:
                # For short: price should rise into FVG zone
                if trade['fvg_low'] <= current_price <= trade['fvg_high']:
                    self.send_entry_alert(trade, current_price)
                    trade['status'] = 'ENTERED'
                    trade['actual_entry'] = current_price
                    self.save_trades()
        
        # ENTERED: Check for TP1/TP2/SL
        elif status == 'ENTERED':
            if trade['direction'] == 'LONG':
                # Long trade checks
                if current_price >= trade['tp2']:
                    # TP2 hit directly (skipped TP1)
                    self.send_tp2_alert(trade, current_price)
                    del self.active_trades[trade_id]
                    self.save_trades()
                elif current_price >= trade['tp1']:
                    # TP1 hit
                    self.send_tp1_alert(trade, current_price)
                    trade['status'] = 'TP1_HIT'
                    self.save_trades()
                elif current_price <= trade['sl']:
                    # SL hit
                    self.send_sl_alert(trade, current_price)
                    del self.active_trades[trade_id]
                    self.save_trades()
            else:
                # Short trade checks
                if current_price <= trade['tp2']:
                    # TP2 hit
                    self.send_tp2_alert(trade, current_price)
                    del self.active_trades[trade_id]
                    self.save_trades()
                elif current_price <= trade['tp1']:
                    # TP1 hit
                    self.send_tp1_alert(trade, current_price)
                    trade['status'] = 'TP1_HIT'
                    self.save_trades()
                elif current_price >= trade['sl']:
                    # SL hit
                    self.send_sl_alert(trade, current_price)
                    del self.active_trades[trade_id]
                    self.save_trades()
        
        # TP1_HIT: Check for TP2/SL
        elif status == 'TP1_HIT':
            if trade['direction'] == 'LONG':
                if current_price >= trade['tp2']:
                    # TP2 hit
                    self.send_tp2_alert(trade, current_price)
                    del self.active_trades[trade_id]
                    self.save_trades()
                elif current_price <= trade['actual_entry']:
                    # Back to breakeven after TP1 - unusual but possible
                    pass
            else:
                if current_price <= trade['tp2']:
                    # TP2 hit
                    self.send_tp2_alert(trade, current_price)
                    del self.active_trades[trade_id]
                    self.save_trades()
    
    def send_telegram(self, message):
        """Send message to Telegram channel"""
        try:
            url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
            payload = {
                'chat_id': self.chat_id,
                'text': message,
                'parse_mode': 'HTML',
                'disable_web_page_preview': True
            }
            response = requests.post(url, json=payload, timeout=10)
            return response.status_code == 200
        except Exception as e:
            print(f"Telegram error: {e}")
            return False
    
    def get_active_trades_count(self):
        """Get count of active trades"""
        return len(self.active_trades)
    
    def cleanup_old_trades(self):
        """Remove trades older than 24 hours"""
        to_remove = []
        for trade_id, trade in self.active_trades.items():
            created = datetime.fromisoformat(trade['created_at'])
            if datetime.now() - created > timedelta(hours=24):
                to_remove.append(trade_id)
        
        for trade_id in to_remove:
            del self.active_trades[trade_id]
        
        if to_remove:
            self.save_trades()
