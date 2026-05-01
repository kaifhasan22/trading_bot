"""
Low-level Binance Futures Testnet REST client.

Handles:
  - HMAC-SHA256 request signing
  - Request/response logging
  - Retry logic with exponential back-off (network errors)
  - Structured exception types
"""

from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any, Dict, Optional
from urllib.parse import urlencode

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from bot.logging_config import setup_logger

logger = setup_logger("trading_bot.client")

# ── Constants ─────────────────────────────────────────────────────────────────
BASE_URL = "https://testnet.binancefuture.com"
DEFAULT_RECV_WINDOW = 5_000   # ms
REQUEST_TIMEOUT = 10          # seconds


# ── Custom exceptions ─────────────────────────────────────────────────────────
class BinanceAPIError(Exception):
    """Raised when the Binance API returns a non-2xx status or error payload."""

    def __init__(self, code: int, message: str, http_status: int = 0) -> None:
        self.code = code
        self.message = message
        self.http_status = http_status
        super().__init__(f"[{code}] {message} (HTTP {http_status})")


class BinanceNetworkError(Exception):
    """Raised on connection / timeout errors."""


class BinanceAuthError(BinanceAPIError):
    """Raised on authentication failures (invalid key/signature)."""


# ── Client ────────────────────────────────────────────────────────────────────
class BinanceFuturesClient:
    """
    Minimal, tested wrapper around the Binance USDT-M Futures REST API.

    Usage
    -----
    client = BinanceFuturesClient(api_key="...", api_secret="...")
    response = client.post("/fapi/v1/order", signed=True, params={...})
    """

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        base_url: str = BASE_URL,
        recv_window: int = DEFAULT_RECV_WINDOW,
    ) -> None:
        if not api_key or not api_secret:
            raise ValueError("Both api_key and api_secret are required.")
        self._api_key = api_key
        self._api_secret = api_secret
        self._base_url = base_url.rstrip("/")
        self._recv_window = recv_window
        self._session = self._build_session()
        logger.debug("BinanceFuturesClient initialised (base_url=%s)", self._base_url)

    # ── Internal helpers ──────────────────────────────────────────────────────

    @staticmethod
    def _build_session() -> requests.Session:
        """Build a requests.Session with automatic retry on transient errors."""
        session = requests.Session()
        retry = Retry(
            total=3,
            backoff_factor=0.5,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET", "POST", "DELETE"],
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    def _sign(self, params: Dict[str, Any]) -> str:
        """Return the HMAC-SHA256 hex-digest signature for the given params dict."""
        query_string = urlencode(params)
        return hmac.new(
            self._api_secret.encode("utf-8"),
            query_string.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def _timestamp(self) -> int:
        return int(time.time() * 1000)

    def _headers(self) -> Dict[str, str]:
        return {
            "X-MBX-APIKEY": self._api_key,
            "Content-Type": "application/x-www-form-urlencoded",
        }

    def _handle_response(self, response: requests.Response) -> Dict[str, Any]:
        """Parse and validate an HTTP response; raise on error."""
        logger.debug(
            "Response | status=%s | url=%s | body=%s",
            response.status_code,
            response.url,
            response.text[:2000],  # truncate huge payloads in logs
        )
        try:
            data = response.json()
        except ValueError:
            raise BinanceAPIError(
                code=-1,
                message=f"Non-JSON response: {response.text[:200]}",
                http_status=response.status_code,
            )

        if response.ok and isinstance(data, dict) and "code" in data and data["code"] != 200:
            # Binance sometimes returns 200 HTTP with an error body
            err_code = data.get("code", -1)
            err_msg = data.get("msg", "Unknown error")
            if err_code in {-2014, -2015, -1102}:
                raise BinanceAuthError(err_code, err_msg, response.status_code)
            raise BinanceAPIError(err_code, err_msg, response.status_code)

        if not response.ok:
            err_code = data.get("code", response.status_code) if isinstance(data, dict) else -1
            err_msg = data.get("msg", response.text[:200]) if isinstance(data, dict) else response.text[:200]
            if err_code in {-2014, -2015, -1102}:
                raise BinanceAuthError(err_code, err_msg, response.status_code)
            raise BinanceAPIError(err_code, err_msg, response.status_code)

        return data

    # ── Public request methods ────────────────────────────────────────────────

    def get(
        self,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        signed: bool = False,
    ) -> Dict[str, Any]:
        """Send an authenticated GET request."""
        params = dict(params or {})
        if signed:
            params["timestamp"] = self._timestamp()
            params["recvWindow"] = self._recv_window
            params["signature"] = self._sign(params)

        url = f"{self._base_url}{endpoint}"
        logger.debug("GET  %s | params=%s", url, {k: v for k, v in params.items() if k != "signature"})

        try:
            response = self._session.get(
                url, params=params, headers=self._headers(), timeout=REQUEST_TIMEOUT
            )
        except requests.exceptions.ConnectionError as exc:
            raise BinanceNetworkError(f"Connection failed: {exc}") from exc
        except requests.exceptions.Timeout as exc:
            raise BinanceNetworkError(f"Request timed out: {exc}") from exc

        return self._handle_response(response)

    def post(
        self,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        signed: bool = True,
    ) -> Dict[str, Any]:
        """Send an authenticated POST request (params sent in request body)."""
        params = dict(params or {})
        if signed:
            params["timestamp"] = self._timestamp()
            params["recvWindow"] = self._recv_window
            params["signature"] = self._sign(params)

        url = f"{self._base_url}{endpoint}"
        logger.debug("POST %s | params=%s", url, {k: v for k, v in params.items() if k != "signature"})

        try:
            response = self._session.post(
                url, data=params, headers=self._headers(), timeout=REQUEST_TIMEOUT
            )
        except requests.exceptions.ConnectionError as exc:
            raise BinanceNetworkError(f"Connection failed: {exc}") from exc
        except requests.exceptions.Timeout as exc:
            raise BinanceNetworkError(f"Request timed out: {exc}") from exc

        return self._handle_response(response)

    # ── Convenience helpers ───────────────────────────────────────────────────

    def ping(self) -> bool:
        """Return True if the testnet API is reachable."""
        try:
            self.get("/fapi/v1/ping")
            logger.info("Ping successful — testnet is reachable.")
            return True
        except (BinanceAPIError, BinanceNetworkError) as exc:
            logger.warning("Ping failed: %s", exc)
            return False

    def get_server_time(self) -> int:
        """Return Binance server time in milliseconds."""
        data = self.get("/fapi/v1/time")
        return data["serverTime"]

    def get_account_info(self) -> Dict[str, Any]:
        """Return USDT-M futures account information."""
        return self.get("/fapi/v2/account", signed=True)

    def get_exchange_info(self, symbol: Optional[str] = None) -> Dict[str, Any]:
        """Return exchange info (all symbols, or filtered by symbol)."""
        params = {"symbol": symbol} if symbol else {}
        return self.get("/fapi/v1/exchangeInfo", params=params)
