# SA_Pulse_Trader - EUR/USD Automated Trading System

## ⚠️ CRITICAL WARNINGS - READ FIRST

- **This is a LEARNING PROJECT. Most algo traders lose money. Start with paper trading.**
- **Pepperstone MT5 requires WINDOWS OS. Mac/Linux users need Windows VM.**
- **Never trade live before completing 90 days of consistent paper trading.**
- **SA residents: Stay under R1M foreign investment allowance. Start with $100 live capital.**
- **Paraguay residents: Pepperstone accepts Paraguayan clients—no restrictions.**

---

## Overview

SA_Pulse_Trader is an automated trading system designed specifically for EUR/USD forex trading using the "London Range Fade" strategy. The system operates exclusively during the London trading session (13:00-14:00 SAST) and implements strict risk management protocols.

### Core Features

- **Market**: EUR/USD only
- **Trading Window**: 13:00-14:00 SAST (11:00-12:00 UTC) daily
- **Strategy**: London Range Fade - records 15-min high/low during 13:00-13:30 SAST, then fades breakouts
- **Risk Management**: Exactly 1% account equity risk per trade
- **Safety**: PAPER TRADING ONLY by default, live trading locked until day 91+
- **Interface**: Streamlit dashboard with 4-panel monitoring system

---

## Setup Guide for SA/Paraguay Users

### A. Opening Pepperstone MT5 Demo Account (SA/Paraguay Accepted)

1. Visit Pepperstone's website and navigate to "Open Account"
2. Select "Demo Account" option
3. Fill in personal details:
   - South African/Paraguayan citizens are accepted
   - Provide valid identification (passport/ID card)
   - Proof of address (utility bill/bank statement less than 3 months old)
4. Choose account type: Standard
5. Select leverage: 1:1 (we enforce this in software anyway)
6. Complete the short questionnaire
7. Verify your email address
8. Download the MT5 platform for Windows

### B. Installing MT5 Terminal on Windows

1. Download MetaTrader 5 from MetaQuotes or your broker's website
2. Run the installer as Administrator
3. Follow installation prompts
4. Launch MT5 and accept terms
5. Add your broker server: "Pepperstone-Demo" (or your broker's server name)
6. Log in with your demo account credentials
7. Ensure you can see EUR/USD in the Market Watch
8. Right-click EUR/USD → "Chart Window" to open the chart

### C. Getting MT5 Login Credentials

1. After opening your demo account, you'll receive:
   - Account number (login)
   - Password (investor password also provided)
   - Server name (e.g., "Pepperstone-Demo")
2. Keep these credentials secure
3. Note: You'll need both investor and trader passwords for full functionality

### D. Running App in Paper Mode

1. Install Python 3.8+ on your Windows machine
2. Clone/download this repository
3. Navigate to the project directory
4. Install dependencies: `pip install -r requirements.txt`
5. Copy `config.yaml.example` to `config.yaml`
6. Edit `config.yaml` with your credentials:
   ```yaml
   account_type: "demo"  # Keep as "demo" for paper trading
   mt5_login: [your_account_number]
   mt5_password: [your_password]
   mt5_server: "Pepperstone-Demo"
   account_equity: 1000.0  # Adjust to match your demo account balance
   timezone: "Africa/Johannesburg"
   ```
7. Run the main application: `python main.py`
8. For the dashboard: `streamlit run streamlit_app.py`

### E. 90-Day Paper Trading Checklist Before Live Consideration

**Days 1-7: System Familiarization**
- [ ] Verify all components connect properly
- [ ] Understand dashboard panels
- [ ] Observe range formation and signal generation
- [ ] Learn emergency controls

**Days 8-30: Pattern Recognition**
- [ ] Document why trades succeed/fail
- [ ] Note market conditions affecting performance
- [ ] Track consistency of range formation
- [ ] Monitor risk management effectiveness

**Days 31-60: Performance Analysis**
- [ ] Maintain win rate > 45%
- [ ] Keep max drawdown < 5% of account
- [ ] Average win/loss ratio > 1.0
- [ ] No consecutive losing streaks > 3

**Days 61-90: Consistency Validation**
- [ ] Achieve positive overall P&L
- [ ] Consistent monthly returns
- [ ] Proper risk management execution
- [ ] Emotional discipline maintained throughout

**Day 90+: Live Trading Preparation**
- [ ] Modify config to enable live trading
- [ ] Start with minimal capital ($100-200)
- [ ] Continue paper alongside live initially
- [ ] Maintain same risk management rules

---

## System Architecture

### Components

1. **main.py** - Orchestrator managing time checks, kill switch, and execution flow
2. **strategy.py** - London Range Fade logic with 5-pip breakout filter
3. **risk_manager.py** - Position sizing (1% risk), leverage enforcement, daily trade lock
4. **mt5_bridge.py** - MT5 connection wrapper with error handling + 1:1 leverage enforcement
5. **streamlit_app.py** - Dashboard with 4 panels (signals, journal, risk, controls)
6. **backtester.py** - Historical backtest on 6 months EUR/USD data
7. **config.yaml** - Configuration settings
8. **requirements.txt** - Dependencies

### Safety Mechanisms

1. **Paper Trading Lock**: If `account_type="demo"` OR `days_paper_trading < 90` → BLOCK live execution
2. **Kill Switch**: Before EVERY broker action, check if `KILL_SWITCH.txt` exists → HALT if present
3. **Position Sizing**: Calculate lot size to risk exactly 1% account equity at 8-pip stop loss
4. **Leverage Enforcement**: Set order.leverage = 1.0 in EVERY order request
5. **Daily Trade Limit**: Track last trade timestamp → reject new trades within 24h
6. **Hard Exit Timer**: Background thread closes position exactly 120 mins after entry
7. **Start-up Warning**: Full-screen warning displayed: "PAPER TRADING MODE"

### Strategy Rules

**London Range Fade Strategy:**
- During 13:00-13:30 SAST, record 15-min high/low
- If price breaks >5 pips above high → SELL
- If price breaks <5 pips below low → BUY  
- Exit exactly 120 minutes after entry OR at -8 pip stop loss (whichever comes first)
- Max 1 trade per 24h period
- Position size: Exactly 1% of account equity risk

---

## Usage Instructions

### Running the Application

1. **Start MT5 Terminal**: Ensure it's running with your broker account connected
2. **Run Main Trader**: `python main.py`
3. **Monitor Dashboard**: `streamlit run streamlit_app.py`
4. **Emergency Controls**: Create `KILL_SWITCH.txt` to halt all operations immediately

### Dashboard Panels

1. **Live Signal Panel**: Real-time price, 15-min range box, signal status (green=BUY/red=SELL/gray=NO TRADE)
2. **Trade Journal**: Table of last 30 trades (timestamp, direction, entry, exit, pips, PnL)
3. **Risk Monitor**: Equity curve, win rate %, max drawdown, days in paper phase
4. **Emergency Controls**: "ACTIVATE KILL SWITCH" button (creates KILL_SWITCH.txt)

### Backtesting

Run the backtester to evaluate strategy performance:
```bash
python backtester.py
```

---

## Risk Warnings

- **Past performance does not guarantee future results**
- **Only risk capital you can afford to lose**
- **Currency trading involves substantial risk and may not be suitable for all investors**
- **Consider seeking independent financial advice**
- **The system is designed for educational purposes primarily**

---

## Troubleshooting

**Common Issues:**
- MT5 not connecting: Ensure terminal is running and logged in
- No signals appearing: Verify correct time zone and trading hours
- Orders not executing: Check account balance and margin requirements
- Dashboard not updating: Refresh browser or restart streamlit

For technical support, please check the GitHub issues page or contact the developer.