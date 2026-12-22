"""Fetch recent 8-K / 6-K filings from SEC EDGAR and reduce them to plain text."""

import html
import os
import re
import time

import httpx

# SEC asks for a descriptive User-Agent with a contact email. Set SEC_USER_AGENT.
USER_AGENT = os.environ.get("SEC_USER_AGENT", "MPSIF-FI-Monitor research tool")
MAX_CHARS = 60_000  # ~15k tokens; stays well inside Jev's 32k per-question limit

_client = httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=30, follow_redirects=True)
_cik_cache: dict[str, str] = {}


def _get(url: str) -> httpx.Response:
    time.sleep(0.15)  # SEC fair-access limit is 10 requests/second
    resp = _client.get(url)
    resp.raise_for_status()
    return resp


def cik_for(ticker: str) -> str:
    if not _cik_cache:
        for row in _get("https://www.sec.gov/files/company_tickers.json").json().values():
            _cik_cache[row["ticker"].upper()] = str(row["cik_str"]).zfill(10)
    return _cik_cache[ticker.upper()]


def recent_8ks(ticker: str, limit: int = 1, forms: tuple = ("8-K", "8-K/A")) -> list[dict]:
    """Return metadata for the issuer's most recent current reports.

    Defaults to 8-Ks; foreign private issuers (EM sleeve) file 6-Ks instead.
    """
    cik = cik_for(ticker)
    sub = _get(f"https://data.sec.gov/submissions/CIK{cik}.json").json()
    recent = sub["filings"]["recent"]
    out = []
    for i, form in enumerate(recent["form"]):
        if form not in forms:
            continue
        out.append({
            "ticker": ticker,
            "company": sub["name"],
            "cik": cik,
            "form": form,
            "filed": recent["filingDate"][i],
            "accession": recent["accessionNumber"][i],
            "items": [s.strip() for s in recent["items"][i].split(",") if s.strip()],
            "primary_doc": recent["primaryDocument"][i],
        })
        if len(out) == limit:
            break
    return out


def html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|ix:header)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d)>", "\n", raw)
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    text = re.sub(r"[ \t\xa0]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def filing_text(meta: dict) -> str:
    """Primary 8-K document plus any EX-99 exhibits (press releases), truncated to MAX_CHARS."""
    cik = int(meta["cik"])
    acc = meta["accession"].replace("-", "")
    base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc}"
    index = _get(f"{base}/index.json").json()["directory"]["item"]
    names = [meta["primary_doc"]] + sorted(
        n["name"] for n in index
        if re.search(r"(?i)ex[-_x]*99", n["name"]) and n["name"].lower().endswith((".htm", ".html", ".txt"))
    )
    parts = []
    for name in dict.fromkeys(names):
        body = html_to_text(_get(f"{base}/{name}").text)
        if name == meta["primary_doc"]:
            # Drop the cover-page boilerplate before the first "Item x.xx" heading.
            body = re.sub(r"(?s)^.*?(?=Item\s+\d\.\d\d)", "", body, count=1)
        parts.append(f"=== {name} ===\n{body}")
    text = "\n\n".join(parts)
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS] + "\n\n[truncated]"
    return text
