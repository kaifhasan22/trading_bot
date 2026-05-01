"""
Test suite for the Binance Futures Testnet Trading Bot.
Covers validators, client signing, and order logic (with mocked HTTP).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import unittest
from decimal import Decimal
from unittest.mock import MagicMock, patch

from bot.validators import (
    validate_order_params,
    validate_price,
    validate_quantity,
    validate_side,
    validate_stop_price,
    validate_symbol,
    validate_time_in_force,
)
from bot.client import BinanceAPIError, BinanceAuthError, BinanceFuturesClient, BinanceNetworkError
from bot.orders import OrderResult, place_limit_order, place_market_order, place_stop_limit_order


# ── Validator Tests ────────────────────────────────────────────────────────────

class TestValidateSymbol(unittest.TestCase):
    def test_valid_symbol(self):
        self.assertEqual(validate_symbol("btcusdt"), "BTCUSDT")
        self.assertEqual(validate_symbol("  ETHUSDT  "), "ETHUSDT")

    def test_empty_symbol_raises(self):
        with self.assertRaises(ValueError):
            validate_symbol("")

    def test_short_symbol_raises(self):
        with self.assertRaises(ValueError):
            validate_symbol("BT")


class TestValidateSide(unittest.TestCase):
    def test_buy(self):
        self.assertEqual(validate_side("buy"), "BUY")
        self.assertEqual(validate_side("BUY"), "BUY")

    def test_sell(self):
        self.assertEqual(validate_side("SELL"), "SELL")

    def test_invalid_raises(self):
        with self.assertRaises(ValueError):
            validate_side("HOLD")


class TestValidateQuantity(unittest.TestCase):
    def test_valid_qty(self):
        self.assertEqual(validate_quantity("0.001"), Decimal("0.001"))
        self.assertEqual(validate_quantity(1), Decimal("1"))

    def test_zero_raises(self):
        with self.assertRaises(ValueError):
            validate_quantity("0")

    def test_negative_raises(self):
        with self.assertRaises(ValueError):
            validate_quantity("-1")

    def test_non_numeric_raises(self):
        with self.assertRaises(ValueError):
            validate_quantity("abc")


class TestValidatePrice(unittest.TestCase):
    def test_valid_price(self):
        self.assertEqual(validate_price("65000"), Decimal("65000"))

    def test_none_not_required(self):
        self.assertIsNone(validate_price(None))

    def test_none_required_raises(self):
        with self.assertRaises(ValueError):
            validate_price(None, required=True)

    def test_zero_raises(self):
        with self.assertRaises(ValueError):
            validate_price("0")


class TestValidateOrderParams(unittest.TestCase):
    def test_market_order(self):
        result = validate_order_params(
            symbol="BTCUSDT", side="BUY", order_type="MARKET", quantity="0.001"
        )
        self.assertEqual(result["symbol"], "BTCUSDT")
        self.assertEqual(result["side"], "BUY")
        self.assertEqual(result["order_type"], "MARKET")
        self.assertIsNone(result["price"])
        self.assertIsNone(result["time_in_force"])

    def test_limit_order(self):
        result = validate_order_params(
            symbol="ETHUSDT", side="SELL", order_type="LIMIT",
            quantity="1", price="3500",
        )
        self.assertEqual(result["time_in_force"], "GTC")
        self.assertEqual(result["price"], Decimal("3500"))

    def test_limit_missing_price_raises(self):
        with self.assertRaises(ValueError):
            validate_order_params(
                symbol="BTCUSDT", side="BUY", order_type="LIMIT", quantity="0.1"
            )

    def test_stop_order(self):
        result = validate_order_params(
            symbol="BTCUSDT", side="BUY", order_type="STOP",
            quantity="0.001", price="65000", stop_price="64500",
        )
        self.assertEqual(result["stop_price"], Decimal("64500"))

    def test_stop_missing_stop_price_raises(self):
        with self.assertRaises(ValueError):
            validate_order_params(
                symbol="BTCUSDT", side="BUY", order_type="STOP",
                quantity="0.001", price="65000",
            )


# ── Client Tests ───────────────────────────────────────────────────────────────

class TestBinanceFuturesClient(unittest.TestCase):
    def setUp(self):
        self.client = BinanceFuturesClient(api_key="test_key", api_secret="test_secret")

    def test_missing_credentials_raises(self):
        with self.assertRaises(ValueError):
            BinanceFuturesClient(api_key="", api_secret="")

    def test_signature_is_hmac_sha256(self):
        """Verify _sign produces a valid HMAC-SHA256 hex digest."""
        params = {"symbol": "BTCUSDT", "side": "BUY", "timestamp": 1700000000000}
        sig = self.client._sign(params)
        # Reproduce independently
        query_string = "symbol=BTCUSDT&side=BUY&timestamp=1700000000000"
        expected = hmac.new(
            b"test_secret", query_string.encode(), hashlib.sha256
        ).hexdigest()
        self.assertEqual(sig, expected)

    def test_post_handles_api_error(self):
        """Client should raise BinanceAPIError on error body."""
        error_body = {"code": -1121, "msg": "Invalid symbol."}
        mock_response = MagicMock()
        mock_response.ok = False
        mock_response.status_code = 400
        mock_response.json.return_value = error_body
        mock_response.text = json.dumps(error_body)

        with patch.object(self.client._session, "post", return_value=mock_response):
            with self.assertRaises(BinanceAPIError) as ctx:
                self.client.post("/fapi/v1/order", params={"symbol": "BADPAIR"})
            self.assertEqual(ctx.exception.code, -1121)

    def test_get_handles_auth_error(self):
        """Client should raise BinanceAuthError on auth failure codes."""
        error_body = {"code": -2015, "msg": "Invalid API-key, IP, or permissions for action."}
        mock_response = MagicMock()
        mock_response.ok = False
        mock_response.status_code = 401
        mock_response.json.return_value = error_body
        mock_response.text = json.dumps(error_body)

        with patch.object(self.client._session, "get", return_value=mock_response):
            with self.assertRaises(BinanceAuthError):
                self.client.get("/fapi/v2/account", signed=True)


# ── Order Logic Tests ─────────────────────────────────────────────────────────

MARKET_RESPONSE = {
    "orderId": 123456,
    "clientOrderId": "testOrder1",
    "symbol": "BTCUSDT",
    "status": "FILLED",
    "side": "BUY",
    "type": "MARKET",
    "origQty": "0.001",
    "executedQty": "0.001",
    "avgPrice": "64800.50",
    "price": "0",
    "stopPrice": "0",
    "timeInForce": "GTC",
    "updateTime": 1700000000000,
}

LIMIT_RESPONSE = {
    "orderId": 789012,
    "clientOrderId": "testOrder2",
    "symbol": "ETHUSDT",
    "status": "NEW",
    "side": "SELL",
    "type": "LIMIT",
    "origQty": "0.5",
    "executedQty": "0",
    "avgPrice": "0",
    "price": "3500",
    "stopPrice": "0",
    "timeInForce": "GTC",
    "updateTime": 1700000001000,
}

STOP_RESPONSE = {
    "orderId": 345678,
    "clientOrderId": "testOrder3",
    "symbol": "BTCUSDT",
    "status": "NEW",
    "side": "BUY",
    "type": "STOP",
    "origQty": "0.001",
    "executedQty": "0",
    "avgPrice": "0",
    "price": "65000",
    "stopPrice": "64500",
    "timeInForce": "GTC",
    "updateTime": 1700000002000,
}


class TestOrderPlacement(unittest.TestCase):
    def setUp(self):
        self.client = BinanceFuturesClient(api_key="test_key", api_secret="test_secret")

    def _mock_post(self, return_value: dict):
        return patch.object(self.client, "post", return_value=return_value)

    def test_place_market_order(self):
        with self._mock_post(MARKET_RESPONSE) as mock_post:
            result = place_market_order(self.client, "BTCUSDT", "BUY", "0.001")
        self.assertIsInstance(result, OrderResult)
        self.assertEqual(result.order_id, 123456)
        self.assertEqual(result.status, "FILLED")
        self.assertEqual(result.executed_qty, "0.001")
        mock_post.assert_called_once()
        call_kwargs = mock_post.call_args[1]["params"]
        self.assertEqual(call_kwargs["type"], "MARKET")

    def test_place_limit_order(self):
        with self._mock_post(LIMIT_RESPONSE) as mock_post:
            result = place_limit_order(self.client, "ETHUSDT", "SELL", "0.5", "3500")
        self.assertEqual(result.order_id, 789012)
        self.assertEqual(result.status, "NEW")
        call_kwargs = mock_post.call_args[1]["params"]
        self.assertEqual(call_kwargs["type"], "LIMIT")
        self.assertEqual(call_kwargs["price"], "3500")

    def test_place_stop_limit_order(self):
        with self._mock_post(STOP_RESPONSE) as mock_post:
            result = place_stop_limit_order(
                self.client, "BTCUSDT", "BUY", "0.001", "65000", "64500"
            )
        self.assertEqual(result.order_id, 345678)
        call_kwargs = mock_post.call_args[1]["params"]
        self.assertEqual(call_kwargs["type"], "STOP")
        self.assertEqual(call_kwargs["stopPrice"], "64500")

    def test_order_result_summary(self):
        result = OrderResult(MARKET_RESPONSE)
        summary = result.to_summary()
        self.assertIn("orderId", summary)
        self.assertEqual(summary["avgPrice"], "64800.50")

    def test_market_order_validation_error(self):
        """Invalid quantity should raise ValueError before any network call."""
        with self.assertRaises(ValueError):
            place_market_order(self.client, "BTCUSDT", "BUY", "-5")

    def test_limit_order_missing_price_raises(self):
        from bot.orders import place_order
        with self.assertRaises(ValueError):
            place_order(self.client, "BTCUSDT", "BUY", "LIMIT", "0.001")

    def test_unknown_order_type_raises(self):
        from bot.orders import place_order
        with self.assertRaises(ValueError):
            place_order(self.client, "BTCUSDT", "BUY", "TWAP", "0.001")


if __name__ == "__main__":
    unittest.main(verbosity=2)
