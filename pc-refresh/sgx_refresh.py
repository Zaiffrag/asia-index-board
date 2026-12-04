"""SGX announcements refresh for the Trading Ops Dashboard.

Opens SGX's company-announcements page in Google Chrome (or Microsoft Edge if Chrome isn't installed), reads the
table for each ETF issuer and watchlist stock, and uploads the rows to the dashboard on Netlify.
No Claude run and no tokens. Started by Windows Task Scheduler (see "Start SGX refresh.bat").

usage: python sgx_refresh.py [--show]     --show keeps the browser window visible (for checking)
"""
import datetime as dt, html, json, os, re, sys, time, traceback, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
SITE = CFG["site"].rstrip("/")
LOG = os.path.join(os.environ.get("LOCALAPPDATA", HERE), "SGXRefresh", "log.txt")
SGT = dt.timezone(dt.timedelta(hours=8))
NOW = dt.datetime.now(SGT)
KEEP_FROM = (NOW - dt.timedelta(days=31)).strftime("%Y-%m-%d")
SGX_URL = "https://www.sgx.com/stock-exchange/company-announcements"

def log(msg):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    line = f"{dt.datetime.now(SGT):%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    try:
        if os.path.exists(LOG) and os.path.getsize(LOG) > 500_000:
            os.replace(LOG, LOG + ".old")
        with open(LOG, "a", encoding="utf-8") as f: f.write(line + "\n")
    except OSError:
        pass

# ---------------------------------------------------------------- what to read
# (SGX filter value, filter type) -> dashboard issuer label, ETF rows only?
SOURCES = {
  "AMOVA ASSET MANAGEMENT ASIA LIMITED": ("company", "Amova", False),
  "LION GLOBAL INVESTORS LIMITED": ("company", "Lion Global", False),
  "CSOP ASSET MANAGEMENT PTE. LTD.": ("company", "CSOP", False),
  "CSOP INVESTMENTS VCC": ("company", "CSOP", False),
  "PHILLIP CAPITAL MANAGEMENT (S) LTD": ("company", "Phillip", False),
  "UOB ASSET MANAGEMENT LTD": ("company", "UOBAM", False),
  "STATE STREET GLOBAL ADVISORS SINGAPORE LIMITED": ("company", "SPDR", False),
  "SPDR GOLD SHARES": ("securityname", "SPDR", False),
  "BLACKROCK (SINGAPORE) LIMITED": ("company", "iShares", False),
  "XTRACKERS": ("company", "Xtrackers", False),
  "XTRACKERS (IE) PLC": ("company", "Xtrackers", False),
  "XTRACKERS II": ("company", "Xtrackers", False),
  "AMUNDI ASSET MANAGEMENT": ("company", "Others", False),
  "UTI INTERNATIONAL (SINGAPORE) PRIVATE LIMITED": ("company", "Others", False),
  "IFAST GLOBAL ETFS SELECT SERIES II VCC": ("company", "Others", False),
  "CGS INTERNATIONAL SECURITIES SINGAPORE PTE. LTD.": ("company", "Others", True),
  "TOP GLOVE CORPORATION BHD": ("company", "Stocks", False),
}
# REIT watchlist (shown under "Stocks"), matched by SGX security name, or by manager for renamed counters
REITS = ["STONEWEG EUROPE STAPLED TRUST", "CAPITALAND INTEGRATED COMM TR", "CAPITALAND ASCENDAS REIT", "KEPPEL DC REIT",
  "MAPLETREE LOGISTICS TRUST", "MAPLETREE INDUSTRIAL TRUST", "SUNTEC REAL ESTATE INV TRUST", "FRASERS CENTREPOINT TRUST",
  "KEPPEL REIT", "MAPLETREE PANASIA COM TRUST", "FRASERS LOGISTICS & COMMERCIAL TRUST", "CAPITALAND ASCOTT TRUST",
  "PARKWAYLIFE REIT", "LENDLEASE GLOBAL COMMERCIAL REIT", "ESR REIT", "CENTURION ACCOMMODATION REIT", "AIMS APAC REIT",
  "OUE REIT MANAGEMENT PTE. LTD.", "CAPITALAND CHINA TRUST", "STARHILL GLOBAL REIT", "CDL HOSPITALITY TRUSTS",
  "FAR EAST HOSPITALITY TRUST", "SASSEUR REIT", "FIRST REAL ESTATE INV TRUST", "NTT DC REIT", "DIGITAL CORE REIT",
  "CAPITALAND INDIA TRUST", "UI BOUSTEAD REIT"]
for _r in REITS:
    SOURCES[_r] = ("company" if _r.endswith("PTE. LTD.") else "securityname", "Stocks", False)
REITSET = set(REITS)
UH = re.compile(r"substantial|unitholding|shareholding|director.{0,30}interest|disclosure of interest|changes? in interest|intention to deal|"
                r"management fee|manager.{0,3}s? fee|base fee|performance fee|acquisition fee|divestment fee|in payment of .{0,20}fee|buy.?back", re.I)

def classify(cat, title):
    s = (cat + " " + title).lower()
    if "market maker" in s: return "MM"
    if re.search(r"rights issue|preferential offering|renounceable|\brights\b", s) and "voting rights" not in s: return "RTS"
    if "dividend" in s or "distribution" in s: return "DIST"
    if re.search(r"net asset value|\bnav\b|net tangible|\bnta\b|indicative", s): return "NAV"
    if re.search(r"prospectus|product highlights|supplementary|information memorandum", s): return "DOC"
    if "holding" in s and not re.search(r"shareholder|shareholding|unitholding", s): return "HOLD"
    if re.search(r"financial statement|annual report|semi-annual|results|accounts", s): return "FIN"
    if re.search(r"substantial|shareholding|intention to deal|director.{0,20}interest|disclosure of interest", s): return "SHH"
    if re.search(r"issuance of|share scheme|employee stock|listing confirmation|admission|additional units|units in issue|listing", s): return "LIST"
    return "CORP"

def tidy(t):
    t = t.strip()
    return t[0] + t[1:].lower() if t.isupper() and len(t) > 6 else t

# ---------------------------------------------------------------- browser helpers
GRAB = """() => [...document.querySelectorAll("table tbody tr")].map(r => {
  const c = [...r.children].map(x => x.innerText.trim().replace(/\\s+/g, " "));
  const a = r.querySelector('a[href*="links.sgx.com"]');
  return [c[0], c[1], c[2], c[3], c[4], a ? a.href.split("/corporate-announcements/")[1].split("/")[0] : ""];
})"""
SIG = """() => { const r = document.querySelector("table tbody tr");
  return r ? r.innerText : (/No data|no record/i.test(document.body.innerText) ? "NODATA" : ""); }"""

def sig(page):
    try: return page.evaluate(SIG)
    except Exception: return ""   # page was mid-navigation; try again next tick

def settle(page, prev, tries=40):
    for _ in range(tries):
        s = sig(page)
        if s and s != prev: break
        time.sleep(0.4)
    time.sleep(0.9)

def blocked(page):
    try:
        return "Access Denied" in (page.title() or "") or "Access Denied" in page.inner_text("body")[:300]
    except Exception:
        return False

def ymd(s):
    try: return dt.datetime.strptime(s[:11].strip(), "%d %b %Y").strftime("%Y-%m-%d")
    except ValueError: return ""

def scrape(page, since):
    rows, counts = [], []
    for value, (typ, _, _) in SOURCES.items():
        try:
            prev = sig(page) if page.url.startswith(SGX_URL) else ""
            page.goto(f"{SGX_URL}?value={urllib.parse.quote(value)}&type={typ}", wait_until="domcontentloaded", timeout=60000)
            if blocked(page): raise RuntimeError("SGX said Access Denied")
            settle(page, prev)
            n = 0
            for _ in range(8):
                g = page.evaluate(GRAB)
                n += len(g)
                rows += [x for x in g if ymd(x[0] or "") >= since]
                last = ymd(g[-1][0] or "") if g else ""
                nxt = page.query_selector("a.sgx-pagination-next:not(.disabled)")
                if not g or not nxt or last < since: break
                prev = sig(page); nxt.click(); settle(page, prev)
            counts.append(f"{value}:{n}")
        except Exception as e:
            counts.append(f"{value}:ERR {str(e)[:80]}")
    return rows, counts

def detail(page, aid, unit):
    """Read a links.sgx.com notice: security code and, for distributions, rate and ex-date."""
    try:
        page.goto(f"https://links.sgx.com/1.0.0/corporate-announcements/{aid}/", wait_until="domcontentloaded", timeout=30000)
        s = re.sub(r"\s+", " ", html.unescape(page.inner_text("body")))
    except Exception:
        return {}
    out = {}
    m = re.search(r"Security (.{3,120}?) - [A-Z0-9]{12} - ([A-Z0-9]{2,4}) ", s)
    if m: out["code"] = m.group(2)
    r = re.search(r"Rate \(Per Share/ Unit\) ([A-Z]{3} [\d.,]+)", s)
    e = re.search(r"Ex Date (\d\d/\d\d/\d{4})", s)
    if r:
        k = r.group(1) + " per " + unit
        if e:
            d = dt.datetime.strptime(e.group(1), "%d/%m/%Y")
            k += " · ex " + f"{d.day} {d:%b %Y}"
        out["key"] = k
    return out

def build(raw, existing):
    items, seen = [], set()
    for p in raw:
        p = [(x or "").strip() for x in p]
        try: when = dt.datetime.strptime(p[0], "%d %b %Y %I:%M %p")
        except ValueError: continue
        d = when.strftime("%Y-%m-%d")
        if d < KEEP_FROM: continue
        mgr, sec, full, cat, aid = p[1], p[2], p[3], p[4], p[5]
        src = SOURCES.get(mgr) or SOURCES.get(sec)
        if not src: continue
        _, label, etf_only = src
        if etf_only and "ETF" not in sec.upper() and not (sec == "MULTIPLE" and "ETF" in full.upper()): continue
        if "LION-PHILLIP" in sec.upper(): label = "Lion-Phillip"
        reit = mgr in REITSET or sec in REITSET
        repl = full.startswith("REPL::")
        parts = full.replace("REPL::", "").split("::")
        title = parts[-1].strip()
        if "dividend/ distribution" in parts[0].lower():
            title = ("Cash dividend" if label == "Stocks" and not reit else "Cash distribution") + ("" if title.lower() == "mandatory" else " (" + title.lower() + ")")
        title = tidy(title) + (" (replacement)" if repl else "")
        rid = aid or (d + when.strftime("%H%M") + sec)[:60]
        if rid in seen: continue
        seen.add(rid)
        row = {"id": rid, "d": d, "tm": when.strftime("%H:%M"), "iss": label, "mgr": mgr,
               "sec": "" if sec == "MULTIPLE" else sec, "title": title, "cat": cat,
               "ga": cat == "General Announcement", "t": classify(cat, title),
               "url": f"https://links.sgx.com/1.0.0/corporate-announcements/{aid}/" if aid else ""}
        if reit:
            row["reit"] = True
            if row["t"] in ("SHH", "LIST", "CORP", "FIN") and UH.search(cat + " " + title): row["uh"] = True
        old = existing.get(rid, {})
        for k in ("code", "key"):
            if old.get(k): row[k] = old[k]
        row["_unit"] = "share" if label == "Stocks" and not reit else "unit"
        items.append(row)
    return items

# ---------------------------------------------------------------- talk to the dashboard
# Plain Python first (urllib picks up the Windows proxy settings); if the office network
# refuses that, send the same request through the browser's own network stack.
import urllib.request

def _http(method, payload=None):
    req = urllib.request.Request(SITE + "/api/ann", method=method,
        data=None if payload is None else json.dumps(payload).encode("utf-8"),
        headers={"content-type": "application/json", "x-upload-key": CFG["key"], "User-Agent": "sgx-refresh"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.status, r.read().decode("utf-8", "replace")

def _api(page, method, payload=None):
    try:
        return _http(method, payload)
    except Exception as e:
        log(f"direct {method} to the dashboard failed ({e}); trying through the browser")
    rq = page.context.request
    r = (rq.get(SITE + "/api/ann", timeout=60000) if method == "GET" else
         rq.post(SITE + "/api/ann", data=json.dumps(payload), timeout=60000,
                 headers={"content-type": "application/json", "x-upload-key": CFG["key"]}))
    return r.status, r.text()

def api_get(page):
    st, body = _api(page, "GET")
    if st != 200: raise RuntimeError(f"dashboard read failed: HTTP {st}")
    return json.loads(body)

def api_post(page, payload):
    st, body = _api(page, "POST", payload)
    if st != 200: raise RuntimeError(f"dashboard upload failed: HTTP {st} {body[:200]}")
    return body

def launch(pw, headless):
    args = [] if headless else ["--window-position=-2400,-2400", "--window-size=1200,900"]
    # Chrome first; Edge if Chrome isn't installed on this PC.
    for ch in ("chrome", "msedge"):
        try:
            return pw.chromium.launch(channel=ch, headless=headless, args=args)
        except Exception as e:
            log(f"couldn't start {ch}: {str(e).splitlines()[0][:120]}")
    raise RuntimeError("Neither Chrome nor Edge could be started")

def main():
    from playwright.sync_api import sync_playwright
    show = "--show" in sys.argv
    started = time.time()
    with sync_playwright() as pw:
        # Try a hidden (headless) browser first; if SGX refuses it, use a normal browser window parked off-screen.
        modes = [False] if show else [True, False]
        for i, headless in enumerate(modes):
            try:
                browser = launch(pw, headless)
            except Exception as e:
                log(str(e)); return 1
            page = browser.new_context(viewport={"width": 1200, "height": 900}).new_page()
            try:
                cur = api_get(page)
                existing = {r["id"]: r for r in cur.get("items", [])}
                st = cur.get("status") or {}
                since = ((dt.date.fromisoformat(st["lastOkAt"][:10]) - dt.timedelta(days=1)).isoformat()
                         if st.get("lastOkAt") else (NOW - dt.timedelta(days=30)).strftime("%Y-%m-%d"))
                page.goto(SGX_URL, wait_until="domcontentloaded", timeout=60000)
                if blocked(page):
                    raise RuntimeError("SGX said Access Denied")
                raw, counts = scrape(page, since)
                errs = sum(":ERR" in c for c in counts)
                if errs >= 5 and i + 1 < len(modes):
                    raise RuntimeError(f"{errs} SGX pages failed")
                items = build(raw, existing)
                for r in items:
                    if r["t"] == "DIST" and "key" not in r and r["url"]:
                        r.update(detail(page, r["id"], r["_unit"]))
                    r.pop("_unit", None)
                error = "SGX page errors" if errs >= 5 else ""
                status = {"fetchedAt": dt.datetime.now(SGT).isoformat(timespec="seconds"), "ok": not error, "error": error,
                          "since": since, "pc": os.environ.get("COMPUTERNAME", ""), "seconds": round(time.time() - started)}
                res = api_post(page, {"status": status, "items": [] if error else items})
                log(f"read {len(raw)} rows from {len(counts)} sources ({errs} errors), uploaded {len(items)}: {res}")
                if errs: log("errors: " + "; ".join(c for c in counts if ":ERR" in c))
                browser.close()
                return 0
            except Exception as e:
                log(f"{'hidden' if headless else 'window'} browser failed: {e}")
                if i + 1 == len(modes):
                    try:
                        status = {"fetchedAt": dt.datetime.now(SGT).isoformat(timespec="seconds"), "ok": False,
                                  "error": str(e)[:200], "pc": os.environ.get("COMPUTERNAME", "")}
                        api_post(page, {"status": status, "items": []})
                    except Exception:
                        log(traceback.format_exc())
                browser.close()
    return 1

if __name__ == "__main__":
    sys.exit(main())
