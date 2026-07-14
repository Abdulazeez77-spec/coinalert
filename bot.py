"""
bot.py

Main entry point. Orchestrates one full scan pass:

  1. Gather candidate (chain, address) pairs from DexScreener (new profiles +
     boosted tokens) and CoinGecko (trending), filtered to the chains you
     configured.
  2. Pull market data per candidate from DexScreener.
  3. Run Stage 1 (automated market checks).
  4. For Stage-1 survivors, run Stage 2 (GoPlus contract/holder safety checks).
  5. For Stage-2 survivors, send a Telegram alert that also includes the
     Stage 3 manual-check reminders.
  6. Record every alerted (and every stage-2-failed) token in a local JSON
     file so we don't repeat ourselves on the next scan.

Run modes:
  python bot.py         -> loop forever, scanning every POLL_INTERVAL_SECONDS
  python bot.py --once  -> run a single scan pass and exit (good for testing,
                            or for running via cron/Termux/Tasker instead of
                            an infinite loop)
"""

import argparse
import json
import os
import time

import config
import data_sources
import safety_checks
import funnel
import telegram_sender


COINGECKO_PLATFORM_TO_DEXSCREENER_CHAIN = data_sources.COINGECKO_PLATFORM_TO_DEXSCREENER_CHAIN


def load_seen(path):
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (ValueError, OSError) as e:
        print(f"[bot] Warning: could not read seen-tokens file ({e}). Starting with an empty list.")
        return {}


def save_seen(path, seen):
    try:
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(seen, f, indent=2, sort_keys=True)
        os.replace(tmp_path, path)
    except OSError as e:
        print(f"[bot] Warning: could not write seen-tokens file: {e}")


def gather_candidates(chains_allowed, coingecko_limit=5):
    """
    Returns a list of dicts: {chain, address, sources: set[str]}
    Deduplicated across all sources by (chain, lowercased address).
    """
    candidates = {}

    def add(chain, address, source):
        if not chain or not address:
            return
        chain = str(chain).lower()
        if chain not in chains_allowed:
            return
        key = (chain, str(address).lower())
        if key not in candidates:
            candidates[key] = {"chain": chain, "address": address, "sources": set()}
        candidates[key]["sources"].add(source)

    for item in data_sources.get_token_profiles_latest():
        add(item.get("chainId"), item.get("tokenAddress"), "dexscreener_profile")

    for item in data_sources.get_token_boosts_latest():
        add(item.get("chainId"), item.get("tokenAddress"), "dexscreener_boost_latest")

    for item in data_sources.get_token_boosts_top():
        add(item.get("chainId"), item.get("tokenAddress"), "dexscreener_boost_top")

    for coin in data_sources.get_coingecko_trending(limit=coingecko_limit):
        platforms = coin.get("platforms") or {}
        for platform_name, address in platforms.items():
            dex_chain = COINGECKO_PLATFORM_TO_DEXSCREENER_CHAIN.get(platform_name)
            if dex_chain and address:
                add(dex_chain, address, "coingecko_trending")

    return list(candidates.values())


def compute_age_days(pair_created_at_ms):
    if not pair_created_at_ms:
        return None
    now_ms = time.time() * 1000
    age_ms = now_ms - pair_created_at_ms
    if age_ms < 0:
        return 0.0
    return age_ms / (1000 * 60 * 60 * 24)


def normalize_market_data(pair):
    """Turn a raw DexScreener pair object into the flat shape funnel.py expects."""
    if not pair:
        return None
    market_cap = pair.get("marketCap") or pair.get("fdv") or 0
    volume_24h = (pair.get("volume") or {}).get("h24") or 0
    liquidity_usd = (pair.get("liquidity") or {}).get("usd") or 0
    age_days = compute_age_days(pair.get("pairCreatedAt"))
    price_usd = pair.get("priceUsd")
    base = pair.get("baseToken") or {}

    return {
        "market_cap": market_cap,
        "volume_24h": volume_24h,
        "liquidity_usd": liquidity_usd,
        "age_days": age_days,
        "price_usd": price_usd,
        "name": base.get("name"),
        "symbol": base.get("symbol"),
        "url": pair.get("url"),
    }


def run_scan():
    cfg = {
        "MIN_MARKET_CAP": config.MIN_MARKET_CAP,
        "MIN_VOLUME_MCAP_RATIO": config.MIN_VOLUME_MCAP_RATIO,
        "MIN_AGE_DAYS": config.MIN_AGE_DAYS,
        "MIN_LIQUIDITY": config.MIN_LIQUIDITY,
        "MAX_TOP10_HOLDER_PCT": config.MAX_TOP10_HOLDER_PCT,
    }

    seen = load_seen(config.SEEN_TOKENS_FILE)
    chains_allowed = set(config.CHAINS)

    print(f"[bot] Scanning chains: {sorted(chains_allowed)}")
    candidates = gather_candidates(chains_allowed)
    print(f"[bot] Found {len(candidates)} unique candidate token(s) across all sources.")

    new_candidates = [
        c for c in candidates
        if f"{c['chain']}:{c['address'].lower()}" not in seen
    ]
    print(f"[bot] {len(new_candidates)} candidate(s) not seen before; checking those.")

    stage1_pass = 0
    stage2_pass = 0
    alerts_sent = 0

    for cand in new_candidates:
        chain = cand["chain"]
        address = cand["address"]
        key = f"{chain}:{address.lower()}"

        pair = data_sources.get_market_data(chain, address)
        market_data = normalize_market_data(pair)
        if market_data is None:
            # No indexed market data yet - don't mark as seen, it may appear later.
            continue

        ok1, reasons1 = funnel.check_stage1(market_data, cfg)
        if not ok1:
            # Don't mark as permanently seen - market cap/volume/liquidity/age
            # change over time, so a coin that fails today might pass later.
            continue
        stage1_pass += 1

        security_data = safety_checks.get_token_security(chain, address)
        ok2, reasons2 = funnel.check_stage2(security_data, cfg)
        if not ok2:
            print(f"[bot] {market_data.get('symbol') or address} failed Stage 2: {reasons2}")
            # Contract-level flags rarely change for the better, so we DO
            # mark these as seen to avoid re-querying GoPlus every scan.
            seen[key] = {
                "status": "failed_stage2",
                "reasons": reasons2,
                "checked_at": time.time(),
            }
            continue
        stage2_pass += 1

        name = market_data.get("name") or "Unknown"
        symbol = market_data.get("symbol") or "?"
        coin_info = {
            "name": name,
            "symbol": symbol,
            "chain": chain,
            "address": address,
            "url": market_data.get("url"),
        }
        stage3_lines = funnel.stage3_reminder_text(name)
        message = telegram_sender.build_alert_message(coin_info, market_data, security_data, stage3_lines)

        sent = telegram_sender.send_telegram_message(
            config.TELEGRAM_BOT_TOKEN, config.TELEGRAM_CHAT_ID, message
        )
        if sent:
            alerts_sent += 1
            seen[key] = {
                "status": "alerted",
                "name": name,
                "symbol": symbol,
                "alerted_at": time.time(),
            }
            print(f"[bot] Alert sent for {name} ({symbol}) on {chain}.")
        else:
            print(f"[bot] Failed to send alert for {name} ({symbol}); will retry next scan.")

    save_seen(config.SEEN_TOKENS_FILE, seen)
    print(f"[bot] Scan complete. Stage1 pass: {stage1_pass} | "
          f"Stage2 pass: {stage2_pass} | Alerts sent: {alerts_sent}")


def main():
    parser = argparse.ArgumentParser(description="Crypto coin screener -> Telegram alert bot")
    parser.add_argument("--once", action="store_true", help="Run a single scan pass and exit")
    args = parser.parse_args()

    config.print_startup_banner()

    if args.once:
        run_scan()
        return

    while True:
        try:
            run_scan()
        except Exception as e:
            # Never let one bad scan kill the whole loop.
            print(f"[bot] Unexpected error during scan: {e}")
        print(f"[bot] Sleeping {config.POLL_INTERVAL_SECONDS}s until next scan...")
        try:
            time.sleep(config.POLL_INTERVAL_SECONDS)
        except KeyboardInterrupt:
            print("[bot] Stopped by user.")
            break


if __name__ == "__main__":
    main()
