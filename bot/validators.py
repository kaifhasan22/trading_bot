"""
Input validation for order parameters.
All functions raise ValueError with a descriptive message on failure.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Optional

# ── Allowed values ────────────────────────────────────────────────────────────
VALID_SIDES = {"BUY", "SELL"}
VALID_ORDER_TYPES = {"MARKET", "LIMIT", "STOP"}       # STOP = Stop-Limit on Binance Futures
VALID_TIME_IN_FORCE = {"GTC", "IOC", "FOK", "GTX"}


def validate_symbol(symbol: str) -> str:
    """Normalise and validate a trading symbol (e.g. BTCUSDT)."""
    if not symbol or not isinstance(symbol, str):
        raise ValueError("Symbol must be a non-empty string.")
    symbol = symbol.strip().upper()
    if len(symbol) < 4:
        raise ValueError(f"Symbol '{symbol}' looks too short. Expected something like BTCUSDT.")
    return symbol


def validate_side(side: str) -> str:
    """Validate order side — must be BUY or SELL."""
    if not side or not isinstance(side, str):
        raise ValueError("Side must be a non-empty string.")
    side = side.strip().upper()
    if side not in VALID_SIDES:
        raise ValueError(f"Side '{side}' is invalid. Must be one of: {', '.join(sorted(VALID_SIDES))}.")
    return side


def validate_order_type(order_type: str) -> str:
    """Validate order type — MARKET, LIMIT, or STOP."""
    if not order_type or not isinstance(order_type, str):
        raise ValueError("Order type must be a non-empty string.")
    order_type = order_type.strip().upper()
    if order_type not in VALID_ORDER_TYPES:
        raise ValueError(
            f"Order type '{order_type}' is invalid. "
            f"Must be one of: {', '.join(sorted(VALID_ORDER_TYPES))}."
        )
    return order_type


def validate_quantity(quantity: str | float) -> Decimal:
    """Validate and return quantity as a Decimal (must be > 0)."""
    try:
        qty = Decimal(str(quantity)).normalize()
    except InvalidOperation:
        raise ValueError(f"Quantity '{quantity}' is not a valid number.")
    if qty <= 0:
        raise ValueError(f"Quantity must be greater than zero, got {qty}.")
    return qty


def validate_price(price: str | float | None, *, required: bool = False) -> Optional[Decimal]:
    """Validate and return price as a Decimal (must be > 0 when provided)."""
    if price is None or price == "":
        if required:
            raise ValueError("Price is required for LIMIT and STOP orders.")
        return None
    try:
        p = Decimal(str(price)).normalize()
    except InvalidOperation:
        raise ValueError(f"Price '{price}' is not a valid number.")
    if p <= 0:
        raise ValueError(f"Price must be greater than zero, got {p}.")
    return p


def validate_stop_price(stop_price: str | float | None, *, required: bool = False) -> Optional[Decimal]:
    """Validate stop price (used for Stop-Limit orders)."""
    if stop_price is None or stop_price == "":
        if required:
            raise ValueError("Stop price is required for STOP orders.")
        return None
    try:
        sp = Decimal(str(stop_price)).normalize()
    except InvalidOperation:
        raise ValueError(f"Stop price '{stop_price}' is not a valid number.")
    if sp <= 0:
        raise ValueError(f"Stop price must be greater than zero, got {sp}.")
    return sp


def validate_time_in_force(tif: str | None) -> Optional[str]:
    """Validate time-in-force value."""
    if tif is None:
        return None
    tif = tif.strip().upper()
    if tif not in VALID_TIME_IN_FORCE:
        raise ValueError(
            f"Time-in-force '{tif}' is invalid. "
            f"Must be one of: {', '.join(sorted(VALID_TIME_IN_FORCE))}."
        )
    return tif


def validate_order_params(
    symbol: str,
    side: str,
    order_type: str,
    quantity: str | float,
    price: str | float | None = None,
    stop_price: str | float | None = None,
    time_in_force: str | None = None,
) -> dict:
    """
    Run all validations and return a clean, normalised params dict.
    Raises ValueError describing the first validation failure encountered.
    """
    symbol = validate_symbol(symbol)
    side = validate_side(side)
    order_type = validate_order_type(order_type)
    quantity = validate_quantity(quantity)

    is_limit = order_type in {"LIMIT", "STOP"}
    price = validate_price(price, required=is_limit)
    stop_price = validate_stop_price(stop_price, required=(order_type == "STOP"))

    # Default time-in-force for limit-type orders
    if order_type in {"LIMIT", "STOP"}:
        time_in_force = validate_time_in_force(time_in_force or "GTC")
    else:
        time_in_force = None

    return {
        "symbol": symbol,
        "side": side,
        "order_type": order_type,
        "quantity": quantity,
        "price": price,
        "stop_price": stop_price,
        "time_in_force": time_in_force,
    }
