"""Foreign currency -> US dollars (owner rule, docs/quality-rules-2026-12-07.md §1).

From 1971 the rate comes from FRED's daily series for that date (computed here, never estimated by a writer).
Before 1971, or for a currency FRED lacks, there is no computed value: the USD figure must come from a cited
research fact, or the script uses a comparison instead. "In today's money" uses CPI (CPIAUCSL), labelled as such.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import re
import urllib.request

# series, and whether it is quoted as foreign units per dollar (True) or dollars per unit (False)
FRED = {"JPY": ("DEXJPUS", True), "KRW": ("DEXKOUS", True), "EUR": ("DEXUSEU", False), "GBP": ("DEXUSUK", False),
        "DKK": ("DEXDNUS", True), "SEK": ("DEXSDUS", True), "CHF": ("DEXSZUS", True), "CNY": ("DEXCHUS", True),
        "CAD": ("DEXCAUS", True), "INR": ("DEXINUS", True), "MXN": ("DEXMXUS", True), "NOK": ("DEXNOUS", True)}

# words that name a non-USD amount in narration or on screen ("pounds" alone is a weight, so only with £/sterling)
FOREIGN = re.compile(r"[£€¥₩]\s?\d|\d[\d,.]*\s*(?:thousand|million|billion|trillion)?\s*"
                     r"(?:yen|won|euros?|pounds sterling|kroner|krone|kronor|guilders?|francs?|lire|lira|rubles?|"
                     r"roubles?|pesos?|yuan|rupees?|reichsmarks?|Deutsche ?[Mm]arks?)\b", re.I)


def _fred(series: str, start: dt.date, end: dt.date) -> list[tuple[dt.date, float]]:
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}&cosd={start}&coed={end}"
    with urllib.request.urlopen(url, timeout=30) as r:
        rows = list(csv.reader(io.StringIO(r.read().decode())))[1:]
    return [(dt.date.fromisoformat(d), float(v)) for d, v in rows if v not in ("", ".")]


def rate(currency: str, date: dt.date) -> float | None:
    """US dollars per one unit of `currency` on `date` (the last trading day on or before it); None before 1971."""
    if currency.upper() not in FRED or date < dt.date(1971, 1, 4):
        return None
    series, per_dollar = FRED[currency.upper()]
    obs = _fred(series, date - dt.timedelta(days=10), date)
    if not obs:
        return None
    v = obs[-1][1]
    return 1 / v if per_dollar else v


def cpi_factor(date: dt.date, today: dt.date | None = None) -> float:
    """How many of today's dollars one dollar on `date` buys (CPI-U, monthly, from 1947)."""
    today = today or dt.date.today()
    obs = _fred("CPIAUCSL", dt.date(date.year, date.month, 1), today)
    return obs[-1][1] / obs[0][1]


def usd_equivalent(amount: float, currency: str, date: dt.date, *, today_money: bool = False) -> dict | None:
    """{"usd": ..., "basis": "at the time" | "in today's money", "source": ...}, or None (use a cited figure)."""
    r = rate(currency, date)
    if r is None:
        return None
    usd = amount * r
    out = {"usd": round(usd, 2), "basis": "at the time",
           "source": f"FRED {FRED[currency.upper()][0]} on or before {date}"}
    if today_money:
        out.update(usd=round(usd * cpi_factor(date), 2), basis="in today's money",
                   source=out["source"] + " and CPIAUCSL")
    return out


def unconverted(text: str) -> list[str]:
    """Sentences that name a non-USD amount without a dollar figure in the same sentence."""
    bad = []
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if FOREIGN.search(sentence) and not re.search(r"\$\s?\d|dollars?\b|\bUSD\b", sentence, re.I):
            bad.append(sentence.strip())
    return bad
