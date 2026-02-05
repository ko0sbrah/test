import time
import threading
import os
from datetime import datetime
import pytz
from mt5_bridge import MT5Bridge
from risk_manager import RiskManager
from strategy import LondonRangeFadeStrategy
import yaml


def check_kill_switch():
    """Check if kill switch file exists"""
    return os.path.exists('KILL_SWITCH.txt')


def main():
    """
    Main orchestrator for SA_Pulse_Trader
    Handles time checks, kill switch, and trade execution
    """
    print("🚀 Starting SA_Pulse_Trader...")
    
    # Load configuration
    if not os.path.exists('config.yaml'):
        print("❌ config.yaml not found! Please copy config.yaml.example to config.yaml and fill in your credentials.")
        return
    
    with open('config.yaml', 'r') as f:
        config = yaml.safe_load(f)
    
    # Display startup warning if in demo mode
    if config.get('account_type', 'demo') == 'demo':
        print("⚠️  PAPER TRADING MODE: This app will NOT trade real money until Day 91+ review")
    
    # Initialize components
    mt5_bridge = MT5Bridge()
    risk_manager = RiskManager()
    strategy = LondonRangeFadeStrategy(mt5_bridge, risk_manager)
    
    # Connect to MT5
    print("🔌 Connecting to MT5...")
    if not mt5_bridge.connect():
        print("❌ Failed to connect to MT5. Please ensure MT5 terminal is running.")
        return
    
    print("✅ Connected to MT5 successfully!")
    
    # Main trading loop
    print("⏳ Starting trading loop...")
    print("Trading window: 13:00-14:00 SAST (11:00-12:00 UTC)")
    print("Press Ctrl+C to stop the program")
    
    try:
        while True:
            # Check kill switch before every operation
            if check_kill_switch():
                print("🚨 KILL SWITCH ACTIVATED! Stopping all operations...")
                break
            
            # Run strategy cycle
            strategy.run_strategy_cycle()
            
            # Sleep for 1 minute before next check
            # In a real implementation, you might want to adjust this based on market conditions
            time.sleep(60)
            
    except KeyboardInterrupt:
        print("\n🛑 Manual interruption received. Shutting down gracefully...")
    
    finally:
        # Disconnect from MT5
        mt5_bridge.disconnect()
        print("👋 SA_Pulse_Trader shutdown complete.")


if __name__ == "__main__":
    main()