"""
trading_bot.bot — Binance Futures Testnet trading bot core package.

Public surface:
  BinanceFuturesClient  — low-level signed REST client
  BinanceAPIError       — exception for API-level failures
  place_order           — high-level order placement with validation
  OrderResult           — normalised order response dataclass
  setup_logging         — configure file + console logging
  get_logger            — obtain a child logger
"""

from .client import BinanceFuturesClient, BinanceAPIError  # noqa: F401
from .orders import place_order, OrderResult               # noqa: F401
from .logging_config import setup_logging, get_logger      # noqa: F401
