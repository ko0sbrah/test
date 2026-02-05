import MetaTrader5 as mt5
import pandas as pd
from datetime import datetime, timedelta
import pytz
import time
import threading


class LondonRangeFadeStrategy:
    """
    Implements the "London Range Fade" strategy for EUR/USD:
    - During 13:00-13:30 SAST (11:00-12:00 UTC), record 15-min high/low
    - If price breaks >5 pips above high → SELL
    - If price breaks <5 pips below low → BUY
    - Exit exactly 120 minutes after entry OR at -8 pip stop loss (whichever first)
    """
    
    def __init__(self, mt5_bridge, risk_manager, symbol="EURUSD"):
        self.mt5_bridge = mt5_bridge
        self.risk_manager = risk_manager
        self.symbol = symbol
        self.timezone_sast = pytz.timezone('Africa/Johannesburg')
        self.timezone_utc = pytz.UTC
        
        # Trading hours (SAST: 13:00-14:00 = UTC: 11:00-12:00)
        self.trading_start_sast = {'hour': 13, 'minute': 0}
        self.trading_end_sast = {'hour': 14, 'minute': 0}
        
        # Range recording hours (SAST: 13:00-13:30 = UTC: 11:00-11:30)
        self.range_start_sast = {'hour': 13, 'minute': 0}
        self.range_end_sast = {'hour': 13, 'minute': 30}
        
        # Strategy parameters
        self.pip_threshold = 5  # Minimum breakout for signal
        self.stop_loss_pips = 8  # Stop loss in pips
        self.hard_exit_minutes = 120  # Exit after 120 minutes
        
        # Range boundaries storage
        self.range_high = None
        self.range_low = None
        self.range_recorded = False
        
        # Active trade tracking
        self.active_trade_ticket = None
        self.trade_entry_time = None
        self.trade_direction = None
        
    def is_trading_time(self):
        """
        Check if current time is within trading window (13:00-14:00 SAST)
        """
        current_time_sast = datetime.now(self.timezone_sast)
        current_hour = current_time_sast.hour
        current_minute = current_time_sast.minute
        
        # Check if within trading window
        if (current_hour == 13 and current_minute >= 0) or (current_hour == 14 and current_minute == 0):
            return True
        return False
    
    def is_range_recording_time(self):
        """
        Check if current time is within range recording window (13:00-13:30 SAST)
        """
        current_time_sast = datetime.now(self.timezone_sast)
        current_hour = current_time_sast.hour
        current_minute = current_time_sast.minute
        
        # Check if within range recording window
        if current_hour == 13 and current_minute >= 0 and current_minute < 30:
            return True
        return False
    
    def record_range_boundaries(self):
        """
        Record high/low during 13:00-13:30 SAST window using 15-minute bars
        """
        if not self.is_range_recording_time():
            return False
        
        # Get 15-minute bars for the range period
        bars = self.mt5_bridge.get_rates(
            symbol=self.symbol, 
            timeframe=mt5.TIMEFRAME_M15, 
            count=4  # Last 4 15-minute bars (last hour)
        )
        
        if bars is None or len(bars) == 0:
            print("No data available for range calculation")
            return False
        
        # Calculate the range from the last 2 hours of 15-min bars during the range period
        # Since we're in the range period, we want the high/low of the current range
        current_time_sast = datetime.now(self.timezone_sast)
        
        # Find bars that fall within the range period (13:00-13:30 SAST)
        range_bars = []
        for _, bar in bars.iterrows():
            # Convert MT5 timestamp to SAST
            bar_time = pd.to_datetime(bar['time'], unit='s').tz_localize(self.timezone_utc).astimezone(self.timezone_sast)
            
            if (bar_time.hour == 13 and bar_time.minute >= 0 and bar_time.minute < 30):
                range_bars.append(bar)
        
        if not range_bars:
            print("No bars found in range period")
            return False
        
        # Calculate high and low for the range
        highs = [bar.high for bar in range_bars]
        lows = [bar.low for bar in range_bars]
        
        self.range_high = max(highs)
        self.range_low = min(lows)
        self.range_recorded = True
        
        print(f"Range recorded: High={self.range_high}, Low={self.range_low}")
        return True
    
    def check_signal(self):
        """
        Check for trading signals based on range breakout
        Returns: 'BUY', 'SELL', or None
        """
        if not self.range_recorded:
            print("Range not recorded yet, waiting...")
            return None
        
        # Get current price
        tick = mt5.symbol_info_tick(self.symbol)
        if tick is None:
            print("Could not get current price")
            return None
        
        current_price = tick.ask  # Using ask price for signal checking
        
        # Calculate pip difference from range boundaries
        high_diff_pips = (current_price - self.range_high) * 10000  # Convert to pips for EUR/USD
        low_diff_pips = (self.range_low - current_price) * 10000   # Convert to pips for EUR/USD
        
        print(f"Current price: {current_price}, Range High: {self.range_high}, Range Low: {self.range_low}")
        print(f"High diff: {high_diff_pips:.2f} pips, Low diff: {low_diff_pips:.2f} pips")
        
        # Check for buy signal (price breaks below range low by >5 pips)
        if low_diff_pips > self.pip_threshold:
            print(f"BUY signal detected! Price {current_price} is {low_diff_pips:.2f} pips below range low {self.range_low}")
            return 'BUY'
        
        # Check for sell signal (price breaks above range high by >5 pips)
        elif high_diff_pips > self.pip_threshold:
            print(f"SELL signal detected! Price {current_price} is {high_diff_pips:.2f} pips above range high {self.range_high}")
            return 'SELL'
        
        return None
    
    def calculate_stop_loss(self, entry_price, direction):
        """
        Calculate stop loss price based on entry price and direction
        """
        if direction == 'BUY':
            # For buy orders, stop loss is below entry
            stop_loss = entry_price - (self.stop_loss_pips / 10000)  # Convert pips to price for EUR/USD
        elif direction == 'SELL':
            # For sell orders, stop loss is above entry
            stop_loss = entry_price + (self.stop_loss_pips / 10000)  # Convert pips to price for EUR/USD
        else:
            return None
        
        return stop_loss
    
    def enter_trade(self, direction):
        """
        Enter a trade based on signal direction
        """
        # First, check if we're allowed to make another trade today
        if not self.risk_manager.check_daily_trade_limit():
            print("Daily trade limit reached, cannot enter new trade")
            return False
        
        # Calculate position size (risk 1% of account equity)
        position_size = self.risk_manager.calculate_position_size(self.stop_loss_pips)
        
        # Get current price for entry
        tick = mt5.symbol_info_tick(self.symbol)
        if tick is None:
            print("Could not get current price for entry")
            return False
        
        if direction == 'BUY':
            entry_price = tick.ask
            order_type = mt5.ORDER_TYPE_BUY
        elif direction == 'SELL':
            entry_price = tick.bid
            order_type = mt5.ORDER_TYPE_SELL
        else:
            print(f"Invalid direction: {direction}")
            return False
        
        # Calculate stop loss
        stop_loss = self.calculate_stop_loss(entry_price, direction)
        
        # Place order through MT5 bridge
        result = self.mt5_bridge.place_order(
            symbol=self.symbol,
            order_type=order_type,
            volume=position_size,
            price=None,  # Use market price
            stop_loss=stop_loss,
            comment=f"SA_Pulse_Trader_{direction}"
        )
        
        if result is None:
            print("Failed to place order")
            return False
        
        # Record the trade in the risk manager
        trade_id = self.risk_manager.record_trade(
            symbol=self.symbol,
            direction=direction,
            entry_price=entry_price
        )
        
        # Store trade information
        self.active_trade_ticket = result.order
        self.trade_entry_time = datetime.now()
        self.trade_direction = direction
        
        print(f"Trade entered: {direction} {position_size} lots at {entry_price}, SL: {stop_loss}")
        print(f"Trade ID: {trade_id}, Ticket: {self.active_trade_ticket}")
        
        # Start the hard exit timer in a separate thread
        self.start_hard_exit_timer()
        
        return True
    
    def start_hard_exit_timer(self):
        """
        Start a background thread to close the position after hard_exit_minutes
        """
        def exit_after_delay():
            time.sleep(self.hard_exit_minutes * 60)  # Convert minutes to seconds
            
            if self.active_trade_ticket:
                print(f"Hard exit timer triggered - closing position after {self.hard_exit_minutes} minutes")
                self.close_active_position()
        
        timer_thread = threading.Thread(target=exit_after_delay, daemon=True)
        timer_thread.start()
    
    def close_active_position(self):
        """
        Close the currently active position
        """
        if not self.active_trade_ticket:
            print("No active position to close")
            return False
        
        # Get current position info
        positions = self.mt5_bridge.get_positions(self.symbol)
        if not positions:
            print("No positions found")
            self.active_trade_ticket = None
            self.trade_entry_time = None
            self.trade_direction = None
            return True
        
        # Find our specific position
        our_position = None
        for pos in positions:
            if pos.ticket == self.active_trade_ticket:
                our_position = pos
                break
        
        if not our_position:
            print("Active ticket not found in current positions")
            self.active_trade_ticket = None
            self.trade_entry_time = None
            self.trade_direction = None
            return False
        
        # Get current price for exit calculation
        tick = mt5.symbol_info_tick(self.symbol)
        if tick is None:
            print("Could not get current price for exit")
            return False
        
        exit_price = tick.bid if our_position.type == mt5.POSITION_TYPE_BUY else tick.ask
        
        # Calculate pips and PnL
        if self.trade_direction == 'BUY':
            pips = (exit_price - our_position.price_open) * 10000
        else:  # SELL
            pips = (our_position.price_open - exit_price) * 10000
        
        # Estimate PnL (this is approximate)
        # For micro lots (0.01), each pip is typically worth $0.10 for EUR/USD
        estimated_pnl = pips * 0.1 * our_position.volume * 100  # Adjust based on actual lot size
        
        # Close the position
        result = self.mt5_bridge.close_position(self.active_trade_ticket)
        
        if result is None:
            print("Failed to close position")
            return False
        
        # Update trade record
        self.risk_manager.update_trade(
            trade_id=self.active_trade_ticket,  # This might need adjustment depending on how trade IDs are tracked
            exit_price=exit_price,
            pips=pips,
            pnl=estimated_pnl,
            status='CLOSED'
        )
        
        print(f"Position closed: Exit at {exit_price}, Pips: {pips:.2f}, Estimated PnL: ${estimated_pnl:.2f}")
        
        # Reset trade tracking
        self.active_trade_ticket = None
        self.trade_entry_time = None
        self.trade_direction = None
        
        return True
    
    def monitor_position(self):
        """
        Monitor active position for stop loss conditions
        """
        if not self.active_trade_ticket:
            return True  # No active position to monitor
        
        # Get current position
        positions = self.mt5_bridge.get_positions(self.symbol)
        if not positions:
            # Position might have been closed externally
            self.active_trade_ticket = None
            self.trade_entry_time = None
            self.trade_direction = None
            return True
        
        # Find our specific position
        our_position = None
        for pos in positions:
            if pos.ticket == self.active_trade_ticket:
                our_position = pos
                break
        
        if not our_position:
            # Position not found, reset tracking
            self.active_trade_ticket = None
            self.trade_entry_time = None
            self.trade_direction = None
            return True
        
        # Check if stop loss has been hit
        tick = mt5.symbol_info_tick(self.symbol)
        if tick is None:
            return True  # Skip this check if we can't get price
        
        # Determine if stop loss condition is met
        if self.trade_direction == 'BUY':
            # For buy orders, if current bid price <= stop loss, close position
            if tick.bid <= our_position.sl:
                print("Stop loss hit for BUY position, closing...")
                self.close_active_position()
        elif self.trade_direction == 'SELL':
            # For sell orders, if current ask price >= stop loss, close position
            if tick.ask >= our_position.sl:
                print("Stop loss hit for SELL position, closing...")
                self.close_active_position()
        
        return True
    
    def run_strategy_cycle(self):
        """
        Main strategy cycle - check for range recording or trading opportunities
        """
        # Check if it's range recording time
        if self.is_range_recording_time():
            if not self.range_recorded:
                self.record_range_boundaries()
            return
        
        # Check if it's trading time
        if not self.is_trading_time():
            # Outside trading time, reset range and return
            self.range_recorded = False
            self.range_high = None
            self.range_low = None
            return
        
        # It's trading time, check for signals
        if not self.range_recorded:
            # Still waiting for range to be recorded
            print("Waiting for range to be recorded...")
            return
        
        # Monitor any active position first
        self.monitor_position()
        
        # Only look for new entries if no active position
        if not self.active_trade_ticket:
            signal = self.check_signal()
            if signal:
                self.enter_trade(signal)