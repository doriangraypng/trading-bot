#!/usr/bin/env python3
"""
cli.py — Command-line interface for the Binance Futures Testnet trading bot.

Usage examples:
  # Market BUY
  python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001

  # Limit SELL
  python cli.py --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.01 --price 3000

  # Stop-Market BUY (bonus order type)
  python cli.py --symbol BTCUSDT --side BUY --type STOP_MARKET --quantity 0.001 --stop-price 95000

Credentials are read from environment variables:
  BINANCE_API_KEY
  BINANCE_API_SECRET

Or passed directly via --api-key / --api-secret flags.
"""

from __future__ import annotations

import argparse
import os
import sys
import textwrap
from decimal import Decimal
from typing import Optional

from bot import (
    BinanceFuturesClient,
    BinanceAPIError,
    place_order,
    setup_logging,
)
from bot.validators import (
    validate_symbol, validate_side, validate_order_type,
    validate_quantity, validate_price, validate_stop_price,
)

_RESET = "\033[0m"
_GREEN = "\033[32m"
_RED = "\033[31m"
_BOLD = "\033[1m"
_YELLOW = "\033[33m"

def _c(text: str, colour: str) -> str:
    """Wrap *text* in an ANSI colour escape if stdout is a TTY."""
    if sys.stdout.isatty():
        return f"{colour}{text}{_RESET}"
    return text

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trading_bot",
        description=textwrap.dedent(
            """\
            Binance Futures Testnet (USDT-M) - Order Placement CLI
            Place MARKET, LIMIT, or STOP_MARKET orders from the command line.
            Credentials can be supplied via environment variables
            BINANCE_API_KEY / BINANCE_API_SECRET or via flags below.
            """
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent(
            """\
            Examples:
              # Market BUY 0.001 BTC
              python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001

              # Limit SELL 0.01 ETH at $3,000
              python cli.py --symbol ETHUSDT --side SELL --type LIMIT \\
                            --quantity 0.01 --price 3000

              # Stop-Market BUY triggered at $95,000
              python cli.py --symbol BTCUSDT --side BUY --type STOP_MARKET \\
                            --quantity 0.001 --stop-price 95000
            """
        ),
    )

    creds = parser.add_argument_group("credentials (or set env vars)")
    creds.add_argument(
        "--api-key",
        metavar="KEY",
        default=os.environ.get("BINANCE_API_KEY", ""),
        help="Binance testnet API key (default: $BINANCE_API_KEY)",
    )
    creds.add_argument(
        "--api-secret",
        metavar="SECRET",
        default=os.environ.get("BINANCE_API_SECRET", ""),
        help="Binance testnet API secret (default: $BINANCE_API_SECRET)",
    )

    order = parser.add_argument_group("order parameters")
    order.add_argument(
        "--symbol", "-s",
        required=True,
        metavar="SYMBOL",
        help="Trading symbol, e.g. BTCUSDT",
    )
    order.add_argument(
        "--side",
        required=True,
        metavar="SIDE",
        help="Order side: BUY or SELL",
    )
    order.add_argument(
        "--type", "-t",
        dest="order_type",
        required=True,
        metavar="TYPE",
        help="Order type: MARKET | LIMIT | STOP_MARKET",
    )
    order.add_argument(
        "--quantity", "-q",
        required=True,
        metavar="QTY",
        help="Order quantity in base asset (e.g. 0.001 for BTC)",
    )
    order.add_argument(
        "--price", "-p",
        default=None,
        metavar="PRICE",
        help="Limit price — required for LIMIT orders",
    )
    order.add_argument(
        "--stop-price",
        default=None,
        metavar="STOP_PRICE",
        help="Stop trigger price — required for STOP_MARKET orders",
    )
    order.add_argument(
        "--time-in-force",
        default="GTC",
        choices=["GTC", "IOC", "FOK"],
        metavar="TIF",
        help="Time-in-force for LIMIT orders: GTC | IOC | FOK (default: GTC)",
    )

    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        metavar="LEVEL",
        help="Minimum log level written to the log file (default: INFO)",
    )
    parser.add_argument(
        "--log-format",
        default="text",
        choices=["text", "json"],
        help="Log output format: text or json (default: text)",
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Prompt for confirmation before placing large orders.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate inputs and print the request summary, but do NOT hit the API.",
    )

    return parser


def print_request_summary(args: argparse.Namespace) -> None:
    print(f"\n{_c('=== Order Request Summary ===', _BOLD)}")
    print(f"  Symbol        : {_c(args.symbol.upper(), _BOLD)}")
    print(f"  Side          : {_c(args.side.upper(), _YELLOW)}")
    print(f"  Type          : {args.order_type.upper()}")
    print(f"  Quantity      : {args.quantity}")
    if args.order_type.upper() == "LIMIT":
        print(f"  Limit Price   : {args.price}")
        print(f"  Time In Force : {args.time_in_force}")
    if args.order_type.upper() == "STOP_MARKET":
        print(f"  Stop Price    : {args.stop_price}")
    if args.dry_run:
        print(f"\n{_c('[DRY RUN] Request would be sent - no actual order placed.', _YELLOW)}")
    print()


def print_order_result(result) -> None:
    print(f"\n{_c('=== Order Response ===', _BOLD)}")
    for line in result.summary_lines():
        print(line)
    print()


def print_success(order_id: int) -> None:
    print(_c(f"SUCCESS: Order placed successfully (orderId: {order_id})", _GREEN))
    print()

def print_failure(message: str) -> None:
    print(_c(f"ERROR: Order failed - {message}", _RED))
    print()


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    logger = setup_logging(args.log_level, args.log_format)
    
    safe_args = {k: "***" if "secret" in k or "key" in k else v 
                 for k, v in vars(args).items()}
    logger.debug("Starting order placement with args: %s", safe_args)

    print_request_summary(args)

    if args.dry_run:
        try:
            validate_symbol(args.symbol)
            validate_side(args.side)
            validate_order_type(args.order_type)
            validate_quantity(args.quantity)
            validate_price(args.price, args.order_type)
            validate_stop_price(args.stop_price, args.order_type)
            print(_c("SUCCESS: Dry-run validation passed.", _GREEN))
        except ValueError as exc:
            print_failure(str(exc))
            logger.error("Dry-run validation failed: %s", exc)
            return 1
        return 0

    if not args.api_key or not args.api_secret:
        parser.error(
            "API credentials are required. Set BINANCE_API_KEY and "
            "BINANCE_API_SECRET environment variables, or use --api-key / --api-secret."
        )
        return 1

    try:
        client = BinanceFuturesClient(
            api_key=args.api_key,
            api_secret=args.api_secret,
        )
    except ValueError as exc:
        print_failure(str(exc))
        logger.error("Client init failed: %s", exc)
        return 1

    if args.confirm:
        notional = Decimal(0)
        try:
            qty_val = Decimal(args.quantity)
            if args.price:
                notional = Decimal(args.price) * qty_val
            elif args.stop_price and str(args.order_type).upper() == "STOP_MARKET":
                notional = Decimal(args.stop_price) * qty_val
                
            if notional > 1000:
                response = input(f"Order notional is ${notional:.2f}. Type 'yes' to confirm: ")
                if response.strip().lower() != "yes":
                    sys.exit("Order cancelled.")
            elif notional == 0 and str(args.order_type).upper() == "MARKET":
                response = input(f"MARKET order notional is unknown. Type 'yes' to confirm {args.quantity} {args.symbol}: ")
                if response.strip().lower() != "yes":
                    sys.exit("Order cancelled.")
        except Exception:
            pass

    try:
        result = place_order(
            client=client,
            symbol=args.symbol,
            side=args.side,
            order_type=args.order_type,
            quantity=args.quantity,
            price=args.price,
            stop_price=args.stop_price,
            time_in_force=args.time_in_force,
        )
    except ValueError as exc:
        print_failure(str(exc))
        logger.error("Validation error: %s", exc)
        return 1
    except BinanceAPIError as exc:
        print_failure(str(exc))
        logger.error("Binance API error: %s", exc)
        return 1
    except Exception as exc:
        print_failure(f"Unexpected error: {exc}")
        logger.exception("Unexpected error during order placement")
        return 1

    print_order_result(result)
    print_success(result.order_id)
    logger.debug("CLI completed successfully, orderId: %s", result.order_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
