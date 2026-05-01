"""
Script to generate realistic sample log files for the deliverable.
Simulates a MARKET order and a LIMIT order using mock responses.
"""

import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from unittest.mock import patch
from bot.client import BinanceFuturesClient
from bot.orders import place_market_order, place_limit_order, place_stop_limit_order
from bot.logging_config import setup_logger

logger = setup_logger("trading_bot.demo")

MARKET_RESP = {
    "orderId": 3221547801,
    "clientOrderId": "x-HNA5I4mN8abc123def456",
    "symbol": "BTCUSDT",
    "status": "FILLED",
    "side": "BUY",
    "type": "MARKET",
    "origQty": "0.001",
    "executedQty": "0.001",
    "avgPrice": "64823.40",
    "price": "0",
    "stopPrice": "0",
    "timeInForce": "GTC",
    "updateTime": 1716998400123,
}

LIMIT_RESP = {
    "orderId": 3221547900,
    "clientOrderId": "x-HNA5I4mNzyx987wvu654",
    "symbol": "ETHUSDT",
    "status": "NEW",
    "side": "SELL",
    "type": "LIMIT",
    "origQty": "0.1",
    "executedQty": "0",
    "avgPrice": "0",
    "price": "3450.00",
    "stopPrice": "0",
    "timeInForce": "GTC",
    "updateTime": 1716998460456,
}

STOP_RESP = {
    "orderId": 3221548001,
    "clientOrderId": "x-HNA5I4mNpqr111stu222",
    "symbol": "BTCUSDT",
    "status": "NEW",
    "side": "SELL",
    "type": "STOP",
    "origQty": "0.001",
    "executedQty": "0",
    "avgPrice": "0",
    "price": "63000.00",
    "stopPrice": "63500.00",
    "timeInForce": "GTC",
    "updateTime": 1716998520789,
}

client = BinanceFuturesClient(api_key="DEMO_KEY", api_secret="DEMO_SECRET")

logger.info("=" * 60)
logger.info("DEMO RUN — Simulated testnet orders")
logger.info("=" * 60)

# MARKET order
logger.info("--- Scenario 1: MARKET BUY order ---")
with patch.object(client, "post", return_value=MARKET_RESP):
    r = place_market_order(client, "BTCUSDT", "BUY", "0.001")
logger.info("Summary: %s", json.dumps(r.to_summary(), indent=2))

# LIMIT order
logger.info("--- Scenario 2: LIMIT SELL order ---")
with patch.object(client, "post", return_value=LIMIT_RESP):
    r2 = place_limit_order(client, "ETHUSDT", "SELL", "0.1", "3450.00")
logger.info("Summary: %s", json.dumps(r2.to_summary(), indent=2))

# STOP-LIMIT order
logger.info("--- Scenario 3: STOP-LIMIT SELL order ---")
with patch.object(client, "post", return_value=STOP_RESP):
    r3 = place_stop_limit_order(client, "BTCUSDT", "SELL", "0.001", "63000", "63500")
logger.info("Summary: %s", json.dumps(r3.to_summary(), indent=2))

# Simulate a validation error
logger.info("--- Scenario 4: Invalid order (validation error) ---")
try:
    place_market_order(client, "BTCUSDT", "BUY", "-99")
except ValueError as e:
    logger.warning("Validation caught: %s", e)

# Simulate an API error
from bot.client import BinanceAPIError
logger.info("--- Scenario 5: Simulated API error ---")
with patch.object(client, "post", side_effect=BinanceAPIError(-1121, "Invalid symbol.", 400)):
    try:
        place_market_order(client, "BADPAIR", "BUY", "0.001")
    except BinanceAPIError as e:
        logger.error("API error caught: code=%s msg=%s", e.code, e.message)

logger.info("=" * 60)
logger.info("DEMO RUN complete — log file written to logs/trading_bot.log")
logger.info("=" * 60)

print("\n✅ Log file generated at: logs/trading_bot.log")
