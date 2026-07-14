"""
telegram_sender.py

Builds and sends the Telegram alert message.

IMPORTANT: every dynamic string (coin name, symbol, chain, free text) is
HTML-escaped before being inserted into a message sent with parse_mode=HTML.
Coin names/symbols regularly contain characters like < > & (people put all
sorts of garbage in on-chain metadata), and Telegram's HTML parser will
reject the whole message with an HTTP 400 if it sees unescaped angle
brackets or ampersands that don't form a valid tag/entity.

When a send fails, we print the actual response body from Telegram (not
just the status code), since that's the only way to know *why* it failed
(bad chat_id -> "chat not found", bad token -> 404, bad markup -> "can't
parse entities", etc).
"""

import html
import requests

TELEGRAM_API_TEMPLATE = "https://api.telegram.org/bot{token}/sendMessage"
REQUEST_TIMEOUT = 15


def esc(value):
    """HTML-escape a value for safe inclusion in Telegram parse_mode=HTML text."""
    if value is None:
        return ""
    return html.escape(str(value), quote=False)


def esc_attr(value):
    """HTML-escape a value for safe inclusion inside an HTML attribute value (e.g. href=...)."""
    if value is None:
        return ""
    return html.escape(str(value), quote=True)


def build_alert_message(coin_info, market_data, security_data, stage3_lines):
    """
    coin_info: dict with name, symbol, chain, address, url
    market_data: dict with market_cap, volume_24h, liquidity_usd, age_days, price_usd
    security_data: normalized dict from safety_checks (or None)
    stage3_lines: list[str] of manual-check reminders (plain text, will be escaped here)
    """
    name = esc(coin_info.get("name") or "Unknown")
    symbol = esc(coin_info.get("symbol") or "?")
    chain = esc(coin_info.get("chain") or "?")
    address = esc(coin_info.get("address") or "")
    url = coin_info.get("url") or ""

    market_cap = market_data.get("market_cap") or 0
    volume_24h = market_data.get("volume_24h") or 0
    liquidity = market_data.get("liquidity_usd") or 0
    age_days = market_data.get("age_days")
    price_usd = market_data.get("price_usd")

    lines = []
    lines.append(f"\U0001F6A8 <b>Screener Alert: {name} ({symbol})</b>")
    lines.append(f"Chain: {chain}")
    lines.append(f"Contract: <code>{address}</code>")
    if price_usd is not None:
        lines.append(f"Price: ${esc(price_usd)}")
    lines.append(f"Market Cap: ${market_cap:,.0f}")
    lines.append(f"24h Volume: ${volume_24h:,.0f}")
    lines.append(f"Liquidity: ${liquidity:,.0f}")
    if age_days is not None:
        lines.append(f"Pair age: {age_days:.1f} days")

    if security_data:
        holder_count = security_data.get("holder_count")
        if holder_count is not None:
            lines.append(f"Total holders: {holder_count:,}")
        else:
            lines.append("Total holders: unknown (not returned by GoPlus for this token)")

        top10 = security_data.get("top10_holder_pct", 0) or 0
        lines.append(f"Top 10 holders: {top10:.1f}% of supply")
        tax_bits = []
        buy_tax = security_data.get("buy_tax") or 0
        sell_tax = security_data.get("sell_tax") or 0
        if buy_tax:
            tax_bits.append(f"buy tax {buy_tax * 100:.1f}%")
        if sell_tax:
            tax_bits.append(f"sell tax {sell_tax * 100:.1f}%")
        if tax_bits:
            lines.append(", ".join(tax_bits))

    lines.append("")
    lines.append("\u2705 Passed automated market + safety screens (Stage 1 &amp; 2).")
    if url:
        lines.append(f'<a href="{esc_attr(url)}">View chart on DexScreener</a>')

    lines.append("")
    lines.append("\u26A0\uFE0F <b>Before you do anything - manual checks (Stage 3, not automated):</b>")
    for i, reminder in enumerate(stage3_lines, 1):
        lines.append(f"{i}. {esc(reminder)}")

    lines.append("")
    lines.append("<i>This is not financial advice. Screening passed does not mean safe. DYOR.</i>")

    return "\n".join(lines)


def send_telegram_message(bot_token, chat_id, text_html):
    """
    Sends `text_html` (already HTML-escaped/built by build_alert_message) to
    the given chat via the Telegram Bot API. Returns True on success.
    On failure, prints the actual response status + body from Telegram so
    the failure is debuggable, then returns False.
    """
    if not bot_token or not chat_id:
        print("[telegram_sender] Cannot send: TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID is empty. "
              "Check your .env file.")
        return False

    url = TELEGRAM_API_TEMPLATE.format(token=bot_token)
    payload = {
        "chat_id": chat_id,
        "text": text_html,
        "parse_mode": "HTML",
        "disable_web_page_preview": False,
    }

    try:
        resp = requests.post(url, data=payload, timeout=REQUEST_TIMEOUT)
    except requests.RequestException as e:
        print(f"[telegram_sender] Request error sending message: {e}")
        return False

    if resp.status_code != 200:
        print(f"[telegram_sender] Telegram send FAILED - HTTP {resp.status_code}")
        print(f"[telegram_sender] Response body: {resp.text}")
        return False

    return True
