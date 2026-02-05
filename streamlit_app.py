import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
import pytz
from datetime import datetime
import os
import sqlite3
from mt5_bridge import MT5Bridge
from risk_manager import RiskManager
from strategy import LondonRangeFadeStrategy


def create_kill_switch():
    """Create the kill switch file"""
    with open('KILL_SWITCH.txt', 'w') as f:
        f.write(f'Kill switch activated at {datetime.now()}')
    st.success("Kill switch activated! All trading operations will halt.")


def remove_kill_switch():
    """Remove the kill switch file"""
    if os.path.exists('KILL_SWITCH.txt'):
        os.remove('KILL_SWITCH.txt')
        st.success("Kill switch deactivated! Trading operations can resume.")


def main():
    st.set_page_config(page_title="SA_Pulse_Trader Dashboard", layout="wide")
    
    # Display startup warning if in demo mode
    if os.path.exists('config.yaml'):
        import yaml
        with open('config.yaml', 'r') as f:
            config = yaml.safe_load(f)
            if config.get('account_type', 'demo') == 'demo':
                st.warning("⚠️ PAPER TRADING MODE: This app will NOT trade real money until Day 91+ review")
    
    st.title("SA_Pulse_Trader Dashboard")
    
    # Initialize components
    try:
        mt5_bridge = MT5Bridge()
        risk_manager = RiskManager()
        strategy = LondonRangeFadeStrategy(mt5_bridge, risk_manager)
    except Exception as e:
        st.error(f"Error initializing components: {str(e)}")
        return
    
    # Sidebar controls
    st.sidebar.header("Controls")
    
    # Kill switch section
    st.sidebar.subheader("Emergency Controls")
    if st.sidebar.button("ACTIVATE KILL SWITCH"):
        create_kill_switch()
    
    if st.sidebar.button("DEACTIVATE KILL SWITCH"):
        remove_kill_switch()
    
    if os.path.exists('KILL_SWITCH.txt'):
        st.sidebar.error("⚠️ KILL SWITCH ACTIVE")
    else:
        st.sidebar.success("✅ System operational")
    
    # Connect to MT5
    if st.sidebar.button("Connect to MT5"):
        if mt5_bridge.connect():
            st.sidebar.success("Connected to MT5")
        else:
            st.sidebar.error("Failed to connect to MT5")
    
    # Main dashboard sections
    col1, col2 = st.columns(2)
    col3, col4 = st.columns(2)
    
    # Panel 1: Live Signal Panel
    with col1:
        st.subheader("Live Signal Panel")
        
        # Get current price
        if mt5_bridge.connected:
            tick = mt5_bridge.get_symbol_info("EURUSD")
            if tick:
                current_price = tick.ask  # Using ask price
                
                # Show current price
                st.metric(label="Current Price", value=f"{current_price:.5f}")
                
                # Determine signal status
                signal = strategy.check_signal()
                
                # Display range if recorded
                if strategy.range_recorded:
                    st.write(f"Range High: {strategy.range_high:.5f}")
                    st.write(f"Range Low: {strategy.range_low:.5f}")
                    
                    # Color-code signal status
                    if signal == 'BUY':
                        st.success("🟢 BUY SIGNAL DETECTED")
                    elif signal == 'SELL':
                        st.error("🔴 SELL SIGNAL DETECTED")
                    else:
                        st.info("⚪ NO TRADE SIGNAL")
                else:
                    st.warning("Recording range... Please wait until 13:30 SAST")
            else:
                st.error("Could not fetch price data")
        else:
            st.warning("Connect to MT5 to see live data")
    
    # Panel 2: Trade Journal
    with col2:
        st.subheader("Trade Journal (Last 30)")
        
        try:
            # Get trade history from database
            trade_history = risk_manager.get_trade_history(limit=30)
            
            if trade_history:
                df = pd.DataFrame(trade_history, 
                                 columns=['Timestamp', 'Symbol', 'Direction', 'Entry', 'Exit', 'Pips', 'PnL', 'Status'])
                
                # Format numeric columns
                df['Entry'] = df['Entry'].map('{:.5f}'.format)
                df['Exit'] = df['Exit'].fillna(0).map('{:.5f}'.format)
                df['Pips'] = df['Pips'].fillna(0).map('{:.2f}'.format)
                df['PnL'] = df['PnL'].fillna(0).map('${:.2f}'.format)
                
                st.dataframe(df, use_container_width=True)
            else:
                st.info("No trades recorded yet")
        except Exception as e:
            st.error(f"Error loading trade history: {str(e)}")
    
    # Panel 3: Risk Monitor
    with col3:
        st.subheader("Risk Monitor")
        
        try:
            # Get performance metrics
            metrics = risk_manager.get_performance_metrics()
            
            # Display key metrics
            col3_1, col3_2, col3_3 = st.columns(3)
            
            with col3_1:
                st.metric(label="Win Rate", value=f"{metrics['win_rate']:.1f}%")
            
            with col3_2:
                st.metric(label="Total Trades", value=metrics['total_trades'])
            
            with col3_3:
                st.metric(label="Max Drawdown", value=f"${metrics['max_drawdown']:.2f}")
            
            # Display additional metrics
            st.write(f"Profitable Trades: {metrics['profitable_trades']}")
            st.write(f"Total P&L: ${metrics['total_pnl']:.2f}")
            st.write(f"Avg Win: ${metrics['avg_win']:.2f}")
            st.write(f"Avg Loss: ${metrics['avg_loss']:.2f}")
            
            # Plot equity curve
            timestamps, equity_values = risk_manager.get_equity_data()
            
            if len(equity_values) > 1:
                fig, ax = plt.subplots(figsize=(10, 4))
                ax.plot(equity_values)
                ax.set_title("Equity Curve")
                ax.set_xlabel("Trades")
                ax.set_ylabel("Equity ($)")
                st.pyplot(fig)
            else:
                st.info("No equity data to display")
                
        except Exception as e:
            st.error(f"Error loading risk data: {str(e)}")
    
    # Panel 4: System Status
    with col4:
        st.subheader("System Status")
        
        # Time zone info
        tz = pytz.timezone('Africa/Johannesburg')
        current_time = datetime.now(tz)
        st.write(f"Current SAST Time: {current_time.strftime('%Y-%m-%d %H:%M:%S')}")
        
        # Trading window status
        if strategy.is_trading_time():
            st.success("✅ Currently in trading window (13:00-14:00 SAST)")
        else:
            st.info("ℹ️ Outside trading window (13:00-14:00 SAST)")
        
        # Range recording status
        if strategy.is_range_recording_time():
            st.warning("🟡 Currently in range recording window (13:00-13:30 SAST)")
        else:
            st.info("ℹ️ Outside range recording window")
        
        # Connection status
        if mt5_bridge.connected:
            st.success("✅ Connected to MT5")
            
            # Get account info
            account_info = mt5_bridge.get_account_info()
            if account_info:
                st.write(f"Account: {account_info.login}")
                st.write(f"Balance: ${account_info.balance:.2f}")
                st.write(f"Equity: ${account_info.equity:.2f}")
        else:
            st.error("❌ Not connected to MT5")
        
        # Active positions
        if mt5_bridge.connected:
            positions = mt5_bridge.get_positions("EURUSD")
            if positions:
                st.warning(f"⚠️ Active positions: {len(positions)}")
                for pos in positions:
                    direction = "LONG" if pos.type == 1 else "SHORT"  # Note: MT5 uses different constants
                    st.write(f"- {direction}: {pos.volume} lots at {pos.price_open:.5f}")
            else:
                st.success("✅ No active positions")
        
        # Daily trade limit status
        if risk_manager.check_daily_trade_limit():
            st.success("✅ Daily trade limit not reached")
        else:
            st.warning("⚠️ Daily trade limit reached")
    
    # Auto-refresh the dashboard
    st_autorefresh = st.empty()
    # Note: We're not implementing auto-refresh here to avoid continuous API calls
    # In a production environment, you would implement proper refresh mechanisms


if __name__ == "__main__":
    main()