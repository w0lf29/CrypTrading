from decimal import Decimal as D

from cryptrading.engine import Market

MARKETS = {
    "BTC/EUR": Market(D(".00006"), D(".45"), D("1e-8"), D(".1")),
    "ETH/EUR": Market(D(".002"), D(".45"), D("1e-8"), D(".01")),
}
