// SGX corporate actions (dividend / entitlement / rights) and STI daily closes for the Trading Ops Dashboard.
// Same logic as the old Claude-run refresh, now running on Netlify so no Claude run is needed.
// Served at /api/feed and cached for 10 minutes at Netlify's edge.
const UA = { "User-Agent": "Mozilla/5.0 (ops-dashboard)" };
const SGT = 8 * 3600e3;
const ymd = ms => new Date(ms + SGT).toISOString().slice(0, 10);
const compact = ms => ymd(ms).replace(/-/g, "");

async function getJSON(url) {
  const r = await fetch(url, { headers: UA });
  if (!r.ok) throw new Error(`HTTP ${r.status} from ${new URL(url).host}`);
  return r.json();
}

async function sgx(now) {
  const a = compact(now - 14 * 864e5), b = compact(now + 75 * 864e5);
  let items = [], page = 0, pages = 1;
  do {
    const j = await getJSON(`https://api.sgx.com/corporateactions/v1.0?pagestart=${page}&pagesize=250&exdatestart=${a}&exdateend=${b}`);
    items = items.concat(j.data || []);
    pages = Number(j.meta?.totalPages || 1);
    page++;
  } while (page < pages && page < 20);
  const d = ms => (ms ? ymd(ms) : null);
  return {
    from: a, to: b,
    items: items.filter(x => ["DIVIDEND", "ENTITLEMENT", "RIGHTS"].includes(x.anncType)).map(x => ({
      id: x.id, n: (x.name || "").trim(), t: x.anncType, ex: d(x.exDate), rec: d(x.recDate), paid: d(x.datePaid),
      ann: d(x.dateAnnc), p: (x.particulars || "").split(/\s+/).join(" ").trim(), m: x.market,
    })),
  };
}

async function chart(range, interval) {
  const path = `/v8/finance/chart/%5ESTI?range=${range}&interval=${interval}`;
  const j = await getJSON("https://query1.finance.yahoo.com" + path).catch(() => getJSON("https://query2.finance.yahoo.com" + path));
  return j.chart.result[0];
}

async function sti(now) {
  // Daily bars give past closes, but Yahoo sometimes blanks the previous day's bar once today's
  // session starts. Patch it from the quote's official previousClose / settled last price.
  const [j, q1] = await Promise.all([chart("1mo", "1d"), chart("1d", "5m")]);
  const q = q1.meta, r2 = v => Math.round(v * 100) / 100;
  const closes = {};
  (j.timestamp || []).forEach((t, i) => { const c = j.indicators.quote[0].close[i]; closes[ymd(t * 1000)] = c == null ? null : r2(c); });
  const D = ymd(q.regularMarketTime * 1000), today = ymd(now);
  const sg = new Date(now + SGT), mins = sg.getUTCHours() * 60 + sg.getUTCMinutes();
  const done = today > D || mins >= 17 * 60 + 20; // SGX closes 17:06, trade-at-close to 17:16
  if (done && q.regularMarketPrice) closes[D] = r2(q.regularMarketPrice);
  else delete closes[D];
  const before = Object.keys(closes).filter(d => d < D).sort();
  if (before.length && q.previousClose) closes[before[before.length - 1]] = r2(q.previousClose);
  const series = Object.keys(closes).sort().filter(d => d < today && closes[d] != null).map(d => ({ d, c: closes[d] }));
  return { series: series.slice(-15), live: q.regularMarketPrice, liveTime: new Date(q.regularMarketTime * 1000 + SGT).toISOString().slice(0, 16) + "+08:00" };
}

export default async () => {
  const now = Date.now();
  const out = { fetchedAt: new Date(now + SGT).toISOString().slice(0, 19) + "+08:00" };
  const [a, b] = await Promise.allSettled([sgx(now), sti(now)]);
  if (a.status === "fulfilled") out.sgx = a.value; else out.sgxError = String(a.reason?.message || a.reason).slice(0, 300);
  if (b.status === "fulfilled") out.sti = b.value; else out.stiError = String(b.reason?.message || b.reason).slice(0, 300);
  const ok = out.sgx && out.sti;
  return new Response(JSON.stringify(out), {
    headers: {
      "content-type": "application/json",
      "cache-control": "public, max-age=0, must-revalidate",
      "netlify-cdn-cache-control": ok ? "public, s-maxage=600, stale-while-revalidate=60" : "no-store",
    },
  });
};

export const config = { path: "/api/feed" };
