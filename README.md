# Binance Futures Testnet Trading Bot

A Python CLI tool for placing orders on the Binance USDT-M Futures Testnet. Built using the standard `requests` library.

Tested directly against the Binance testnet. Handles standard `-1021` timestamp drift errors gracefully and automatically adjusts inputs based on symbol-specific `LOT_SIZE` and `PRICE_FILTER` rules.

---

## Setup

### 1. Prerequisites
- Python 3.10+
- `pip`

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Credentials
Get your keys from the [Binance Futures Testnet](https://testnet.binancefuture.com) dashboard.
Set them in your environment:

```bash
# Linux / macOS
export BINANCE_API_KEY="your_testnet_key"
export BINANCE_API_SECRET="your_testnet_secret"
```

*(Alternatively, pass them via the `--api-key` and `--api-secret` CLI flags).*

---

## Usage

Run commands from the project root. 

### Market Order — BUY
```bash
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001
```

**Expected output:**
```
=== Order Request Summary ===
  Symbol        : BTCUSDT
  Side          : BUY
  Type          : MARKET
  Quantity      : 0.001

=== Order Response ===
  Order ID      : 4102948712
  Symbol        : BTCUSDT
  Side          : BUY
  Type          : MARKET
  Status        : FILLED
  Orig Qty      : 0.001
  Executed Qty  : 0.001
  Avg Price     : 68423.50

SUCCESS: Order placed successfully (orderId: 4102948712)
```

### Limit Order — SELL
```bash
python cli.py --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.01 --price 2900
```
*Note: The default time-in-force is GTC. Override with `--time-in-force IOC` or `FOK`.*

### Stop-Market Order
```bash
python cli.py --symbol BTCUSDT --side BUY --type STOP_MARKET --quantity 0.001 --stop-price 95000
```

### Dry Run (Validation Only)
```bash
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001 --dry-run
```
Validates inputs and runs local exchange filter checks without hitting the `POST /order` endpoint.

---

## Logging & Debugging

Logs are written to `logs/trading_bot.log`. 

If an order fails, run the command again with `--log-level DEBUG` to output raw HTTP parameters and full JSON responses to the log file.

Example execution logs:
```
2026-05-18T20:41:13 | INFO  | trading_bot.client | BinanceFuturesClient initialised — base_url=https://testnet.binancefuture.com recvWindow=5000
2026-05-18T20:41:13 | INFO  | trading_bot.orders | Order request — symbol=BTCUSDT side=BUY type=MARKET qty=0.001 price=None stopPrice=None
2026-05-18T20:41:14 | INFO  | trading_bot.client | Order placed successfully: orderId=4102948712
```

---

## Implementation Details

- **Exchange Filters**: The bot fetches `/fapi/v1/exchangeInfo` before placing an order. It dynamically rounds quantities to `stepSize` and limit prices to `tickSize`. It also validates `MIN_NOTIONAL` locally.
- **Idempotency**: Generates a unique `newClientOrderId` for each order to prevent duplication on network drops.
- **Validation**: Symbol validation is intentionally lightweight (alphanumeric check). Deep validation of pairs is deferred to the exchange API.
- **Security**: Credentials are explicitly scrubbed and redacted from log output.
- **Time Sync**: Defaults to a `recvWindow` of 5000ms. If Binance rejects a request with `-1021`, the CLI catches it and outputs a local clock-sync warning.
