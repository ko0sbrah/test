import yaml
import os
import sqlite3
from datetime import datetime, timedelta
import logging


class RiskManager:
    """
    Manages all risk controls for the trading system:
    - Position sizing (1% of account equity)
    - Daily trade limit (max 1 trade per 24h)
    - Stop loss enforcement (-8 pips)
    - Leverage enforcement (hardcoded 1:1)
    """
    
    def __init__(self, config_path='config.yaml'):
        """Initialize risk manager with configuration"""
        self.config_path = config_path
        self.load_config()
        
        # Configure logging
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
        
        # Initialize database for tracking trades
        self.init_db()
    
    def load_config(self):
        """Load configuration from YAML file"""
        if not os.path.exists(self.config_path):
            raise FileNotFoundError(f"Config file {self.config_path} not found")
        
        with open(self.config_path, 'r') as f:
            self.config = yaml.safe_load(f)
        
        self.account_equity = self.config.get('account_equity', 1000.0)
        self.account_type = self.config.get('account_type', 'demo')
    
    def init_db(self):
        """Initialize SQLite database for trade tracking"""
        self.conn = sqlite3.connect('trades.db', check_same_thread=False)
        cursor = self.conn.cursor()
        
        # Create trades table if it doesn't exist
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp DATETIME,
                symbol TEXT,
                direction TEXT,
                entry_price REAL,
                exit_price REAL,
                pips REAL,
                pnl REAL,
                status TEXT
            )
        ''')
        
        self.conn.commit()
    
    def calculate_position_size(self, stop_loss_pips=8):
        """
        Calculate position size to risk exactly 1% of account equity
        Formula: lots = (account_equity * 0.01) / (stop_loss_pips * 10)
        For EUR/USD micro lots (assuming $1 per pip per micro lot)
        """
        risk_amount = self.account_equity * 0.01  # 1% of account equity
        position_size = risk_amount / (stop_loss_pips * 10)  # Assuming $1 per pip per micro lot
        
        # Round to nearest valid lot size (micro lot = 0.01 minimum)
        position_size = round(position_size, 2)
        
        # Ensure minimum position size
        if position_size < 0.01:
            position_size = 0.01
            
        self.logger.info(f"Calculated position size: {position_size} lots for 1% risk")
        return position_size
    
    def check_daily_trade_limit(self):
        """
        Check if a trade has been placed in the last 24 hours
        Returns True if allowed to trade, False otherwise
        """
        cursor = self.conn.cursor()
        
        # Check for any trades in the last 24 hours
        since_24h = datetime.now() - timedelta(hours=24)
        cursor.execute(
            "SELECT COUNT(*) FROM trades WHERE timestamp > ? AND status = 'OPEN'",
            (since_24h.strftime('%Y-%m-%d %H:%M:%S'),)
        )
        
        active_trades_count = cursor.fetchone()[0]
        
        if active_trades_count > 0:
            self.logger.warning("Daily trade limit reached - already have active trade in last 24h")
            return False
        
        # Also check for any recently closed trades within 24h
        cursor.execute(
            "SELECT COUNT(*) FROM trades WHERE timestamp > ? AND status = 'CLOSED'",
            (since_24h.strftime('%Y-%m-%d %H:%M:%S'),)
        )
        
        recent_closed_trades = cursor.fetchone()[0]
        
        if recent_closed_trades > 0:
            self.logger.warning("Daily trade limit reached - had trade in last 24h")
            return False
        
        return True
    
    def enforce_leverage_limit(self, leverage_requested):
        """
        Enforce hardcoded 1:1 leverage limit
        Returns 1.0 regardless of requested leverage
        """
        if leverage_requested != 1.0:
            self.logger.warning(f"Leverage request of {leverage_requested}:1 changed to 1:1 as required")
        return 1.0
    
    def validate_stop_loss(self, entry_price, exit_price, direction, max_loss_pips=8):
        """
        Validate that stop loss is within acceptable limits
        Returns True if within limits, False otherwise
        """
        if direction.upper() == 'BUY':
            pips_lost = (entry_price - exit_price) * 10000  # Convert to pips for EUR/USD
        elif direction.upper() == 'SELL':
            pips_lost = (exit_price - entry_price) * 10000  # Convert to pips for EUR/USD
        else:
            self.logger.error(f"Invalid direction: {direction}")
            return False
        
        if abs(pips_lost) > max_loss_pips:
            self.logger.warning(f"Stop loss exceeded max loss of {max_loss_pips} pips. Loss: {pips_lost:.2f} pips")
            return False
        
        return True
    
    def record_trade(self, symbol, direction, entry_price, exit_price=None, pips=None, pnl=None, status='OPEN'):
        """
        Record trade in database
        """
        cursor = self.conn.cursor()
        
        cursor.execute('''
            INSERT INTO trades (timestamp, symbol, direction, entry_price, exit_price, pips, pnl, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (datetime.now(), symbol, direction, entry_price, exit_price, pips, pnl, status))
        
        self.conn.commit()
        trade_id = cursor.lastrowid
        
        self.logger.info(f"Recorded trade #{trade_id}: {direction} {symbol} at {entry_price}, status: {status}")
        return trade_id
    
    def update_trade(self, trade_id, exit_price, pips, pnl, status='CLOSED'):
        """
        Update existing trade record
        """
        cursor = self.conn.cursor()
        
        cursor.execute('''
            UPDATE trades SET exit_price=?, pips=?, pnl=?, status=? WHERE id=?
        ''', (exit_price, pips, pnl, status, trade_id))
        
        self.conn.commit()
        self.logger.info(f"Updated trade #{trade_id}: exit={exit_price}, pips={pips}, pnl={pnl}, status={status}")
    
    def get_trade_history(self, limit=30):
        """
        Get last N trades for journal
        """
        cursor = self.conn.cursor()
        
        cursor.execute('''
            SELECT timestamp, symbol, direction, entry_price, exit_price, pips, pnl, status
            FROM trades ORDER BY timestamp DESC LIMIT ?
        ''', (limit,))
        
        return cursor.fetchall()
    
    def check_paper_trading_lock(self, days_paper_trading):
        """
        Check if system should remain in paper trading mode
        Returns True if live trading is blocked, False if allowed
        """
        if self.account_type.lower() == 'demo':
            self.logger.info("Account type is demo - live trading disabled")
            return True
        
        if days_paper_trading < 90:
            self.logger.info(f"Paper trading period not completed ({days_paper_trading}/90) - live trading disabled")
            return True
        
        return False
    
    def get_equity_data(self):
        """
        Get equity curve data for monitoring
        """
        cursor = self.conn.cursor()
        
        cursor.execute('''
            SELECT timestamp, pnl FROM trades 
            WHERE status = 'CLOSED' 
            ORDER BY timestamp ASC
        ''')
        
        trades = cursor.fetchall()
        
        # Calculate cumulative equity starting from initial account equity
        equity_values = [self.account_equity]  # Starting equity
        timestamps = [datetime.now().strftime('%Y-%m-%d %H:%M:%S')]  # Starting timestamp
        
        cumulative_equity = self.account_equity
        for trade in trades:
            timestamp, pnl = trade
            if pnl is not None:
                cumulative_equity += pnl
                equity_values.append(cumulative_equity)
                timestamps.append(timestamp)
        
        return timestamps, equity_values
    
    def get_performance_metrics(self):
        """
        Calculate performance metrics: win rate, max drawdown, etc.
        """
        cursor = self.conn.cursor()
        
        cursor.execute('''
            SELECT pnl FROM trades WHERE status = 'CLOSED' AND pnl IS NOT NULL
        ''')
        
        pnl_values = [row[0] for row in cursor.fetchall()]
        
        if not pnl_values:
            return {
                'win_rate': 0.0,
                'total_trades': 0,
                'profitable_trades': 0,
                'total_pnl': 0.0,
                'max_drawdown': 0.0,
                'avg_win': 0.0,
                'avg_loss': 0.0
            }
        
        total_trades = len(pnl_values)
        profitable_trades = sum(1 for pnl in pnl_values if pnl > 0)
        win_rate = (profitable_trades / total_trades) * 100 if total_trades > 0 else 0
        total_pnl = sum(pnl_values)
        
        # Calculate max drawdown
        peak = self.account_equity
        max_drawdown = 0.0
        current_equity = self.account_equity
        
        for pnl in pnl_values:
            current_equity += pnl
            if current_equity > peak:
                peak = current_equity
            drawdown = peak - current_equity
            if drawdown > max_drawdown:
                max_drawdown = drawdown
        
        # Calculate average win and loss
        wins = [pnl for pnl in pnl_values if pnl > 0]
        losses = [pnl for pnl in pnl_values if pnl < 0]
        
        avg_win = sum(wins) / len(wins) if wins else 0.0
        avg_loss = sum(losses) / len(losses) if losses else 0.0
        
        return {
            'win_rate': win_rate,
            'total_trades': total_trades,
            'profitable_trades': profitable_trades,
            'total_pnl': total_pnl,
            'max_drawdown': max_drawdown,
            'avg_win': avg_win,
            'avg_loss': avg_loss
        }