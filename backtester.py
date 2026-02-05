import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import pytz
import matplotlib.pyplot as plt
from mt5_bridge import MT5Bridge


class Backtester:
    """
    Historical backtester for the London Range Fade strategy
    Uses H1 timeframe data for 6 months of EUR/USD
    """
    
    def __init__(self, symbol="EURUSD", lookback_months=6):
        self.symbol = symbol
        self.lookback_months = lookback_months
        self.timezone_sast = pytz.timezone('Africa/Johannesburg')
        self.timezone_utc = pytz.UTC
        
        # Strategy parameters matching live strategy
        self.pip_threshold = 5  # Minimum breakout for signal
        self.stop_loss_pips = 8  # Stop loss in pips
        self.hard_exit_bars = 120  # Exit after 120 hours (since we're using H1 data)
        
        # Trading hours (SAST: 13:00-14:00 = UTC: 11:00-12:00)
        self.trading_start_sast = {'hour': 13, 'minute': 0}
        self.trading_end_sast = {'hour': 14, 'minute': 0}
        
        # Range recording hours (SAST: 13:00-13:30 = UTC: 11:00-11:30)
        self.range_start_sast = {'hour': 13, 'minute': 0}
        self.range_end_sast = {'hour': 13, 'minute': 30}
    
    def get_historical_data(self):
        """
        Get historical H1 data for the lookback period
        """
        # Calculate start date (lookback months ago)
        end_date = datetime.now()
        start_date = end_date - timedelta(days=self.lookback_months * 30)
        
        # Initialize MT5
        if not mt5.initialize():
            print("Failed to initialize MT5 for backtesting")
            return None
        
        # Get hourly data
        rates = mt5.copy_rates_range(
            self.symbol,
            mt5.TIMEFRAME_H1,
            start_date,
            end_date
        )
        
        if rates is None:
            print("Failed to get historical data")
            mt5.shutdown()
            return None
        
        # Convert to DataFrame and localize to UTC
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s', utc=True)
        df = df.sort_values('time').reset_index(drop=True)
        
        # Add SAST time column
        df['time_sast'] = df['time'].dt.tz_convert(self.timezone_sast)
        df['hour_sast'] = df['time_sast'].dt.hour
        df['date_sast'] = df['time_sast'].dt.date
        
        mt5.shutdown()
        return df
    
    def simulate_strategy(self, data):
        """
        Run the London Range Fade strategy on historical data
        """
        # Initialize tracking variables
        positions = []  # List of active positions
        trade_log = []  # Complete trade history
        
        # Process each day separately
        unique_dates = data['date_sast'].unique()
        
        for date in unique_dates:
            day_data = data[data['date_sast'] == date].copy()
            
            # Skip if not enough data for the day
            if len(day_data) < 24:  # Less than 24 hours, skip
                continue
            
            # Identify range recording period (first 30 minutes of trading session)
            # Find the index range for the range recording period (13:00-13:30 SAST)
            range_indices = []
            for idx, row in day_data.iterrows():
                if row['hour_sast'] == 13:  # All of 13:00 hour is included in range
                    range_indices.append(idx)
            
            # Calculate range boundaries from the range recording period
            if len(range_indices) >= 1:  # At least one bar in range period
                range_data = day_data.loc[range_indices]
                range_high = range_data['high'].max()
                range_low = range_data['low'].min()
            else:
                # If no data in range period, skip this day
                continue
            
            # Look for signals during trading hours (13:00-14:00 SAST)
            trading_hours_indices = []
            for idx, row in day_data.iterrows():
                if row['hour_sast'] == 13:  # 13:00-13:59 SAST
                    trading_hours_indices.append(idx)
            
            # Process each bar during trading hours
            for idx in trading_hours_indices:
                current_bar = day_data.loc[idx]
                current_price = current_bar['close']  # Using close price for simplicity
                
                # Calculate pip differences
                high_diff_pips = (current_price - range_high) * 10000
                low_diff_pips = (range_low - current_price) * 10000
                
                # Check for signals only if no active position
                signal = None
                if len(positions) == 0:  # No active positions
                    if low_diff_pips > self.pip_threshold:
                        signal = 'BUY'
                    elif high_diff_pips > self.pip_threshold:
                        signal = 'SELL'
                
                # Enter trade if signal exists
                if signal:
                    entry_price = current_bar['close']
                    
                    # Calculate stop loss
                    if signal == 'BUY':
                        stop_loss = entry_price - (self.stop_loss_pips / 10000)
                    else:  # SELL
                        stop_loss = entry_price + (self.stop_loss_pips / 10000)
                    
                    # Create position
                    position = {
                        'entry_time': current_bar['time'],
                        'entry_price': entry_price,
                        'direction': signal,
                        'stop_loss': stop_loss,
                        'exit_reason': None,
                        'exit_price': None,
                        'exit_time': None,
                        'bars_held': 0,
                        'idx': idx
                    }
                    
                    positions.append(position)
            
            # Update all active positions for this day
            remaining_positions = []
            for pos in positions:
                # Update bars held
                pos['bars_held'] += len(day_data)
                
                # Check stop loss for each bar in the day
                exit_occurred = False
                for _, bar in day_data.iterrows():
                    if pos['direction'] == 'BUY':
                        # For BUY, check if low hits stop loss
                        if bar['low'] <= pos['stop_loss']:
                            pos['exit_price'] = pos['stop_loss']
                            pos['exit_time'] = bar['time']
                            pos['exit_reason'] = 'STOP_LOSS'
                            exit_occurred = True
                            break
                    else:  # SELL
                        # For SELL, check if high hits stop loss
                        if bar['high'] >= pos['stop_loss']:
                            pos['exit_price'] = pos['stop_loss']
                            pos['exit_time'] = bar['time']
                            pos['exit_reason'] = 'STOP_LOSS'
                            exit_occurred = True
                            break
                
                # Check hard exit (after 120 bars/hours)
                if not exit_occurred and pos['bars_held'] >= self.hard_exit_bars:
                    pos['exit_price'] = day_data.iloc[-1]['close']  # Exit at last bar close
                    pos['exit_time'] = day_data.iloc[-1]['time']
                    pos['exit_reason'] = 'HARD_EXIT'
                    exit_occurred = True
                
                if not exit_occurred:
                    # Position still active, keep it
                    remaining_positions.append(pos)
                else:
                    # Position closed, add to trade log
                    trade_log.append(pos)
            
            positions = remaining_positions
        
        return trade_log
    
    def calculate_metrics(self, trade_log):
        """
        Calculate performance metrics from trade log
        """
        if not trade_log:
            return {
                'total_trades': 0,
                'winning_trades': 0,
                'win_rate': 0.0,
                'total_pnl': 0.0,
                'avg_win': 0.0,
                'avg_loss': 0.0,
                'max_drawdown': 0.0,
                'profit_factor': 0.0
            }
        
        # Calculate PnL for each trade
        for trade in trade_log:
            if trade['direction'] == 'BUY':
                trade['pnl_pips'] = (trade['exit_price'] - trade['entry_price']) * 10000
            else:  # SELL
                trade['pnl_pips'] = (trade['entry_price'] - trade['exit_price']) * 10000
            
            # Convert pips to dollar value (assuming $10 per pip for standard lot)
            # For micro lot (0.01), it would be $0.1 per pip
            trade['pnl_usd'] = trade['pnl_pips'] * 0.1  # Adjust based on lot size
        
        # Convert to DataFrame for easier calculations
        df_trades = pd.DataFrame(trade_log)
        
        # Calculate basic metrics
        total_trades = len(df_trades)
        winning_trades = len(df_trades[df_trades['pnl_usd'] > 0])
        win_rate = (winning_trades / total_trades) * 100 if total_trades > 0 else 0
        total_pnl = df_trades['pnl_usd'].sum()
        
        # Calculate average win/loss
        wins = df_trades[df_trades['pnl_usd'] > 0]['pnl_usd']
        losses = df_trades[df_trades['pnl_usd'] < 0]['pnl_usd']
        
        avg_win = wins.mean() if len(wins) > 0 else 0
        avg_loss = losses.mean() if len(losses) > 0 else 0
        
        # Calculate max drawdown
        cumulative_pnl = df_trades['pnl_usd'].cumsum()
        running_max = cumulative_pnl.expanding().max()
        drawdown = cumulative_pnl - running_max
        max_drawdown = abs(drawdown.min()) if not drawdown.empty else 0
        
        # Calculate profit factor
        total_won = wins.sum() if len(wins) > 0 else 0
        total_lost = abs(losses.sum()) if len(losses) > 0 else 0
        profit_factor = total_won / total_lost if total_lost != 0 else float('inf')
        
        return {
            'total_trades': total_trades,
            'winning_trades': winning_trades,
            'win_rate': win_rate,
            'total_pnl': total_pnl,
            'avg_win': avg_win,
            'avg_loss': avg_loss,
            'max_drawdown': max_drawdown,
            'profit_factor': profit_factor
        }
    
    def plot_results(self, data, trade_log):
        """
        Plot the backtest results
        """
        if not trade_log:
            print("No trades to plot")
            return
        
        # Convert trade log to DataFrame
        df_trades = pd.DataFrame(trade_log)
        
        # Create plots
        fig, axes = plt.subplots(2, 1, figsize=(15, 10))
        
        # Plot 1: Price chart with trade entries/exits
        # For this simplified version, we'll just show a basic representation
        sample_data = data.head(500)  # Take first 500 bars for clearer visualization
        
        axes[0].plot(sample_data.index, sample_data['close'], label='Price', color='blue', alpha=0.7)
        
        # Plot entry points
        for _, trade in df_trades.head(20).iterrows():  # Plot first 20 trades for clarity
            entry_idx = sample_data[sample_data['time'] <= trade['entry_time']].index[-1] if len(sample_data[sample_data['time'] <= trade['entry_time']]) > 0 else None
            if entry_idx is not None and entry_idx in sample_data.index:
                idx_position = sample_data.index.get_loc(entry_idx)
                if trade['direction'] == 'BUY':
                    axes[0].scatter(idx_position, sample_data.iloc[idx_position]['close'], 
                                   color='green', s=100, marker='^', zorder=5, label='Buy' if idx_position == sample_data.index[0] else "")
                else:
                    axes[0].scatter(idx_position, sample_data.iloc[idx_position]['close'], 
                                   color='red', s=100, marker='v', zorder=5, label='Sell' if idx_position == sample_data.index[0] else "")
        
        axes[0].set_title('Backtest Results - Price Action with Trade Entries')
        axes[0].set_ylabel('Price')
        axes[0].legend()
        axes[0].grid(True, alpha=0.3)
        
        # Plot 2: Cumulative PnL
        cumulative_pnl = df_trades['pnl_usd'].cumsum()
        axes[1].plot(cumulative_pnl.values, label='Cumulative PnL', color='purple')
        axes[1].set_title('Cumulative Profit/Loss Over Time')
        axes[1].set_xlabel('Trade Number')
        axes[1].set_ylabel('Cumulative PnL ($)')
        axes[1].grid(True, alpha=0.3)
        axes[1].axhline(y=0, color='black', linestyle='--', alpha=0.5)
        
        plt.tight_layout()
        plt.show()
    
    def run_backtest(self):
        """
        Run the complete backtest
        """
        print("Starting backtest for London Range Fade strategy...")
        print(f"Symbol: {self.symbol}")
        print(f"Lookback period: {self.lookback_months} months")
        print("-" * 50)
        
        # Get historical data
        print("Fetching historical data...")
        data = self.get_historical_data()
        
        if data is None or len(data) == 0:
            print("No data available for backtesting")
            return None
        
        print(f"Retrieved {len(data)} hourly bars")
        
        # Run strategy simulation
        print("Running strategy simulation...")
        trade_log = self.simulate_strategy(data)
        
        # Calculate metrics
        print("Calculating performance metrics...")
        metrics = self.calculate_metrics(trade_log)
        
        # Print results
        print("\n" + "="*50)
        print("BACKTEST RESULTS")
        print("="*50)
        print(f"Total Trades: {metrics['total_trades']}")
        print(f"Winning Trades: {metrics['winning_trades']}")
        print(f"Win Rate: {metrics['win_rate']:.2f}%")
        print(f"Total P&L: ${metrics['total_pnl']:.2f}")
        print(f"Average Win: ${metrics['avg_win']:.2f}")
        print(f"Average Loss: ${metrics['avg_loss']:.2f}")
        print(f"Max Drawdown: ${metrics['max_drawdown']:.2f}")
        print(f"Profit Factor: {metrics['profit_factor']:.2f}")
        
        if metrics['total_trades'] > 0:
            print(f"Trades per month: {metrics['total_trades']/self.lookback_months:.1f}")
        
        print("\nTrade Log (First 10):")
        print("-" * 50)
        for i, trade in enumerate(trade_log[:10]):
            direction = trade['direction']
            entry = trade['entry_price']
            exit_price = trade['exit_price']
            pnl = trade['pnl_usd']
            reason = trade['exit_reason']
            print(f"{i+1}. {direction} @ {entry:.5f} -> {exit_price:.5f} | P&L: ${pnl:.2f} | {reason}")
        
        # Plot results
        try:
            self.plot_results(data, trade_log)
        except ImportError:
            print("\nMatplotlib not available, skipping plot generation.")
        
        return metrics, trade_log


if __name__ == "__main__":
    backtester = Backtester()
    results = backtester.run_backtest()