# Binance Futures Testnet Trading Bot

A clean, production-style Python CLI application for placing orders on the **Binance USDT-M Futures Testnet**.

> ⚠️ **Paper trading only.** This bot is configured exclusively for the Binance Futures Testnet. No real funds are ever involved.

---

## Features

| Feature | Details |
|---|---|
| Order types | MARKET, LIMIT, **STOP-LIMIT** *(bonus)* |
| Sides | BUY and SELL |
| CLI modes | Direct flags (`place`) + interactive wizard (`interactive`) |
| Output | Rich-formatted tables with colour-coded status |
| Logging | Rotating file log (DEBUG) + coloured console (INFO) |
| Error handling | Structured exceptions for API errors, auth failures, network issues, and invalid input |
| Tests | 30 unit tests covering validators, client signing, and order logic |

---

## Project Structure

```
trading_bot/
├── bot/
│   ├── __init__.py
│   ├── client.py         # Binance REST client (HMAC signing, retry, error handling)
│   ├── orders.py         # Order placement logic + OrderResult wrapper
│   ├── validators.py     # Input validation (raises ValueError with clear messages)
│   └── logging_config.py # Rotating file + coloured console handlers
├── logs/
│   └── trading_bot.log   # Generated at runtime
├── cli.py                # Click CLI entry point
├── tests.py              # Full unit test suite (stdlib unittest)
├── generate_demo_logs.py # Script to produce sample log files
├── requirements.txt
├── .env.example
└── README.md
```

---

## Setup

### 1. Get Testnet API Credentials

1. Go to [testnet.binancefuture.com](https://testnet.binancefuture.com)
2. Log in (GitHub OAuth)
3. Navigate to **API Key** → **Generate**
4. Copy your API Key and Secret

### 2. Clone & Install

```bash
git clone <repo-url>
cd trading_bot

# Create and activate a virtual environment (recommended)
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Configure Credentials

```bash
# Copy the template
cp .env.example .env

# Edit .env and fill in your testnet credentials
BINANCE_TESTNET_API_KEY=your_key_here
BINANCE_TESTNET_API_SECRET=your_secret_here
```

> Alternatively, the bot will **prompt you securely** for credentials at runtime if `.env` is not set.

---

## Usage

### Ping the Testnet

```bash
python cli.py ping
```

### Check Account Balances

```bash
python cli.py account
```

### Place a MARKET Order

```bash
# BUY 0.001 BTC at market price
python cli.py place --symbol BTCUSDT --side BUY --type MARKET --qty 0.001

# SELL 0.01 ETH at market price (skip confirmation prompt)
python cli.py place --symbol ETHUSDT --side SELL --type MARKET --qty 0.01 --yes
```

### Place a LIMIT Order

```bash
# SELL 0.1 ETH with a limit price of $3,450 (GTC)
python cli.py place --symbol ETHUSDT --side SELL --type LIMIT --qty 0.1 --price 3450

# BUY BTC at $60,000 with IOC time-in-force
python cli.py place --symbol BTCUSDT --side BUY --type LIMIT --qty 0.001 --price 60000 --tif IOC
```

### Place a STOP-LIMIT Order *(Bonus)*

```bash
# Trigger a SELL at $63,000 limit when price drops to $63,500 stop
python cli.py place \
  --symbol BTCUSDT \
  --side   SELL    \
  --type   STOP    \
  --qty    0.001   \
  --stop-price 63500 \
  --price      63000
```

### Interactive Wizard

Step-by-step guided prompts — no flags needed:

```bash
python cli.py interactive
```

### Help

```bash
python cli.py --help
python cli.py place --help
```

---

## CLI Reference

```
Usage: cli.py place [OPTIONS]

  Place a MARKET, LIMIT, or STOP-LIMIT order.

Options:
  -s, --symbol TEXT                Trading pair, e.g. BTCUSDT  [required]
  --side [BUY|SELL]                Order side: BUY or SELL  [required]
  --type [MARKET|LIMIT|STOP]       Order type  [required]
  --qty TEXT                       Contract quantity, e.g. 0.001  [required]
  --price TEXT                     Limit price (required for LIMIT and STOP)
  --stop-price TEXT                Stop trigger price (required for STOP)
  --tif [GTC|IOC|FOK|GTX]         Time-in-force  [default: GTC]
  -y, --yes                        Skip confirmation prompt
  -h, --help                       Show this message and exit.
```

---

## Running Tests

```bash
python -m unittest tests -v
```

Expected: **30 tests, all passing** — covers validators, HMAC signing, API error parsing, and all three order types.

---

## Logging

Every run appends to `logs/trading_bot.log`:

```
2026-05-01 07:44:06 | INFO     | trading_bot.orders | Placing MARKET order | symbol=BTCUSDT side=BUY qty=0.001
2026-05-01 07:44:06 | INFO     | trading_bot.orders | MARKET order accepted | orderId=3221547801 status=FILLED executedQty=0.001 avgPrice=64823.40
2026-05-01 07:44:06 | INFO     | trading_bot.orders | Placing LIMIT order  | symbol=ETHUSDT side=SELL qty=0.1 price=3450 tif=GTC
2026-05-01 07:44:06 | INFO     | trading_bot.orders | LIMIT order accepted  | orderId=3221547900 status=NEW
2026-05-01 07:44:06 | WARNING  | trading_bot.demo   | Validation caught: Quantity must be greater than zero, got -99.
2026-05-01 07:44:06 | ERROR    | trading_bot.demo   | API error caught: code=-1121 msg=Invalid symbol.
```

The file handler logs at `DEBUG` level (includes full request parameters and raw response bodies). The console handler logs at `INFO` level with ANSI colour coding. Logs rotate at 5 MB, keeping 5 backups.

To regenerate demo logs without a live testnet connection:

```bash
python generate_demo_logs.py
```

---

## Architecture Notes

### `bot/client.py` — `BinanceFuturesClient`
- Pure `requests` — no third-party Binance SDK dependency
- All signed endpoints use HMAC-SHA256 with `timestamp` + `recvWindow`
- Automatic retry (3×) on HTTP 429/5xx via `urllib3.util.retry.Retry`
- Three exception types: `BinanceAPIError`, `BinanceAuthError`, `BinanceNetworkError`

### `bot/validators.py`
- All values converted to `Decimal` — avoids float precision issues in financial math
- Fail-fast: raises `ValueError` with a human-readable message before any network call

### `bot/orders.py`
- One function per order type; a `place_order()` router dispatches by type
- `OrderResult` wraps the raw dict for clean property access and display

### `cli.py`
- `Click` for argument parsing; `Rich` for tables, panels, and coloured prompts
- Confirmation prompt before every order (bypass with `--yes`)
- Interactive wizard validates each field in a loop until it's valid

---

## Assumptions

1. **Testnet only**: `BASE_URL` is hard-coded to `https://testnet.binancefuture.com`. Switching to mainnet requires changing one constant in `client.py`.
2. **USDT-M Futures**: All orders target `/fapi/v1/order`. Coin-M futures use a different base path.
3. **Quantity precision**: The bot sends the quantity exactly as provided. Binance enforces symbol-specific `LOT_SIZE` filters; if your quantity violates them you'll receive a `-1111` API error.
4. **No position management**: The bot only places orders; it does not track open positions or P&L.
5. **`recvWindow`**: Set to 5,000 ms. If your system clock is significantly skewed, increase this value in `client.py`.

---

## Dependencies

| Package | Purpose |
|---|---|
| `requests` | HTTP client with retry support |
| `click` | CLI argument parsing |
| `rich` | Terminal tables, colours, prompts |
| `python-dotenv` | Load `.env` credentials |

All stdlib — no `python-binance` SDK required.
