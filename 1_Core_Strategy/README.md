# Core Strategy

This folder contains the main trading strategy implementation.

## Structure:
- `scanner/` - Real-time NSE scanner with FVG detection
- `alerts/` - Telegram alert system
- `config/` - API credentials and configuration

## Main Files:
- `scanner/scanner.py` - Main scanner (run this for live trading)
- `config/config.py` - Angel One API & Telegram Bot config
- `config/angel_api.py` - Angel One API wrapper

## Usage:
```bash
python scanner/scanner.py
```
