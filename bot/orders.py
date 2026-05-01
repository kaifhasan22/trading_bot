"""
Order placement logic for Binance USDT-M Futures Testnet.

Supports:
  - MARKET orders
  - LIMIT orders
  - STOP (Stop-Limit) orders  [bonus]
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, Optional

from bot.client import BinanceFuturesClient
from bot.logging_config import setup_logger
from bot.validators import validate_order_params

logger = setup_logger("trading_bot.orders")

ENDPOINT = "/fapi/v1/order"


# ── Order result dataclass (plain dict wrapper for clean access) ───────────────

class OrderResult:
    """Wraps the raw Binance API response with convenient accessors."""

    def __init__(self, raw: Dict[str, Any]) -> None:
        self.raw = raw

    # Core fields
    @property
    def order_id(self) -> int:
        return self.raw.get("orderId", 0)

    @property
    def client_order_id(self) -> str:
        return self.raw.get("clientOrderId", "")

    @property
    def symbol(self) -> str:
        return self.raw.get("symbol", "")

    @property
    def status(self) -> str:
        return self.raw.get("status", "")

    @property
    def side(self) -> str:
        return self.raw.get("side", "")

    @property
    def order_type(self) -> str:
        return self.raw.get("type", "")

    @property
    def orig_qty(self) -> str:
        return self.raw.get("origQty", "0")

    @property
    def executed_qty(self) -> str:
        return self.raw.get("executedQty", "0")

    @property
    def avg_price(self) -> str:
        return self.raw.get("avgPrice", "0")

    @property
    def price(self) -> str:
        return self.raw.get("price", "0")

    @property
    def stop_price(self) -> str:
        return self.raw.get("stopPrice", "0")

    @property
    def time_in_force(self) -> str:
        return self.raw.get("timeInForce", "")

    @property
    def update_time(self) -> int:
        return self.raw.get("updateTime", 0)

    def to_summary(self) -> Dict[str, Any]:
        """Return a clean summary dict for display."""
        return {
            "orderId": self.order_id,
            "clientOrderId": self.client_order_id,
            "symbol": self.symbol,
            "status": self.status,
            "side": self.side,
            "type": self.order_type,
            "origQty": self.orig_qty,
            "executedQty": self.executed_qty,
            "avgPrice": self.avg_price,
            "price": self.price,
            "stopPrice": self.stop_price,
            "timeInForce": self.time_in_force,
        }


# ── Order placement functions ─────────────────────────────────────────────────

def _format_decimal(value: Optional[Decimal]) -> Optional[str]:
    """Convert a Decimal to a plain string without scientific notation."""
    if value is None:
        return None
    return f"{value:f}"


def place_market_order(
    client: BinanceFuturesClient,
    symbol: str,
    side: str,
    quantity: str | float,
) -> OrderResult:
    """
    Place a MARKET order on Binance USDT-M Futures Testnet.

    Parameters
    ----------
    client   : BinanceFuturesClient instance
    symbol   : Trading pair, e.g. "BTCUSDT"
    side     : "BUY" or "SELL"
    quantity : Contract quantity (positive number)
    """
    params = validate_order_params(
        symbol=symbol,
        side=side,
        order_type="MARKET",
        quantity=quantity,
    )

    api_params: Dict[str, Any] = {
        "symbol": params["symbol"],
        "side": params["side"],
        "type": "MARKET",
        "quantity": _format_decimal(params["quantity"]),
    }

    logger.info(
        "Placing MARKET order | symbol=%s side=%s qty=%s",
        params["symbol"],
        params["side"],
        params["quantity"],
    )

    raw = client.post(ENDPOINT, params=api_params)
    result = OrderResult(raw)

    logger.info(
        "MARKET order accepted | orderId=%s status=%s executedQty=%s avgPrice=%s",
        result.order_id,
        result.status,
        result.executed_qty,
        result.avg_price,
    )
    return result


def place_limit_order(
    client: BinanceFuturesClient,
    symbol: str,
    side: str,
    quantity: str | float,
    price: str | float,
    time_in_force: str = "GTC",
) -> OrderResult:
    """
    Place a LIMIT order on Binance USDT-M Futures Testnet.

    Parameters
    ----------
    client         : BinanceFuturesClient instance
    symbol         : Trading pair, e.g. "BTCUSDT"
    side           : "BUY" or "SELL"
    quantity       : Contract quantity
    price          : Limit price
    time_in_force  : GTC | IOC | FOK | GTX  (default GTC)
    """
    params = validate_order_params(
        symbol=symbol,
        side=side,
        order_type="LIMIT",
        quantity=quantity,
        price=price,
        time_in_force=time_in_force,
    )

    api_params: Dict[str, Any] = {
        "symbol": params["symbol"],
        "side": params["side"],
        "type": "LIMIT",
        "quantity": _format_decimal(params["quantity"]),
        "price": _format_decimal(params["price"]),
        "timeInForce": params["time_in_force"],
    }

    logger.info(
        "Placing LIMIT order | symbol=%s side=%s qty=%s price=%s tif=%s",
        params["symbol"],
        params["side"],
        params["quantity"],
        params["price"],
        params["time_in_force"],
    )

    raw = client.post(ENDPOINT, params=api_params)
    result = OrderResult(raw)

    logger.info(
        "LIMIT order accepted | orderId=%s status=%s",
        result.order_id,
        result.status,
    )
    return result


def place_stop_limit_order(
    client: BinanceFuturesClient,
    symbol: str,
    side: str,
    quantity: str | float,
    price: str | float,
    stop_price: str | float,
    time_in_force: str = "GTC",
) -> OrderResult:
    """
    Place a STOP (Stop-Limit) order on Binance USDT-M Futures Testnet.

    The order is queued until `stop_price` is reached, then a limit order
    at `price` is placed.

    Parameters
    ----------
    client         : BinanceFuturesClient instance
    symbol         : Trading pair, e.g. "BTCUSDT"
    side           : "BUY" or "SELL"
    quantity       : Contract quantity
    price          : Limit price (executed when stop triggers)
    stop_price     : Trigger price
    time_in_force  : GTC | IOC | FOK | GTX  (default GTC)
    """
    params = validate_order_params(
        symbol=symbol,
        side=side,
        order_type="STOP",
        quantity=quantity,
        price=price,
        stop_price=stop_price,
        time_in_force=time_in_force,
    )

    api_params: Dict[str, Any] = {
        "symbol": params["symbol"],
        "side": params["side"],
        "type": "STOP",
        "quantity": _format_decimal(params["quantity"]),
        "price": _format_decimal(params["price"]),
        "stopPrice": _format_decimal(params["stop_price"]),
        "timeInForce": params["time_in_force"],
    }

    logger.info(
        "Placing STOP-LIMIT order | symbol=%s side=%s qty=%s stopPrice=%s price=%s tif=%s",
        params["symbol"],
        params["side"],
        params["quantity"],
        params["stop_price"],
        params["price"],
        params["time_in_force"],
    )

    raw = client.post(ENDPOINT, params=api_params)
    result = OrderResult(raw)

    logger.info(
        "STOP-LIMIT order accepted | orderId=%s status=%s stopPrice=%s",
        result.order_id,
        result.status,
        result.stop_price,
    )
    return result


# ── Router ────────────────────────────────────────────────────────────────────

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
    """
    Unified order router — delegates to the appropriate placement function
    based on `order_type`.
    """
    order_type = order_type.strip().upper()

    if order_type == "MARKET":
        return place_market_order(client, symbol, side, quantity)

    if order_type == "LIMIT":
        if price is None:
            raise ValueError("Price is required for LIMIT orders.")
        return place_limit_order(client, symbol, side, quantity, price, time_in_force)

    if order_type == "STOP":
        if price is None or stop_price is None:
            raise ValueError("Both price and stop-price are required for STOP orders.")
        return place_stop_limit_order(
            client, symbol, side, quantity, price, stop_price, time_in_force
        )

    raise ValueError(f"Unsupported order type: {order_type}. Choose MARKET, LIMIT, or STOP.")
