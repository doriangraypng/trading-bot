"""
Order placement logic for Binance Futures Testnet.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, Optional

from .client import BinanceFuturesClient, BinanceAPIError
from .logging_config import get_logger
from .validators import (
    validate_symbol,
    validate_side,
    validate_order_type,
    validate_quantity,
    validate_price,
    validate_stop_price,
)

logger = get_logger("orders")


# ── Result dataclass ─────────────────────────────────────────────────────────


@dataclass
class OrderResult:
    """Normalised representation of a completed order response."""

    order_id: int
    symbol: str
    side: str
    order_type: str
    status: str
    orig_qty: str
    executed_qty: str
    avg_price: str
    price: str                    # limit price (0 for MARKET)
    time_in_force: str
    raw: Dict[str, Any] = field(repr=False)

    @classmethod
    def from_api_response(cls, data: Dict[str, Any]) -> "OrderResult":
        return cls(
            order_id=data.get("orderId", 0),
            symbol=data.get("symbol", ""),
            side=data.get("side", ""),
            order_type=data.get("type", ""),
            status=data.get("status", ""),
            orig_qty=data.get("origQty", "0"),
            executed_qty=data.get("executedQty", "0"),
            avg_price=data.get("avgPrice", "0"),
            price=data.get("price", "0"),
            time_in_force=data.get("timeInForce", ""),
            raw=data,
        )

    def summary_lines(self) -> list[str]:
        """Return a list of human-readable summary lines for CLI output."""
        lines = [
            f"  Order ID      : {self.order_id}",
            f"  Symbol        : {self.symbol}",
            f"  Side          : {self.side}",
            f"  Type          : {self.order_type}",
            f"  Status        : {self.status}",
            f"  Orig Qty      : {self.orig_qty}",
            f"  Executed Qty  : {self.executed_qty}",
            f"  Avg Price     : {self.avg_price}",
        ]
        if self.order_type in ("LIMIT", "STOP_MARKET"):
            lines.append(f"  Limit Price   : {self.price}")
        if self.time_in_force:
            lines.append(f"  Time In Force : {self.time_in_force}")
        return lines


def snap_to_step(value: Decimal, step_size: Decimal) -> Decimal:
    return (value // step_size) * step_size


def place_order(
    client: BinanceFuturesClient,
    symbol: str,
    side: str,
    order_type: str,
    quantity: str | float,
    price: Optional[str | float] = None,
    stop_price: Optional[str | float] = None,
    time_in_force: str = "GTC",
) -> OrderResult:
    symbol = validate_symbol(symbol)
    side = validate_side(side)
    order_type = validate_order_type(order_type)
    qty = validate_quantity(quantity)
    validated_price = validate_price(price, order_type)
    validated_stop = validate_stop_price(stop_price, order_type)

    try:
        exchange_info = client.get_exchange_info()
        symbol_info = next((s for s in exchange_info.get("symbols", []) if s["symbol"] == symbol), None)
        if symbol_info:
            filters = {f["filterType"]: f for f in symbol_info.get("filters", [])}
            
            # LOT_SIZE filter
            lot_size = filters.get("LOT_SIZE")
            if lot_size:
                step_size = Decimal(lot_size["stepSize"])
                min_qty = Decimal(lot_size["minQty"])
                max_qty = Decimal(lot_size["maxQty"])
                if qty < min_qty or qty > max_qty:
                    raise ValueError(f"Quantity {qty} is outside allowed range [{min_qty}, {max_qty}]")
                adjusted_qty = snap_to_step(qty, step_size)
                if adjusted_qty <= 0:
                    raise ValueError(f"Quantity {qty} rounds to {adjusted_qty} (below minimum) based on stepSize {step_size}")
                if adjusted_qty != qty:
                    logger.info("Adjusted quantity from %s to %s to match stepSize %s", qty, adjusted_qty, step_size)
                    qty = adjusted_qty

            # PRICE_FILTER filter
            price_filter = filters.get("PRICE_FILTER")
            if price_filter:
                tick_size = Decimal(price_filter["tickSize"])
                if validated_price:
                    adjusted_price = snap_to_step(validated_price, tick_size)
                    if adjusted_price <= 0:
                        raise ValueError(f"Price {validated_price} rounds to {adjusted_price} (below minimum) based on tickSize {tick_size}")
                    if adjusted_price != validated_price:
                        logger.info("Adjusted limit price from %s to %s to match tickSize %s", validated_price, adjusted_price, tick_size)
                        validated_price = adjusted_price
                if validated_stop:
                    adjusted_stop = snap_to_step(validated_stop, tick_size)
                    if adjusted_stop <= 0:
                        raise ValueError(f"Stop price {validated_stop} rounds to {adjusted_stop} (below minimum) based on tickSize {tick_size}")
                    if adjusted_stop != validated_stop:
                        logger.info("Adjusted stop price from %s to %s to match tickSize %s", validated_stop, adjusted_stop, tick_size)
                        validated_stop = adjusted_stop
            
            # MIN_NOTIONAL filter
            min_notional_filter = filters.get("MIN_NOTIONAL")
            if min_notional_filter:
                min_notional = Decimal(min_notional_filter["notional"])
                notional = Decimal(0)
                if validated_price:
                    notional = validated_price * qty
                elif validated_stop and order_type == "STOP_MARKET":
                    notional = validated_stop * qty
                
                if notional > 0 and notional < min_notional:
                    raise ValueError(f"Order notional ({notional}) is below MIN_NOTIONAL ({min_notional})")
    except Exception as exc:
        if isinstance(exc, ValueError):
            raise
        logger.warning("Could not apply exchange filters: %s", exc)

    logger.info(
        "Order request — symbol=%s side=%s type=%s qty=%s price=%s stopPrice=%s",
        symbol, side, order_type, qty, validated_price, validated_stop,
    )

    new_client_order_id = f"cli_{int(time.time())}_{uuid.uuid4().hex[:8]}"
    params: Dict[str, Any] = {
        "symbol": symbol,
        "side": side,
        "type": order_type,
        "quantity": str(qty),
        "newClientOrderId": new_client_order_id,
    }

    if order_type == "LIMIT":
        params["price"] = str(validated_price)
        params["timeInForce"] = time_in_force.upper()

    elif order_type == "STOP_MARKET":
        params["stopPrice"] = str(validated_stop)

    elif order_type == "MARKET" and price is not None and str(price).strip() != "":
        logger.warning(
            "Price '%s' supplied for MARKET order — it will be ignored.", price
        )

    logger.debug("Order params (pre-sign): %s", json.dumps(params, default=str))

    try:
        response = client.place_order(**params)
    except BinanceAPIError:
        logger.error(
            "Order placement failed — symbol=%s side=%s type=%s qty=%s",
            symbol, side, order_type, qty,
        )
        raise

    logger.debug("Order API response: %s", json.dumps(response, default=str))

    result = OrderResult.from_api_response(response)
    logger.info(
        "Order confirmed — orderId=%s status=%s executedQty=%s avgPrice=%s",
        result.order_id, result.status, result.executed_qty, result.avg_price,
    )
    return result
