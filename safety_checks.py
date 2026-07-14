"""
safety_checks.py

Contract safety and holder-concentration checks via GoPlus Security's free
API (no API key required for the public endpoints used here).

  - EVM chains: GET https://api.gopluslabs.io/api/v1/token_security/{chain_id}?contract_addresses={address}
  - Solana:     GET https://api.gopluslabs.io/api/v1/solana/token_security?contract_addresses={address}

GoPlus chain_id values used here (see https://docs.gopluslabs.io for the full list):
  ethereum = 1, bsc = 56, base = 8453

Returns a normalized dict (see `_parse_security_evm` / `_parse_security_solana`)
so funnel.py doesn't need to know about the differences between EVM and
Solana response shapes.

NOTE: GoPlus is a third-party API and its exact field names have shifted
over time (their EVM and Solana responses use different schemas). This
module is defensive about missing fields, but if GoPlus changes their
response format again, print(security_data['raw']) is your friend for
debugging - it's included in every parsed result.
"""

import requests

GOPLUS_BASE = "https://api.gopluslabs.io/api/v1"
REQUEST_TIMEOUT = 15

# DexScreener chain id -> GoPlus numeric chain_id, for EVM chains only.
EVM_CHAIN_IDS = {
    "ethereum": "1",
    "bsc": "56",
    "base": "8453",
}


def _to_float(val, default=0.0):
    try:
        if val is None or val == "":
            return default
        return float(val)
    except (TypeError, ValueError):
        return default


def _to_int_or_none(val):
    try:
        if val is None or val == "":
            return None
        return int(float(val))
    except (TypeError, ValueError):
        return None


def _status_true(field):
    """GoPlus solana fields are often {'status': '1'|'0', ...}; EVM fields are '1'/'0' strings."""
    if isinstance(field, dict):
        return str(field.get("status")) == "1"
    return str(field) == "1"


def get_token_security(chain, address):
    """
    Fetch and normalize GoPlus token security data for one token.
    Returns a dict (see _parse_security_evm/_parse_security_solana) or None
    if the lookup failed or returned no data for this address.
    """
    chain = chain.lower()

    if chain == "solana":
        url = f"{GOPLUS_BASE}/solana/token_security"
        addr_key = address
    elif chain in EVM_CHAIN_IDS:
        url = f"{GOPLUS_BASE}/token_security/{EVM_CHAIN_IDS[chain]}"
        addr_key = address.lower()
    else:
        print(f"[safety_checks] No GoPlus chain_id mapping for chain '{chain}' - skipping safety check")
        return None

    try:
        resp = requests.get(url, params={"contract_addresses": addr_key}, timeout=REQUEST_TIMEOUT)
    except requests.RequestException as e:
        print(f"[safety_checks] Request error for {chain}:{address}: {e}")
        return None

    if resp.status_code == 429:
        print(f"[safety_checks] GoPlus rate-limited (429) for {chain}:{address}")
        return None
    if resp.status_code != 200:
        print(f"[safety_checks] GoPlus returned HTTP {resp.status_code} for {chain}:{address}")
        return None

    try:
        data = resp.json()
    except ValueError:
        print(f"[safety_checks] GoPlus returned non-JSON body for {chain}:{address}")
        return None

    if str(data.get("code")) not in ("1", "0", "None") and data.get("code") not in (1, 0, None):
        # GoPlus uses code=1 for success; be lenient and just log unexpected codes.
        pass

    result = data.get("result")
    if not isinstance(result, dict) or not result:
        return None

    token_data = result.get(addr_key)
    if token_data is None:
        # Fall back to a case-insensitive key match.
        for k, v in result.items():
            if k.lower() == addr_key.lower():
                token_data = v
                break

    if not token_data:
        return None

    if chain == "solana":
        return _parse_security_solana(token_data)
    return _parse_security_evm(token_data)


def _top10_from_holders(holders):
    if not isinstance(holders, list) or not holders:
        return None
    try:
        sorted_holders = sorted(holders, key=lambda h: _to_float(h.get("percent")), reverse=True)
        total = sum(_to_float(h.get("percent")) for h in sorted_holders[:10])
        return total * 100  # GoPlus reports percent as a 0-1 fraction
    except Exception:
        return None


def _parse_security_evm(token_data):
    is_honeypot = token_data.get("is_honeypot") == "1"
    is_mintable = token_data.get("is_mintable") == "1"
    cannot_sell_all = token_data.get("cannot_sell_all") == "1"
    owner_change_balance = token_data.get("owner_change_balance") == "1"
    hidden_owner = token_data.get("hidden_owner") == "1"
    can_take_back_ownership = token_data.get("can_take_back_ownership") == "1"
    trading_cooldown = token_data.get("trading_cooldown") == "1"
    is_proxy = token_data.get("is_proxy") == "1"
    is_open_source = token_data.get("is_open_source") == "1"

    buy_tax = _to_float(token_data.get("buy_tax"), 0.0)
    sell_tax = _to_float(token_data.get("sell_tax"), 0.0)

    top10_pct = _top10_from_holders(token_data.get("holders"))
    if top10_pct is None:
        # Some responses expose an aggregate figure instead of a holder list.
        raw = token_data.get("top_10_holder_rate")
        top10_pct = _to_float(raw, 0.0) * 100 if raw is not None else 0.0

    # holder_count is a plain integer-as-string field on EVM responses, e.g. "57472".
    holder_count = _to_int_or_none(token_data.get("holder_count"))
    if holder_count is None:
        holders_list = token_data.get("holders")
        if isinstance(holders_list, list) and holders_list:
            holder_count = len(holders_list)  # fallback: only reflects the returned sample, not the true total

    return {
        "chain_type": "evm",
        "is_honeypot": is_honeypot,
        "is_mintable": is_mintable,
        "cannot_sell_all": cannot_sell_all,
        "owner_balance_control": owner_change_balance or hidden_owner or can_take_back_ownership,
        "trading_cooldown": trading_cooldown,
        "is_proxy": is_proxy,
        "is_open_source": is_open_source,
        "buy_tax": buy_tax,
        "sell_tax": sell_tax,
        "top10_holder_pct": top10_pct,
        "holder_count": holder_count,
        "raw": token_data,
    }


def _parse_security_solana(token_data):
    is_mintable = _status_true(token_data.get("mintable"))
    is_freezable = _status_true(token_data.get("freezable"))
    balance_mutable = _status_true(token_data.get("balance_mutable_authority"))
    closable = _status_true(token_data.get("closable"))
    transfer_fee_upgradable = _status_true(token_data.get("transfer_fee_upgradable"))

    top10_pct = None
    rate = token_data.get("top10_holder_rate") or token_data.get("top_10_holder_rate")
    if rate is not None:
        top10_pct = _to_float(rate) * 100
    else:
        top10_pct = _top10_from_holders(token_data.get("holders"))
    if top10_pct is None:
        top10_pct = 0.0

    # GoPlus's Solana schema has changed field names before; try the most
    # likely field names in order, then fall back to counting the returned
    # holders list (which may only be a top-N sample, not the true total).
    holder_count = (
        _to_int_or_none(token_data.get("holder_count"))
        or _to_int_or_none(token_data.get("holders_count"))
    )
    if holder_count is None:
        holders_list = token_data.get("holders")
        if isinstance(holders_list, list) and holders_list:
            holder_count = len(holders_list)

    return {
        "chain_type": "solana",
        # Honeypot / cannot-sell-all are EVM-specific concepts; Solana's closest
        # equivalents are mint/freeze/balance-mutable authorities below.
        "is_honeypot": False,
        "is_mintable": is_mintable,
        "cannot_sell_all": False,
        "owner_balance_control": balance_mutable or is_freezable or closable or transfer_fee_upgradable,
        "trading_cooldown": False,
        "is_proxy": False,
        "is_open_source": None,
        "buy_tax": 0.0,
        "sell_tax": 0.0,
        "top10_holder_pct": top10_pct,
        "holder_count": holder_count,
        "raw": token_data,
    }
