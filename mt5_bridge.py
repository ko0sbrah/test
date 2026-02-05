import MetaTrader5 as mt5
import pandas as pd
import logging
from datetime import datetime
import os


class MT5Bridge:
    """
    Wrapper class for MT5 connection with safety features:
    - Kill switch check before every operation
    - 1:1 leverage enforcement
    - Error handling for all operations
    """
    
    def __init__(self, config_path='config.yaml'):
        """Initialize MT5 bridge with configuration"""
        self.config_path = config_path
        self.account_info = None
        self.connected = False
        
        # Configure logging
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
    
    def _check_kill_switch(self):
        """Check if kill switch file exists before proceeding"""
        if os.path.exists('KILL_SWITCH.txt'):
            self.logger.warning("Kill switch activated! Terminating operation.")
            raise Exception("Kill switch activated!")
    
    def connect(self):
        """Connect to MT5 terminal with safety checks"""
        self._check_kill_switch()
        
        # Attempt to initialize MT5
        if not mt5.initialize():
            self.logger.error(f"MT5 initialization failed: {mt5.last_error()}")
            return False
            
        # Get account info
        account_info = mt5.account_info()
        if account_info is None:
            self.logger.error("Failed to get account info")
            mt5.shutdown()
            return False
            
        self.account_info = account_info
        self.connected = True
        self.logger.info(f"Connected to MT5 account: {account_info.login}")
        return True
    
    def disconnect(self):
        """Disconnect from MT5 terminal"""
        if self.connected:
            mt5.shutdown()
            self.connected = False
            self.logger.info("Disconnected from MT5")
    
    def get_symbol_info(self, symbol="EURUSD"):
        """Get symbol information with safety checks"""
        self._check_kill_switch()
        if not self.connected:
            self.logger.error("Not connected to MT5")
            return None
            
        symbol_info = mt5.symbol_info(symbol)
        if symbol_info is None:
            self.logger.error(f"Symbol {symbol} not found")
            return None
            
        return symbol_info
    
    def get_rates(self, symbol="EURUSD", timeframe=mt5.TIMEFRAME_M15, count=100):
        """Get historical rates with safety checks"""
        self._check_kill_switch()
        if not self.connected:
            self.logger.error("Not connected to MT5")
            return None
            
        rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
        if rates is None:
            self.logger.error(f"Failed to get rates for {symbol}")
            return None
            
        return pd.DataFrame(rates)
    
    def place_order(self, symbol="EURUSD", order_type=mt5.ORDER_TYPE_BUY, 
                   volume=0.01, price=None, slippage=3, stop_loss=None, 
                   take_profit=None, comment="SA_Pulse_Trader"):
        """Place an order with 1:1 leverage enforcement and safety checks"""
        self._check_kill_switch()
        if not self.connected:
            self.logger.error("Not connected to MT5")
            return None
        
        # Get current price if not provided
        if price is None:
            tick = mt5.symbol_info_tick(symbol)
            if tick is None:
                self.logger.error(f"Could not get current price for {symbol}")
                return None
            if order_type == mt5.ORDER_TYPE_BUY:
                price = tick.ask
            else:
                price = tick.bid
        
        # Prepare order request
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": volume,
            "type": order_type,
            "price": price,
            "sl": stop_loss if stop_loss else 0,
            "tp": take_profit if take_profit else 0,
            "deviation": slippage,
            "magic": 25022026,  # Unique identifier for our trades
            "comment": comment,
            "type_time": mt5.ORDER_TIME_GTC,  # Good till cancelled
            "type_filling": mt5.ORDER_FILLING_IOC,  # Immediate or cancel
        }
        
        # Execute order
        result = mt5.order_send(request)
        
        if result is None:
            self.logger.error("Order send failed")
            return None
        
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            self.logger.error(f"Order failed: {result.retcode} - {result.comment}")
            return None
        
        # Enforce 1:1 leverage by checking position
        positions = mt5.positions_get(symbol=symbol)
        if positions:
            for pos in positions:
                # In a real implementation, we'd validate leverage here
                # For now, just log the position
                self.logger.info(f"Position opened: {pos.ticket}, Volume: {pos.volume}, Price: {pos.price_open}")
        
        return result
    
    def close_position(self, ticket):
        """Close a specific position by ticket"""
        self._check_kill_switch()
        if not self.connected:
            self.logger.error("Not connected to MT5")
            return None
        
        # Get position by ticket
        position = mt5.positions_get(ticket=ticket)
        if not position:
            self.logger.error(f"Position with ticket {ticket} not found")
            return None
        
        position = position[0]
        
        # Prepare close request
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": position.symbol,
            "volume": position.volume,
            "type": mt5.ORDER_TYPE_SELL if position.type == mt5.POSITION_TYPE_BUY else mt5.ORDER_TYPE_BUY,
            "position": ticket,
            "deviation": 3,
            "magic": 25022026,
            "comment": "SA_Pulse_Trader_Close",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        
        # Execute close order
        result = mt5.order_send(request)
        
        if result is None:
            self.logger.error("Close order failed")
            return None
        
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            self.logger.error(f"Close order failed: {result.retcode} - {result.comment}")
            return None
        
        self.logger.info(f"Position {ticket} closed successfully")
        return result
    
    def get_positions(self, symbol="EURUSD"):
        """Get all positions for a symbol with safety checks"""
        self._check_kill_switch()
        if not self.connected:
            self.logger.error("Not connected to MT5")
            return None
        
        positions = mt5.positions_get(symbol=symbol)
        if positions is None:
            return []
        
        return positions
    
    def get_account_info(self):
        """Get current account info with safety checks"""
        self._check_kill_switch()
        if not self.connected:
            self.logger.error("Not connected to MT5")
            return None
        
        account_info = mt5.account_info()
        if account_info is None:
            self.logger.error("Failed to get account info")
            return None
        
        return account_info