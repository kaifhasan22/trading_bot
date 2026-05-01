#!/usr/bin/env python3
"""
Binance Futures Testnet Trading Bot — CLI entry point.

Usage examples
--------------
# Place a MARKET BUY
python cli.py place --symbol BTCUSDT --side BUY --type MARKET --qty 0.001

# Place a LIMIT SELL
python cli.py place --symbol ETHUSDT --side SELL --type LIMIT --qty 0.01 --price 3500

# Place a STOP-LIMIT BUY (bonus)
python cli.py place --symbol BTCUSDT --side BUY --type STOP --qty 0.001 \\
    --price 65000 --stop-price 64500

# Interactive menu
python cli.py interactive

# Account info
python cli.py account

# Ping testnet
python cli.py ping
"""

from __future__ import annotations

import os
import sys
from typing import Optional

import click
from dotenv import load_dotenv
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table
from rich.text import Text

from bot.client import BinanceAPIError, BinanceAuthError, BinanceFuturesClient, BinanceNetworkError
from bot.logging_config import setup_logger
from bot.orders import OrderResult, place_order
from bot.validators import (
    VALID_ORDER_TYPES,
    VALID_SIDES,
    validate_order_params,
)

# ── Setup ─────────────────────────────────────────────────────────────────────
load_dotenv()
logger = setup_logger("trading_bot.cli")
console = Console()

BANNER = """
[bold cyan]╔══════════════════════════════════════════╗
║   Binance Futures Testnet — Trading Bot  ║
║   USDT-M  |  Paper Trading Only          ║
╚══════════════════════════════════════════╝[/bold cyan]
"""


# ── Shared client factory ─────────────────────────────────────────────────────

def _make_client() -> BinanceFuturesClient:
    """Build a client from environment variables or prompt the user."""
    api_key = os.getenv("BINANCE_TESTNET_API_KEY", "").strip()
    api_secret = os.getenv("BINANCE_TESTNET_API_SECRET", "").strip()

    if not api_key:
        api_key = Prompt.ask("[yellow]API Key[/yellow]", password=True)
    if not api_secret:
        api_secret = Prompt.ask("[yellow]API Secret[/yellow]", password=True)

    if not api_key or not api_secret:
        console.print("[bold red]Error:[/bold red] API credentials cannot be empty.")
        sys.exit(1)

    return BinanceFuturesClient(api_key=api_key, api_secret=api_secret)


# ── Display helpers ───────────────────────────────────────────────────────────

def _print_banner() -> None:
    console.print(BANNER)


def _print_order_request(
    symbol: str,
    side: str,
    order_type: str,
    quantity: str,
    price: Optional[str],
    stop_price: Optional[str],
    time_in_force: Optional[str],
) -> None:
    """Pretty-print the order request summary."""
    table = Table(title="📋  Order Request", box=box.ROUNDED, show_header=False)
    table.add_column("Field", style="bold cyan", no_wrap=True)
    table.add_column("Value", style="white")

    side_colour = "green" if side.upper() == "BUY" else "red"

    table.add_row("Symbol", symbol)
    table.add_row("Side", Text(side.upper(), style=f"bold {side_colour}"))
    table.add_row("Order Type", order_type.upper())
    table.add_row("Quantity", quantity)
    if price:
        table.add_row("Limit Price", price)
    if stop_price:
        table.add_row("Stop Price", stop_price)
    if time_in_force:
        table.add_row("Time-in-Force", time_in_force)

    console.print(table)


def _print_order_result(result: OrderResult) -> None:
    """Pretty-print the API response."""
    summary = result.to_summary()
    status = summary["status"]
    status_colour = {
        "FILLED": "bold green",
        "NEW": "bold blue",
        "PARTIALLY_FILLED": "bold yellow",
        "CANCELED": "bold red",
        "EXPIRED": "dim",
    }.get(status, "white")

    table = Table(title="✅  Order Response", box=box.ROUNDED, show_header=False)
    table.add_column("Field", style="bold cyan", no_wrap=True)
    table.add_column("Value", style="white")

    table.add_row("Order ID", str(summary["orderId"]))
    table.add_row("Client Order ID", summary["clientOrderId"])
    table.add_row("Symbol", summary["symbol"])
    table.add_row("Status", Text(status, style=status_colour))
    table.add_row("Side", summary["side"])
    table.add_row("Type", summary["type"])
    table.add_row("Orig Qty", summary["origQty"])
    table.add_row("Executed Qty", summary["executedQty"])

    avg = summary["avgPrice"]
    if avg and float(avg) > 0:
        table.add_row("Avg Fill Price", avg)

    lmt = summary["price"]
    if lmt and float(lmt) > 0:
        table.add_row("Limit Price", lmt)

    sp = summary["stopPrice"]
    if sp and float(sp) > 0:
        table.add_row("Stop Price", sp)

    if summary["timeInForce"]:
        table.add_row("Time-in-Force", summary["timeInForce"])

    console.print(table)


def _handle_exception(exc: Exception) -> None:
    """Log and display exceptions with appropriate context."""
    if isinstance(exc, BinanceAuthError):
        logger.error("Authentication error: %s", exc)
        console.print(f"\n[bold red]🔐 Authentication Error[/bold red]: {exc.message}")
        console.print("  → Check that your API key and secret are correct for the [bold]testnet[/bold].")
    elif isinstance(exc, BinanceAPIError):
        logger.error("Binance API error: %s", exc)
        console.print(f"\n[bold red]❌ API Error [{exc.code}][/bold red]: {exc.message}")
    elif isinstance(exc, BinanceNetworkError):
        logger.error("Network error: %s", exc)
        console.print(f"\n[bold red]🌐 Network Error[/bold red]: {exc}")
        console.print("  → Verify your internet connection and that [cyan]testnet.binancefuture.com[/cyan] is reachable.")
    elif isinstance(exc, ValueError):
        logger.warning("Validation error: %s", exc)
        console.print(f"\n[bold yellow]⚠  Validation Error[/bold yellow]: {exc}")
    else:
        logger.exception("Unexpected error: %s", exc)
        console.print(f"\n[bold red]💥 Unexpected Error[/bold red]: {exc}")


# ── CLI group ─────────────────────────────────────────────────────────────────

@click.group(invoke_without_command=True, context_settings={"help_option_names": ["-h", "--help"]})
@click.pass_context
def cli(ctx: click.Context) -> None:
    """Binance Futures Testnet Trading Bot — USDT-M Paper Trading."""
    _print_banner()
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())


# ── place command ─────────────────────────────────────────────────────────────

@cli.command()
@click.option("--symbol", "-s", required=True, help="Trading pair, e.g. BTCUSDT")
@click.option(
    "--side", required=True,
    type=click.Choice(["BUY", "SELL"], case_sensitive=False),
    help="Order side: BUY or SELL",
)
@click.option(
    "--type", "order_type", required=True,
    type=click.Choice(["MARKET", "LIMIT", "STOP"], case_sensitive=False),
    help="Order type: MARKET, LIMIT, or STOP (Stop-Limit)",
)
@click.option("--qty", "quantity", required=True, help="Contract quantity, e.g. 0.001")
@click.option("--price", default=None, help="Limit price (required for LIMIT and STOP orders)")
@click.option("--stop-price", default=None, help="Stop trigger price (required for STOP orders)")
@click.option(
    "--tif", "time_in_force", default="GTC",
    type=click.Choice(["GTC", "IOC", "FOK", "GTX"], case_sensitive=False),
    show_default=True, help="Time-in-force (LIMIT/STOP only)",
)
@click.option("--yes", "-y", is_flag=True, help="Skip confirmation prompt")
def place(
    symbol: str,
    side: str,
    order_type: str,
    quantity: str,
    price: Optional[str],
    stop_price: Optional[str],
    time_in_force: str,
    yes: bool,
) -> None:
    """Place a MARKET, LIMIT, or STOP-LIMIT order."""
    logger.info(
        "CLI place command | symbol=%s side=%s type=%s qty=%s price=%s stop=%s",
        symbol, side, order_type, quantity, price, stop_price,
    )

    try:
        # Validate before displaying summary
        validate_order_params(
            symbol=symbol,
            side=side,
            order_type=order_type,
            quantity=quantity,
            price=price,
            stop_price=stop_price,
            time_in_force=time_in_force,
        )
    except ValueError as exc:
        _handle_exception(exc)
        sys.exit(1)

    _print_order_request(
        symbol=symbol.upper(),
        side=side.upper(),
        order_type=order_type.upper(),
        quantity=quantity,
        price=price,
        stop_price=stop_price,
        time_in_force=time_in_force if order_type.upper() in {"LIMIT", "STOP"} else None,
    )

    console.print(
        "\n[bold yellow]⚠  This will submit a real testnet order.[/bold yellow]"
    )

    if not yes:
        if not Confirm.ask("Proceed?", default=False):
            console.print("[dim]Order cancelled.[/dim]")
            logger.info("Order cancelled by user at confirmation prompt.")
            return

    client = _make_client()

    try:
        result = place_order(
            client=client,
            symbol=symbol,
            side=side,
            order_type=order_type,
            quantity=quantity,
            price=price,
            stop_price=stop_price,
            time_in_force=time_in_force,
        )
    except Exception as exc:
        _handle_exception(exc)
        sys.exit(1)

    _print_order_result(result)
    console.print(Panel("[bold green]✅ Order submitted successfully![/bold green]", expand=False))


# ── interactive command ───────────────────────────────────────────────────────

@cli.command()
def interactive() -> None:
    """Launch the interactive order wizard (guided prompts)."""
    console.print("[bold cyan]Interactive Order Wizard[/bold cyan]\n")

    # Symbol
    symbol = Prompt.ask("Symbol", default="BTCUSDT").strip().upper()

    # Side
    side_choice = Prompt.ask(
        "Side", choices=["BUY", "SELL"], default="BUY"
    ).upper()

    # Order type
    type_choice = Prompt.ask(
        "Order type", choices=["MARKET", "LIMIT", "STOP"], default="MARKET"
    ).upper()

    # Quantity
    while True:
        qty_raw = Prompt.ask("Quantity (e.g. 0.001)")
        try:
            validate_order_params(
                symbol=symbol, side=side_choice, order_type="MARKET",
                quantity=qty_raw,
            )
            break
        except ValueError as exc:
            console.print(f"[red]  ↳ {exc}[/red]")

    price_raw: Optional[str] = None
    stop_price_raw: Optional[str] = None
    tif = "GTC"

    if type_choice in {"LIMIT", "STOP"}:
        while True:
            price_raw = Prompt.ask("Limit price")
            try:
                validate_order_params(
                    symbol=symbol, side=side_choice, order_type="LIMIT",
                    quantity=qty_raw, price=price_raw,
                )
                break
            except ValueError as exc:
                console.print(f"[red]  ↳ {exc}[/red]")

        tif = Prompt.ask("Time-in-force", choices=["GTC", "IOC", "FOK", "GTX"], default="GTC")

    if type_choice == "STOP":
        while True:
            stop_price_raw = Prompt.ask("Stop trigger price")
            try:
                validate_order_params(
                    symbol=symbol, side=side_choice, order_type="STOP",
                    quantity=qty_raw, price=price_raw, stop_price=stop_price_raw,
                )
                break
            except ValueError as exc:
                console.print(f"[red]  ↳ {exc}[/red]")

    console.print()
    _print_order_request(
        symbol=symbol,
        side=side_choice,
        order_type=type_choice,
        quantity=qty_raw,
        price=price_raw,
        stop_price=stop_price_raw,
        time_in_force=tif if type_choice in {"LIMIT", "STOP"} else None,
    )

    if not Confirm.ask("\nSubmit this order?", default=False):
        console.print("[dim]Order cancelled.[/dim]")
        return

    client = _make_client()

    try:
        result = place_order(
            client=client,
            symbol=symbol,
            side=side_choice,
            order_type=type_choice,
            quantity=qty_raw,
            price=price_raw,
            stop_price=stop_price_raw,
            time_in_force=tif,
        )
    except Exception as exc:
        _handle_exception(exc)
        sys.exit(1)

    _print_order_result(result)
    console.print(Panel("[bold green]✅ Order submitted successfully![/bold green]", expand=False))


# ── ping command ──────────────────────────────────────────────────────────────

@cli.command()
def ping() -> None:
    """Ping the Binance Futures Testnet API."""
    client = _make_client()
    console.print("Pinging testnet…")
    if client.ping():
        console.print("[bold green]✅ Testnet is reachable.[/bold green]")
    else:
        console.print("[bold red]❌ Testnet is NOT reachable.[/bold red]")
        sys.exit(1)


# ── account command ───────────────────────────────────────────────────────────

@cli.command()
def account() -> None:
    """Display USDT-M futures account balances."""
    client = _make_client()
    try:
        info = client.get_account_info()
    except Exception as exc:
        _handle_exception(exc)
        sys.exit(1)

    table = Table(title="💼  Account Balances (non-zero)", box=box.ROUNDED)
    table.add_column("Asset", style="bold cyan")
    table.add_column("Wallet Balance", justify="right")
    table.add_column("Unrealised PnL", justify="right")
    table.add_column("Margin Balance", justify="right")

    for asset in info.get("assets", []):
        wb = float(asset.get("walletBalance", 0))
        if wb == 0:
            continue
        upnl = float(asset.get("unrealizedProfit", 0))
        mb = float(asset.get("marginBalance", 0))
        pnl_colour = "green" if upnl >= 0 else "red"
        table.add_row(
            asset["asset"],
            f"{wb:.4f}",
            Text(f"{upnl:+.4f}", style=pnl_colour),
            f"{mb:.4f}",
        )

    console.print(table)
    console.print(
        f"\nTotal Initial Margin: [cyan]{info.get('totalInitialMargin', 'N/A')}[/cyan]  "
        f"Available Balance: [green]{info.get('availableBalance', 'N/A')}[/green]"
    )


# ── entrypoint ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    cli()
