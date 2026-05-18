"""
Input validation for order parameters.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Optional

VALID_SIDES = {"BUY", "SELL"}
VALID_ORDER_TYPES = {"MARKET", "LIMIT", "STOP_MARKET"}


def validate_symbol(symbol: str) -> str:
    """Normalize and validate a trading symbol."""
    if not symbol:
        raise ValueError("Symbol cannot be empty.")
    
    symbol = symbol.strip().upper()
    if not symbol.isalnum():
        raise ValueError("Symbol can only contain letters and digits.")
    return symbol


def validate_side(side: str) -> str:
    side = side.strip().upper()
    if side not in VALID_SIDES:
        raise ValueError(
            f"Invalid side '{side}'. Must be one of: {', '.join(sorted(VALID_SIDES))}."
        )
    return side


def validate_order_type(order_type: str) -> str:
    order_type = order_type.strip().upper()
    if order_type not in VALID_ORDER_TYPES:
        raise ValueError(
            f"Invalid order type '{order_type}'. "
            f"Must be one of: {', '.join(sorted(VALID_ORDER_TYPES))}."
        )
    return order_type


def validate_quantity(quantity: str | float) -> Decimal:
    """Validate order quantity is a positive number."""
    try:
        qty = Decimal(str(quantity))
    except InvalidOperation:
        raise ValueError(f"Quantity '{quantity}' is not a valid number.")

    if qty <= 0:
        raise ValueError(f"Quantity must be greater than 0, got {qty}.")

    return qty


def validate_price(price: str | float | None, order_type: str) -> Optional[Decimal]:
    order_type = order_type.strip().upper()

    if order_type in ("MARKET", "STOP_MARKET"):
        return None

    # LIMIT requires price
    if price is None or str(price).strip() == "":
        raise ValueError(
            f"Price is required for {order_type} orders. "
            "Provide it with --price."
        )

    try:
        p = Decimal(str(price))
    except InvalidOperation:
        raise ValueError(f"Price '{price}' is not a valid number.")

    if p <= 0:
        raise ValueError(f"Price must be greater than 0, got {p}.")

    return p


def validate_stop_price(stop_price: str | float | None, order_type: str) -> Optional[Decimal]:
    order_type = order_type.strip().upper()

    if order_type != "STOP_MARKET":
        return None

    if stop_price is None or str(stop_price).strip() == "":
        raise ValueError(
            "stopPrice is required for STOP_MARKET orders. "
            "Provide it with --stop-price."
        )

    try:
        sp = Decimal(str(stop_price))
    except InvalidOperation:
        raise ValueError(f"Stop price '{stop_price}' is not a valid number.")

    if sp <= 0:
        raise ValueError(f"Stop price must be greater than 0, got {sp}.")

    return sp
