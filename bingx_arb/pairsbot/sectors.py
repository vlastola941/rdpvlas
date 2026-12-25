SECTOR_ORDER = ("L1", "L2", "DeFi", "AI", "Meme", "Payment", "Other")

ASSET_SECTORS = {
    "BTC": "L1",
    "ETH": "L1",
    "SOL": "L1",
    "ADA": "L1",
    "AVAX": "L1",
    "SUI": "L1",
    "NEAR": "L1",
    "APT": "L1",
    "TON": "L1",
    "BNB": "L1",
    "HYPE": "L1",
    "DOT": "L1",
    "TRX": "L1",
    "ZEC": "Other",
    "ARB": "L2",
    "OP": "L2",
    "MATIC": "L2",
    "POL": "L2",
    "IMX": "L2",
    "STRK": "L2",
    "MANTA": "L2",
    "METIS": "L2",
    "UNI": "DeFi",
    "AAVE": "DeFi",
    "MKR": "DeFi",
    "LDO": "DeFi",
    "SNX": "DeFi",
    "COMP": "DeFi",
    "FET": "AI",
    "AGIX": "AI",
    "TAO": "AI",
    "GRT": "AI",
    "RNDR": "AI",
    "RENDER": "AI",
    "WLD": "AI",
    "VIRTUAL": "AI",
    "DOGE": "Meme",
    "SHIB": "Meme",
    "PEPE": "Meme",
    "1000PEPE": "Meme",
    "FLOKI": "Meme",
    "WIF": "Meme",
    "BONK": "Meme",
    "POPCAT": "Meme",
    "MEW": "Meme",
    "PUMP": "Meme",
    "XRP": "Payment",
    "XLM": "Payment",
    "LTC": "Payment",
    "XMR": "Payment",
}

STABLECOINS = {"USDT", "USDC", "FDUSD", "TUSD", "USDS", "DAI", "PYUSD", "USD1"}
SYNTHETIC_PREFIXES = ("NCCO", "NCS", "NCFX")


def asset_from_symbol(symbol: str) -> str:
    return symbol.split("/")[0].split(":")[0].upper()


def is_crypto_usdt_symbol(symbol: str) -> bool:
    asset = asset_from_symbol(symbol)
    return symbol.endswith(":USDT") and asset not in STABLECOINS and not asset.startswith(SYNTHETIC_PREFIXES)


def sector_for_symbol(symbol: str) -> str:
    asset = asset_from_symbol(symbol)
    if asset.startswith("1000") and asset[4:] in ASSET_SECTORS:
        asset = asset[4:]
    return ASSET_SECTORS.get(asset, "Other")
