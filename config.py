"""
config.py

Loads settings from a .env file and exposes them as module-level constants.

IMPORTANT (Pydroid 3 / mobile gotcha):
Pydroid 3 can launch a script with a working directory that is NOT the
folder the script lives in. A bare `load_dotenv()` call looks for a `.env`
in the *current working directory*, which silently fails in that case and
falls back to empty/placeholder values. Those placeholder values then cause
confusing 404 errors from the Telegram API much later, with no obvious
cause.

To avoid this, we always build an ABSOLUTE path to `.env` based on this
file's own location (`os.path.dirname(os.path.abspath(__file__))`), not on
whatever directory the process happened to start in. The same fix is
applied to the seen-tokens JSON file path.
"""

import os
from dotenv import load_dotenv

# Absolute path to the folder this file lives in, regardless of the
# process's current working directory.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(BASE_DIR, ".env")

load_dotenv(ENV_PATH)


def _get_str(name, default=""):
    val = os.getenv(name)
    return val if val is not None and val != "" else default


def _get_float(name, default):
    val = os.getenv(name)
    if val is None or val == "":
        return default
    try:
        return float(val)
    except ValueError:
        print(f"[config] Warning: {name}='{val}' is not a valid number, using default {default}")
        return default


def _get_int(name, default):
    val = os.getenv(name)
    if val is None or val == "":
        return default
    try:
        return int(val)
    except ValueError:
        print(f"[config] Warning: {name}='{val}' is not a valid integer, using default {default}")
        return default


# --- Telegram credentials ---
TELEGRAM_BOT_TOKEN = _get_str("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = _get_str("TELEGRAM_CHAT_ID", "")

# --- Screening thresholds (Stage 1 / Stage 2) ---
MIN_MARKET_CAP = _get_float("MIN_MARKET_CAP", 300000)          # USD
MIN_VOLUME_MCAP_RATIO = _get_float("MIN_VOLUME_MCAP_RATIO", 0.10)  # 24h volume / market cap
MIN_AGE_DAYS = _get_float("MIN_AGE_DAYS", 2)                    # pair age in days
MIN_LIQUIDITY = _get_float("MIN_LIQUIDITY", 10000)              # USD
MAX_TOP10_HOLDER_PCT = _get_float("MAX_TOP10_HOLDER_PCT", 50)   # percent, e.g. 50 == 50%

# --- Chains to scan (must match DexScreener chainId values) ---
_chains_raw = _get_str("CHAINS", "ethereum,bsc,base,solana")
CHAINS = [c.strip().lower() for c in _chains_raw.split(",") if c.strip()]

# --- Polling ---
POLL_INTERVAL_SECONDS = _get_int("POLL_INTERVAL_SECONDS", 900)

# --- Local state file (absolute path, same rationale as .env above) ---
SEEN_TOKENS_FILE = os.path.join(BASE_DIR, "seen_tokens.json")


def _mask(s, head=6, tail=4):
    """Mask a secret for safe printing: show only first `head` and last `tail` chars."""
    if not s:
        return "(EMPTY - CHECK YOUR .env FILE)"
    if len(s) <= head + tail:
        return "*" * len(s)
    return f"{s[:head]}...{s[-tail:]}"


def print_startup_banner():
    """Print a masked summary of loaded config so misconfiguration is obvious immediately."""
    print("=" * 60)
    print("Crypto Screener Bot - Configuration")
    print("-" * 60)
    print(f"  .env path checked : {ENV_PATH}")
    print(f"  .env file found?  : {os.path.exists(ENV_PATH)}")
    print(f"  Bot token (masked): {_mask(TELEGRAM_BOT_TOKEN)}")
    print(f"  Chat ID (masked)  : {_mask(TELEGRAM_CHAT_ID, head=3, tail=3)}")
    print(f"  Chains to scan    : {CHAINS}")
    print(f"  Min market cap    : ${MIN_MARKET_CAP:,.0f}")
    print(f"  Min vol/mcap ratio: {MIN_VOLUME_MCAP_RATIO:.2%}")
    print(f"  Min pair age      : {MIN_AGE_DAYS} days")
    print(f"  Min liquidity     : ${MIN_LIQUIDITY:,.0f}")
    print(f"  Max top10 holders : {MAX_TOP10_HOLDER_PCT}%")
    print(f"  Poll interval     : {POLL_INTERVAL_SECONDS}s")
    print(f"  Seen-tokens file  : {SEEN_TOKENS_FILE}")
    print("=" * 60)
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("!! WARNING: TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID is empty.")
        print("!! Check that a '.env' file exists next to this script and")
        print("!! contains real values (see .env.example / README.md).")
        print("=" * 60)
