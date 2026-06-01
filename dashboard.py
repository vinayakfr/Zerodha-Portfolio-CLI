"""
Zerodha Portfolio Dashboard — Textual TUI
Run:  python3 dashboard.py
Keys: R Refresh · Q Quit
"""

from textual.app import App, ComposeResult
from textual.containers import Container, Horizontal, Vertical, ScrollableContainer
from textual.widgets import (
    Header, Footer, DataTable, Label, Static,
    TabbedContent, TabPane, ContentSwitcher, Rule,
)
from textual.reactive import reactive
from textual import work
from textual.css.query import NoMatches
from datetime import datetime
from pathlib import Path
import sys, os
from dotenv import load_dotenv

# Ensure auth.py is importable regardless of where you invoke the script from
_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

# Load .env from the same folder as this script
load_dotenv(dotenv_path=_HERE / ".env")

# ── Mock data ─────────────────────────────────────────────────────────────────

def get_mock_data():
    return {
        "holdings": [
            {"symbol": "GOLDBEES",   "qty": 296, "avg": 121.57, "ltp": 128.65, "exchange": "NSE"},
            {"symbol": "HDFCBANK",   "qty":   2, "avg": 950.00, "ltp": 744.75, "exchange": "BSE"},
            {"symbol": "SILVERBEES", "qty":  80, "avg": 225.32, "ltp": 249.37, "exchange": "NSE"},
            {"symbol": "RELIANCE",   "qty":   6, "avg": 2410.0, "ltp": 2875.0, "exchange": "NSE"},
            {"symbol": "WIPRO",      "qty":  15, "avg":  480.0, "ltp":  510.0, "exchange": "NSE"},
            {"symbol": "SBIN",       "qty":  20, "avg":  620.0, "ltp":  598.0, "exchange": "NSE"},
        ],
        "orders": [
            {"time": "09:15:32", "symbol": "GOLDBEES",   "type": "BUY",  "qty": 296, "price":  121.57, "status": "COMPLETE"},
            {"time": "10:22:10", "symbol": "HDFCBANK",   "type": "BUY",  "qty":   2, "price":  950.00, "status": "COMPLETE"},
            {"time": "11:05:44", "symbol": "HDFCBANK",   "type": "SELL", "qty":   2, "price":  940.00, "status": "COMPLETE"},
            {"time": "11:48:00", "symbol": "RELIANCE",   "type": "BUY",  "qty":   6, "price": 2410.00, "status": "COMPLETE"},
            {"time": "13:30:21", "symbol": "WIPRO",      "type": "BUY",  "qty":  15, "price":  480.00, "status": "COMPLETE"},
            {"time": "14:10:05", "symbol": "SBIN",       "type": "BUY",  "qty":  20, "price":  620.00, "status": "PENDING"},
        ]
    }

def get_live_data() -> dict:
    """
    Fetch live data from Zerodha Kite.
    Uses only kite.holdings() and kite.orders() — both available on the
    free Personal plan.
    Raises on failure so the UI can surface the error message.
    """
    api_key = os.getenv("KITE_API_KEY")
    if not api_key:
        raise RuntimeError("KITE_API_KEY not found — check your .env file")

    from auth import get_kite
    kite = get_kite()

    # ── Holdings (last_price from holdings is fresh enough for Personal plan) ─
    raw_h = kite.holdings()
    holdings = []
    for h in raw_h:
        if h["quantity"] <= 0:
            continue
        sym = h["tradingsymbol"]
        ltp = h["last_price"]
        avg = h["average_price"]
        holdings.append({
            "symbol":   sym,
            "qty":      h["quantity"],
            "avg":      avg,
            "ltp":      ltp,
            "exchange": h["exchange"],
        })

    # ── Orders ────────────────────────────────────────────────────────────────
    raw_o  = kite.orders()
    orders = []
    for o in raw_o:
        ts = o.get("order_timestamp") or o.get("exchange_timestamp") or ""
        orders.append({
            "time":   str(ts)[:8] if ts else "—",
            "symbol": o["tradingsymbol"],
            "type":   o["transaction_type"],
            "qty":    o["quantity"],
            "price":  o["average_price"] or o["price"] or 0.0,
            "status": o["status"],
        })

    return {"holdings": holdings, "orders": orders}

# ── Helpers ───────────────────────────────────────────────────────────────────

def pnl_str(v: float) -> str:
    return f"{'+'if v>=0 else ''}₹{v:,.2f}"

def pct_str(v: float) -> str:
    return f"{'+'if v>=0 else ''}{v:.2f}%"

def color_tag(v: float, text: str) -> str:
    if v > 0:   return f"[#00e676]{text}[/]"
    if v < 0:   return f"[#ff5252]{text}[/]"
    return text

def ascii_bar(pct: float, width: int = 28) -> str:
    filled = int(pct / 100 * width)
    return "█" * filled + "░" * (width - filled)

def market_status() -> tuple[str, str]:
    mins = datetime.now().hour * 60 + datetime.now().minute
    if 540 <= mins < 555:  return "PRE-OPEN",     "market-pre"
    if 555 <= mins < 930:  return "MARKET OPEN",  "market-open"
    return                        "MARKET CLOSED", "market-closed"

# ── Custom widgets ────────────────────────────────────────────────────────────

class SummaryCard(Static):
    def __init__(self, card_id: str, label: str):
        super().__init__(id=card_id, classes="summary-card")
        self._label = label

    def compose(self) -> ComposeResult:
        yield Label(self._label, classes="card-label")
        yield Label("—", id=f"{self.id}-val", classes="card-value neutral")

    def set_value(self, text: str, cls: str = "neutral"):
        try:
            lbl = self.query_one(f"#{self.id}-val", Label)
            lbl.update(text)
            lbl.set_classes(f"card-value {cls}")
        except NoMatches:
            pass


class AllocationBar(Static):
    def __init__(self, symbol: str, pct: float, value: float):
        super().__init__(classes="alloc-bar-widget")
        self._symbol = symbol
        self._pct    = pct
        self._value  = value

    def render(self):
        b = ascii_bar(self._pct)
        return (
            f"[bold #e0e0e0]{self._symbol:<12}[/] "
            f"[#2a2a5a]{b}[/] "
            f"[#9999dd]{self._pct:5.1f}%[/]  "
            f"[dim]₹{self._value:,.0f}[/]"
        )


class ScreenHeading(Static):
    def __init__(self, title: str, subtitle: str = ""):
        super().__init__(classes="screen-heading")
        self._title    = title
        self._subtitle = subtitle

    def compose(self) -> ComposeResult:
        yield Label(self._title,    classes="heading-title")
        if self._subtitle:
            yield Label(self._subtitle, classes="heading-subtitle")
        yield Rule()

# ── CSS ───────────────────────────────────────────────────────────────────────

CSS = """
Screen { background: #0d0d0d; }
Header { background: #1a1a2e; color: #e0e0e0; height: 3; }
Footer { background: #1a1a2e; color: #888; height: 2; }

/* ── Summary bar ── */
#summary-bar {
    height: 8;
    background: #0a0a1a;
    border-bottom: solid #2a2a4a;
    padding: 1 2;
    layout: horizontal;
    align: left middle;
}
.summary-card {
    width: 1fr;
    height: 6;
    background: #13132a;
    border: solid #2a2a4a;
    padding: 0 1;
    margin: 0 1;
    align: center middle;
}
.card-label {
    color: #5555aa;
    text-style: bold;
    width: 100%;
    content-align: center middle;
}
.card-value {
    text-style: bold;
    width: 100%;
    content-align: center middle;
}
.neutral  { color: #e0e0e0; }
.positive { color: #00e676; }
.negative { color: #ff5252; }

/* ── Market pill ── */
#market-pill {
    width: auto;
    height: 3;
    padding: 0 2;
    margin: 0 1;
    text-style: bold;
    content-align: center middle;
}
.market-open   { background: #00e676; color: #0a0a0a; }
.market-closed { background: #ff5252; color: #ffffff; }
.market-pre    { background: #ffab40; color: #0a0a0a; }

/* ── Screen headings ── */
.screen-heading { height: auto; padding: 0 0 0 0; margin-bottom: 1; }
.heading-title {
    color: #9999ee;
    text-style: bold;
    width: 100%;
}
.heading-subtitle { color: #555577; width: 100%; }
Rule { margin: 0; background: #2a2a4a; color: #2a2a4a; }

/* ── Outer tabs (main nav) ── */
TabbedContent { height: 1fr; background: #0d0d0d; }
TabbedContent > TabPane { padding: 1 2; background: #0d0d0d; }
Tab { color: #888; }
Tab.-active { color: #9999ee; text-style: bold; }

/* ── Data tables ── */
DataTable {
    background: #0d0d0d;
    border: solid #2a2a4a;
    height: 1fr;
}
DataTable > .datatable--header {
    background: #1a1a2e;
    color: #9999dd;
    text-style: bold;
}
DataTable > .datatable--cursor { background: #2a2a4a; color: #ffffff; }
DataTable > .datatable--even-row { background: #0f0f1e; }

/* ── Allocation tab ── */
#allocation-scroll {
    height: 1fr;
    padding: 0 1;
    background: #0d0d0d;
}
.alloc-bar-widget {
    height: 1;
    margin: 0 0 1 0;
}

/* ── Last updated bar ── */
#status-bar {
    height: 1;
    color: #333355;
    padding: 0 2;
    background: #0a0a1a;
}
"""

# ── App ───────────────────────────────────────────────────────────────────────

class ZerodhaApp(App):
    TITLE = "Zerodha Portfolio"
    CSS   = CSS
    BINDINGS = [
        ("r", "refresh", "Refresh"),
        ("q", "quit",    "Quit"),
    ]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)

        # ── Top summary bar ──────────────────────────────────────────
        with Horizontal(id="summary-bar"):
            yield SummaryCard("card-invested",  "INVESTED")
            yield SummaryCard("card-current",   "CURRENT")
            yield SummaryCard("card-pnl",       "TOTAL P&L")
            yield SummaryCard("card-return",    "RETURN")
            yield SummaryCard("card-positions", "POSITIONS")
            yield Static("", id="market-pill")

        # ── Main tabs ────────────────────────────────────────────────
        with TabbedContent(initial="tab-holdings", id="main-tabs"):

            # ── Holdings ──────────────────────────────────────────────
            with TabPane("  Holdings  ", id="tab-holdings"):
                yield ScreenHeading("Holdings", "Your equity & ETF portfolio")
                yield DataTable(id="holdings-table", cursor_type="row", zebra_stripes=True)

            # ── Orders ────────────────────────────────────────────────
            with TabPane("  Orders  ", id="tab-orders"):
                yield ScreenHeading("Orders", "Today's executed and pending orders")
                yield DataTable(id="orders-table", cursor_type="row", zebra_stripes=True)

            # ── Allocation ────────────────────────────────────────────
            with TabPane("  Allocation  ", id="tab-allocation"):
                yield ScreenHeading("Allocation", "Portfolio weight by current value")
                yield ScrollableContainer(id="allocation-scroll")

        yield Label("", id="status-bar")
        yield Footer()

    # ── Lifecycle ──────────────────────────────────────────────────────────────

    def on_mount(self) -> None:
        self._init_tables()
        self._refresh_market_pill()
        self.action_refresh()
        self.set_interval(30, self.action_refresh)

    def _init_tables(self) -> None:
        self.query_one("#holdings-table", DataTable).add_columns(
            "Symbol", "Exchange", "Qty", "Avg Cost", "LTP", "P&L", "Return %", "Value"
        )
        self.query_one("#orders-table", DataTable).add_columns(
            "Time", "Symbol", "Type", "Qty", "Price", "Status"
        )

    def _refresh_market_pill(self) -> None:
        text, cls = market_status()
        try:
            pill = self.query_one("#market-pill", Static)
            pill.update(f" ● {text} ")
            pill.set_classes(cls)
        except NoMatches:
            pass

    # ── Data refresh ───────────────────────────────────────────────────────────

    @work(thread=True)
    def action_refresh(self) -> None:
        try:
            data = get_live_data()
            self.call_from_thread(self._apply, data)
        except FileNotFoundError:
            self.call_from_thread(
                self._set_status,
                " [#ff5252]✗  .access_token missing — run: python3 auth.py[/]"
            )
        except ModuleNotFoundError:
            self.call_from_thread(
                self._set_status,
                " [#ff5252]✗  auth.py not found — make sure it is in the same folder as dashboard.py[/]"
            )
        except RuntimeError as e:
            self.call_from_thread(
                self._set_status,
                f" [#ff5252]✗  Config error: {e}[/]"
            )
        except Exception as e:
            self.call_from_thread(
                self._set_status,
                f" [#ff5252]✗  Kite API error: {e}[/]"
            )

    def _set_status(self, msg: str) -> None:
        try:
            self.query_one("#status-bar", Label).update(msg)
        except NoMatches:
            pass

    def _apply(self, data: dict) -> None:
        self._populate_holdings(data.get("holdings", []))
        self._populate_orders(data.get("orders", []))
        self._populate_allocation(data.get("holdings", []))
        self._update_summary(data.get("holdings", []))
        self._refresh_market_pill()
        now = datetime.now().strftime("%H:%M:%S")
        try:
            self.query_one("#status-bar", Label).update(
                f" ↻  Last refreshed {now}  ·  Auto-refresh every 30s"
            )
        except NoMatches:
            pass

    # ── Populate holdings ──────────────────────────────────────────────────────

    def _populate_holdings(self, holdings: list) -> None:
        t = self.query_one("#holdings-table", DataTable)
        t.clear()
        for h in holdings:
            pnl   = (h["ltp"] - h["avg"]) * h["qty"]
            pct   = (h["ltp"] - h["avg"]) / h["avg"] * 100
            value = h["ltp"] * h["qty"]
            t.add_row(
                f"[bold]{h['symbol']}[/]",
                h["exchange"],
                str(h["qty"]),
                f"₹{h['avg']:,.2f}",
                f"₹{h['ltp']:,.2f}",
                color_tag(pnl, pnl_str(pnl)),
                color_tag(pct, pct_str(pct)),
                f"₹{value:,.0f}",
            )

    # ── Populate orders ────────────────────────────────────────────────────────

    def _populate_orders(self, orders: list) -> None:
        t = self.query_one("#orders-table", DataTable)
        t.clear()
        for o in orders:
            t_col = "#00e676" if o["type"]   == "BUY"      else "#ff5252"
            s_col = "#00e676" if o["status"] == "COMPLETE" else "#ffab40"
            t.add_row(
                str(o["time"])[:8] or "—",
                f"[bold]{o['symbol']}[/]",
                f"[{t_col}]{o['type']}[/]",
                str(o["qty"]),
                f"₹{float(o['price']):,.2f}",
                f"[{s_col}]{o['status']}[/]",
            )

    # ── Populate allocation ────────────────────────────────────────────────────

    def _populate_allocation(self, holdings: list) -> None:
        scroll = self.query_one("#allocation-scroll", ScrollableContainer)
        scroll.remove_children()
        if not holdings:
            return
        total = sum(h["ltp"] * h["qty"] for h in holdings) or 1
        sorted_h = sorted(holdings, key=lambda h: h["ltp"] * h["qty"], reverse=True)
        for h in sorted_h:
            val = h["ltp"] * h["qty"]
            pct = val / total * 100
            scroll.mount(AllocationBar(h["symbol"], pct, val))

    # ── Update summary cards ───────────────────────────────────────────────────

    def _update_summary(self, holdings: list) -> None:
        if not holdings:
            return
        invested = sum(h["avg"] * h["qty"] for h in holdings)
        current  = sum(h["ltp"] * h["qty"] for h in holdings)
        pnl      = current - invested
        ret      = pnl / invested * 100 if invested else 0

        self.query_one("#card-invested",  SummaryCard).set_value(f"₹{invested:,.0f}")
        self.query_one("#card-current",   SummaryCard).set_value(f"₹{current:,.0f}")
        self.query_one("#card-pnl",       SummaryCard).set_value(pnl_str(pnl),  "positive" if pnl >= 0 else "negative")
        self.query_one("#card-return",    SummaryCard).set_value(pct_str(ret),   "positive" if ret >= 0 else "negative")
        self.query_one("#card-positions", SummaryCard).set_value(str(len(holdings)))


if __name__ == "__main__":
    ZerodhaApp().run()