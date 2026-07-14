"""
funnel.py

The 3-stage screening funnel.

  Stage 1 (automated): market cap floor, volume/mcap ratio floor,
                        minimum age, liquidity floor.
  Stage 2 (automated): contract safety flags (honeypot / mintable /
                        owner-balance-control) + top-10 holder concentration.
  Stage 3 (MANUAL, cannot be automated): real product? scam/rug search?
                        genuine social engagement? These are returned as
                        plain reminder text to include in every alert -
                        this module never tries to answer them itself.

check_stage1 / check_stage2 return (passed: bool, reasons: list[str]).
`reasons` is the list of *failure* reasons (empty list = passed).
"""

MARKET_CAP_KEYS = ("MIN_MARKET_CAP", "MIN_VOLUME_MCAP_RATIO", "MIN_AGE_DAYS",
                    "MIN_LIQUIDITY", "MAX_TOP10_HOLDER_PCT")


def check_stage1(market_data, cfg):
    """
    market_data: dict with keys market_cap, volume_24h, liquidity_usd, age_days
    cfg: dict with MIN_MARKET_CAP, MIN_VOLUME_MCAP_RATIO, MIN_AGE_DAYS, MIN_LIQUIDITY
    """
    reasons = []

    market_cap = market_data.get("market_cap") or 0
    volume_24h = market_data.get("volume_24h") or 0
    liquidity = market_data.get("liquidity_usd") or 0
    age_days = market_data.get("age_days")

    if market_cap < cfg["MIN_MARKET_CAP"]:
        reasons.append(f"market cap ${market_cap:,.0f} is below floor ${cfg['MIN_MARKET_CAP']:,.0f}")

    ratio = (volume_24h / market_cap) if market_cap > 0 else 0
    if ratio < cfg["MIN_VOLUME_MCAP_RATIO"]:
        reasons.append(
            f"24h volume/mcap ratio {ratio:.2%} is below floor {cfg['MIN_VOLUME_MCAP_RATIO']:.2%}"
        )

    if age_days is None:
        reasons.append("pair age is unknown (missing pairCreatedAt)")
    elif age_days < cfg["MIN_AGE_DAYS"]:
        reasons.append(f"pair age {age_days:.2f} days is below floor {cfg['MIN_AGE_DAYS']} days")

    if liquidity < cfg["MIN_LIQUIDITY"]:
        reasons.append(f"liquidity ${liquidity:,.0f} is below floor ${cfg['MIN_LIQUIDITY']:,.0f}")

    return (len(reasons) == 0, reasons)


def check_stage2(security_data, cfg):
    """
    security_data: normalized dict from safety_checks.get_token_security(), or None.
    cfg: dict with MAX_TOP10_HOLDER_PCT
    """
    if security_data is None:
        return (False, ["no security data available from GoPlus (lookup failed or address unrecognized)"])

    reasons = []

    if security_data.get("is_honeypot"):
        reasons.append("flagged as a honeypot (cannot sell)")

    if security_data.get("is_mintable"):
        reasons.append("token supply is mintable (owner/authority can inflate supply)")

    if security_data.get("cannot_sell_all"):
        reasons.append("cannot sell full balance (sell restriction detected)")

    if security_data.get("owner_balance_control"):
        reasons.append("owner/authority can control balances (mint, freeze, hidden owner, or similar)")

    top10 = security_data.get("top10_holder_pct", 0) or 0
    if top10 > cfg["MAX_TOP10_HOLDER_PCT"]:
        reasons.append(
            f"top 10 holders own {top10:.1f}%, above limit {cfg['MAX_TOP10_HOLDER_PCT']}%"
        )

    return (len(reasons) == 0, reasons)


# Stage 3 cannot be automated - these are reminders included as text in
# every alert so the person still does a manual gut-check before acting.
STAGE3_REMINDER_TEMPLATES = [
    "Does {name} have a real product or working demo, not just a website and a whitepaper?",
    'Search "{name} scam" and "{name} rug" and skim the results, including recent posts.',
    "Does social engagement (followers, replies, community chat) look genuine, or bot-driven / bought?",
    "Is the team doxxed, audited, or backed by anyone reputable?",
    "Is liquidity locked, and for how long?",
]


def stage3_reminder_text(name):
    """Returns a list of plain-text manual-check reminders for this coin."""
    safe_name = name or "this token"
    return [tmpl.format(name=safe_name) for tmpl in STAGE3_REMINDER_TEMPLATES]
