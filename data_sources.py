"""
data_sources.py

Free, no-API-key data sources used to discover candidate coins and pull
their market data:

  - DexScreener (https://docs.dexscreener.com/api/reference)
      * GET /token-profiles/latest/v1   -> newly-profiled tokens
      * GET /token-boosts/latest/v1     -> tokens recently boosted (paid promo,
                                            still a useful "someone cares about
                                            this" signal)
      * GET /token-boosts/top/v1        -> tokens with the most active boosts
      * GET /tokens/v1/{chainId}/{addr1,addr2,...} -> market data for up to 30
                                            token addresses at once

  - CoinGecko (https://www.coingecko.com/en/api/documentation)
      * GET /api/v3/search/trending     -> currently trending, more established
                                            coins. Free tier is rate-limited
                                            hard, so we only look up a handful
                                            per scan and back off immediately
                                            on a 429.

All functions here fail soft: on any network error, bad status code, or
unparsable body they print a short diagnostic and return an empty list /
None, rather than raising, so a hiccup in one source doesn't kill the scan.
"""

import time
import requests

DEXSCREENER_BASE = "https://api.dexscreener.com"
COINGECKO_BASE = "https://api.coingecko.com/api/v3"
REQUEST_TIMEOUT = 15

# CoinGecko platform slugs -> DexScreener chainId values, for the chains
# this bot supports. Extend this if you add more chains to CHAINS in .env.
COINGECKO_PLATFORM_TO_DEXSCREENER_CHAIN = {
    "ethereum": "ethereum",
    "binance-smart-chain": "bsc",
    "base": "base",
    "solana": "solana",
}


def _safe_get(url, params=None):
    try:
        return requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
    except requests.RequestException as e:
        print(f"[data_sources] Request error for {url}: {e}")
        return None


def get_token_profiles_latest():
    """DexScreener: latest token profiles (new/updated tokens across chains)."""
    resp = _safe_get(f"{DEXSCREENER_BASE}/token-profiles/latest/v1")
    if resp is None:
        return []
    if resp.status_code != 200:
        print(f"[data_sources] token-profiles/latest/v1 returned HTTP {resp.status_code}")
        return []
    try:
        data = resp.json()
    except ValueError:
        print("[data_sources] token-profiles/latest/v1 returned non-JSON body")
        return []
    return data if isinstance(data, list) else []


def get_token_boosts_latest():
    """DexScreener: most recently boosted tokens."""
    resp = _safe_get(f"{DEXSCREENER_BASE}/token-boosts/latest/v1")
    if resp is None:
        return []
    if resp.status_code != 200:
        print(f"[data_sources] token-boosts/latest/v1 returned HTTP {resp.status_code}")
        return []
    try:
        data = resp.json()
    except ValueError:
        print("[data_sources] token-boosts/latest/v1 returned non-JSON body")
        return []
    return data if isinstance(data, list) else []


def get_token_boosts_top():
    """DexScreener: tokens with the most active boosts right now."""
    resp = _safe_get(f"{DEXSCREENER_BASE}/token-boosts/top/v1")
    if resp is None:
        return []
    if resp.status_code != 200:
        print(f"[data_sources] token-boosts/top/v1 returned HTTP {resp.status_code}")
        return []
    try:
        data = resp.json()
    except ValueError:
        print("[data_sources] token-boosts/top/v1 returned non-JSON body")
        return []
    return data if isinstance(data, list) else []


def get_coingecko_trending(limit=5):
    """
    CoinGecko /search/trending.

    CoinGecko's free tier is strict about rate limits. We only ever ask for
    a handful of trending coins per scan (`limit`), and if we get a 429 we
    back off immediately for this scan (return what we have / empty) rather
    than retrying in a loop.
    """
    resp = _safe_get(f"{COINGECKO_BASE}/search/trending")
    if resp is None:
        return []

    if resp.status_code == 429:
        print("[data_sources] CoinGecko rate-limited (HTTP 429). Backing off, "
              "skipping trending coins for this scan.")
        return []

    if resp.status_code != 200:
        print(f"[data_sources] CoinGecko /search/trending returned HTTP {resp.status_code}")
        return []

    try:
        data = resp.json()
    except ValueError:
        print("[data_sources] CoinGecko /search/trending returned non-JSON body")
        return []

    coins = (data.get("coins") or [])[:limit]
    results = []
    for c in coins:
        item = c.get("item", {}) if isinstance(c, dict) else {}
        results.append({
            "id": item.get("id"),
            "symbol": item.get("symbol"),
            "name": item.get("name"),
            "platforms": item.get("platforms") or {},
        })
    return results


def get_market_data(chain, address):
    """
    DexScreener /tokens/v1/{chain}/{address} for a single token.
    Returns the highest-liquidity pair dict for that token, or None.
    """
    url = f"{DEXSCREENER_BASE}/tokens/v1/{chain}/{address}"
    resp = _safe_get(url)
    if resp is None:
        return None
    if resp.status_code != 200:
        # 404 is common/expected here (token not indexed / bad address), don't spam logs
        if resp.status_code != 404:
            print(f"[data_sources] tokens/v1/{chain}/{address} returned HTTP {resp.status_code}")
        return None
    try:
        data = resp.json()
    except ValueError:
        return None
    if not isinstance(data, list) or len(data) == 0:
        return None

    def liq_usd(pair):
        return (pair.get("liquidity") or {}).get("usd") or 0

    return max(data, key=liq_usd)


def get_market_data_batch(chain, addresses, chunk_size=30, pause_seconds=0.25):
    """
    DexScreener /tokens/v1/{chain}/{addr1,addr2,...} supports up to 30
    comma-separated addresses per call. Returns a dict keyed by lowercased
    address -> best (highest-liquidity) pair for that address.
    """
    results = {}
    addresses = [a for a in addresses if a]
    for i in range(0, len(addresses), chunk_size):
        chunk = addresses[i:i + chunk_size]
        url = f"{DEXSCREENER_BASE}/tokens/v1/{chain}/{','.join(chunk)}"
        resp = _safe_get(url)
        if resp is None:
            continue
        if resp.status_code != 200:
            print(f"[data_sources] batch tokens/v1/{chain} returned HTTP {resp.status_code}")
            continue
        try:
            data = resp.json()
        except ValueError:
            continue
        if not isinstance(data, list):
            continue

        for pair in data:
            base = pair.get("baseToken") or {}
            addr = (base.get("address") or "").lower()
            if not addr:
                continue
            liq_usd = (pair.get("liquidity") or {}).get("usd") or 0
            existing = results.get(addr)
            existing_liq = (existing.get("liquidity") or {}).get("usd") or 0 if existing else -1
            if existing is None or liq_usd > existing_liq:
                results[addr] = pair

        if i + chunk_size < len(addresses):
            time.sleep(pause_seconds)

    return results
