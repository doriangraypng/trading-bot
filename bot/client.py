"""
Low-level Binance Futures Testnet REST client.
Handles signing, HTTP requests, and basic error wrapping.
"""

from __future__ import annotations

import hashlib
import hmac
import time
import urllib.parse
from typing import Any, Dict, Optional

import requests

from .logging_config import get_logger

logger = get_logger("client")

TESTNET_BASE_URL = "https://testnet.binancefuture.com"

# Default timeout in seconds for every request
_REQUEST_TIMEOUT = 10

class BinanceAPIError(Exception):
    """
    Raised when the Binance API returns a non-2xx status or an error payload.

    Attributes:
        status_code: HTTP status code (or -1 for non-HTTP errors).
        code:        Binance error code from the JSON body (or 0 if absent).
        message:     Human-readable description.
    """

    def __init__(self, message: str, status_code: int = -1, code: int = 0) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message

    def __str__(self) -> str:
        parts = [self.message]
        if self.status_code != -1:
            parts.append(f"HTTP {self.status_code}")
        if self.code:
            parts.append(f"Binance code {self.code}")
        return " | ".join(parts)


class BinanceFuturesClient:
    """
    Thin wrapper around the Binance USDT-M Futures REST API (Testnet).

    Args:
        api_key:    Testnet API key.
        api_secret: Testnet API secret.
        base_url:   Override the default testnet URL (useful for mocking).
        timeout:    Per-request timeout in seconds.
    """

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        base_url: str = TESTNET_BASE_URL,
        timeout: int = _REQUEST_TIMEOUT,
        recv_window: int = 5000,
    ) -> None:
        if not api_key or not api_secret:
            raise ValueError("api_key and api_secret must both be non-empty strings.")

        self._api_key = api_key
        self._api_secret = api_secret.encode()  # hmac wants bytes
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._recv_window = recv_window

        self._session = requests.Session()
        self._session.headers.update(
            {
                "X-MBX-APIKEY": self._api_key,
                "Content-Type": "application/x-www-form-urlencoded",
            }
        )
        logger.info(
            "BinanceFuturesClient initialised — base_url=%s recvWindow=%s", 
            self._base_url, self._recv_window
        )

    def _sign(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """
        Return a new dict with timestamp, recvWindow, and HMAC-SHA256 signature appended.
        """
        signed_params = params.copy()
        signed_params["timestamp"] = int(time.time() * 1000)
        signed_params["recvWindow"] = self._recv_window
        query_string = urllib.parse.urlencode(signed_params)
        signature = hmac.new(
            self._api_secret,
            query_string.encode(),
            hashlib.sha256,
        ).hexdigest()
        signed_params["signature"] = signature
        return signed_params

    def _handle_response(self, response: requests.Response) -> Dict[str, Any]:
        """Parse the response and raise BinanceAPIError on failure."""
        logger.debug(
            "Response: status=%s body=%s", response.status_code, response.text[:2000]
        )

        try:
            data = response.json()
        except ValueError:
            raise BinanceAPIError(
                f"Non-JSON response: {response.text[:500]}",
                status_code=response.status_code,
            )

        if not response.ok:
            code = data.get("code", 0)
            msg = data.get("msg", response.reason)
            
            if code == -1021:
                msg = f"Clock sync error: {msg}. Check your system time or increase recvWindow."

            raise BinanceAPIError(
                f"API error: {msg}",
                status_code=response.status_code,
                code=code,
            )

        return data

    def _get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Any:
        params = self._sign(params or {})
        url = f"{self._base_url}{path}"
        logger.debug("GET %s params=%s", url, {k: v for k, v in params.items() if k != "signature"})
        try:
            resp = self._session.get(url, params=params, timeout=self._timeout)
        except requests.exceptions.ConnectionError as exc:
            logger.error("Network error on GET %s: %s", url, exc)
            raise BinanceAPIError(f"Network error: {exc}")
        except requests.exceptions.Timeout:
            logger.error("Timeout on GET %s", url)
            raise BinanceAPIError(f"Request timed out after {self._timeout}s.")
        return self._handle_response(resp)

    def _post(self, path: str, params: Dict[str, Any]) -> Any:
        params = self._sign(params)
        url = f"{self._base_url}{path}"
        logger.debug("POST %s params=%s", url, {k: v for k, v in params.items() if k != "signature"})
        try:
            resp = self._session.post(url, data=params, timeout=self._timeout)
        except requests.exceptions.ConnectionError as exc:
            logger.error("Network error on POST %s: %s", url, exc)
            raise BinanceAPIError(f"Network error: {exc}")
        except requests.exceptions.Timeout:
            logger.error("Timeout on POST %s", url)
            raise BinanceAPIError(f"Request timed out after {self._timeout}s.")
        return self._handle_response(resp)

    def _delete(self, path: str, params: Dict[str, Any]) -> Any:
        params = self._sign(params)
        url = f"{self._base_url}{path}"
        logger.debug("DELETE %s params=%s", url, {k: v for k, v in params.items() if k != "signature"})
        try:
            resp = self._session.delete(url, params=params, timeout=self._timeout)
        except requests.exceptions.ConnectionError as exc:
            logger.error("Network error on DELETE %s: %s", url, exc)
            raise BinanceAPIError(f"Network error: {exc}")
        except requests.exceptions.Timeout:
            logger.error("Timeout on DELETE %s", url)
            raise BinanceAPIError(f"Request timed out after {self._timeout}s.")
        return self._handle_response(resp)

    def get_exchange_info(self) -> Dict[str, Any]:
        """Return exchange info (symbols, filters, etc.) — unsigned."""
        url = f"{self._base_url}/fapi/v1/exchangeInfo"
        logger.debug("GET %s (unsigned)", url)
        try:
            resp = self._session.get(url, timeout=self._timeout)
        except requests.exceptions.RequestException as exc:
            raise BinanceAPIError(f"Network error: {exc}")
        return self._handle_response(resp)

    def get_account(self) -> Dict[str, Any]:
        """Return account info including balances and positions."""
        return self._get("/fapi/v2/account")

    def place_order(self, **params: Any) -> Dict[str, Any]:
        """
        Place a futures order.

        Common params: symbol, side, type, quantity, price, timeInForce, stopPrice.
        Returns the full Binance order response dict.
        """
        logger.info(
            "Placing order: %s",
            {k: v for k, v in params.items()},
        )
        result = self._post("/fapi/v1/order", params)
        logger.info("Order placed successfully: orderId=%s", result.get("orderId"))
        return result

    def get_open_orders(self, symbol: Optional[str] = None) -> Any:
        """Return open orders, optionally filtered by symbol."""
        p: Dict[str, Any] = {}
        if symbol:
            p["symbol"] = symbol
        return self._get("/fapi/v1/openOrders", p)

    def cancel_order(self, symbol: str, order_id: int) -> Dict[str, Any]:
        """Cancel an open order."""
        return self._delete(
            "/fapi/v1/order",
            {"symbol": symbol, "orderId": order_id},
        )
