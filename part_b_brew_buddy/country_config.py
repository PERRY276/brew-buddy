"""Bonus: Multi-country market overlay (India vs Dubai) without duplicating KB or core logic."""

import json
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parent / "config_countries.json"


def load_market_context(country_code: str = "IN") -> str:
    """Build a compact market overlay string injected only for country-specific rules."""
    with open(CONFIG_PATH, encoding="utf-8") as f:
        markets = json.load(f)
    cfg = markets.get(country_code.upper(), markets["IN"])
    prices = cfg["prices"]
    sym = cfg["currency_symbol"]
    lines = [
        f"ACTIVE MARKET: {cfg['country_name']} ({cfg['currency']})",
        f"DELIVERY: {cfg['delivery_sla']}",
        (
            f"SHIPPING: Free above {sym}{cfg['free_shipping_threshold']}, "
            f"else {sym}{cfg['shipping_fee']}. "
            f"COD fee: {sym}{cfg['cod_fee']}."
        ),
        (
            f"PRICES: Classic Cold Brew 6-pack {sym}{prices['classic_cold_brew_6pk']}, "
            f"Hazelnut Cold Brew 6-pack {sym}{prices['hazelnut_cold_brew_6pk']}, "
            f"Beans 250g {sym}{prices['beans_250g']}, "
            f"Instant 100g {sym}{prices['instant_100g']}."
        ),
        f"SUPPORT: {cfg['support_channel']}",
    ]
    if "reply_language_instruction" in cfg:
        lines.append(f"LANGUAGE: {cfg['reply_language_instruction']}")
    return "\n".join(lines)
