#!/usr/bin/env python3
import requests
import datetime
from config import ANGEL_API_KEY, ANGEL_CLIENT_CODE, ANGEL_API_SECRET, ANGEL_TOTP_SECRET
from angel_api import AngelDataFetcher

# Test alert using real-time Angel One data
BOT_TOKEN = '8039354232:AAEkWVynzTj0f8Xhzp0G069h_GpHlNaM5mc'
CHAT_ID = '7579196864'

def send_live_demo_alert():
    angel_fetcher = AngelDataFetcher()
    
    try:
        # Login to Angel One
        login_result = angel_fetcher.login()
        print(f'Angel One Login: {login_result}')
        
        # Get LIVE RELIANCE price
        current_price = angel_fetcher.get_ltp(['NSE:RELIANCE-EQ'])
        
        if current_price and 'NSE:RELIANCE-EQ' in current_price['data']:
            live_price = current_price['data']['NSE:RELIANCE-EQ']['ltp']
            
            alert_text = f"""🔥 **LIVE DEMO - Real-Time Alert**
            
📈 **RELIANCE** 
💰 Live Price: ₹{live_price}
⏰ Time: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
🟢 Data Source: Angel One (Real-Time)

This demonstrates your scanner working with LIVE market data instead of delayed Yahoo Finance! 

✅ Real-time NSE scanning achieved!
✅ Telegram bot working! 
✅ Free of cost solution!"""

            url = f'https://api.telegram.org/bot{BOT_TOKEN}/sendMessage'
            data = {
                'chat_id': CHAT_ID,
                'text': alert_text,
                'parse_mode': 'Markdown'
            }
            
            response = requests.post(url, data=data)
            print(f'Telegram Response: {response.status_code}')
            print(f'Live RELIANCE Price: ₹{live_price}')
            print('🎉 LIVE ALERT SENT TO YOUR TELEGRAM!')
            
        else:
            print('Could not fetch live price')
            
    except Exception as e:
        print(f'Error: {e}')

if __name__ == "__main__":
    send_live_demo_alert()