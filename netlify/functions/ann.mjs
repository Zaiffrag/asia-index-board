// SGX announcements store for the Trading Ops Dashboard.
// GET  /api/ann  -> {status, items}  (read by the dashboard page)
// POST /api/ann  -> merge new rows   (sent by the "SGX refresh" script on Zai's work PC)
// The POST needs the upload key from the PC folder's config.json. Only its SHA-256 lives here.
import { getStore } from "@netlify/blobs";

const KEY_SHA256 = "927868be07449817693de5931b7beeab93a447242a37d5b3795cfc22beef5162";
const KEEP_DAYS = 31;
const json = (o, status = 200) => new Response(JSON.stringify(o), {
  status, headers: { "content-type": "application/json", "cache-control": "no-store" },
});
async function sha256(s) {
  const b = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, "0")).join("");
}

export default async (req) => {
  const store = getStore({ name: "ops-dashboard", consistency: "strong" });
  const cur = (await store.get("ann", { type: "json" })) || { status: null, items: [] };
  if (req.method === "GET") return json(cur);
  if (req.method !== "POST") return json({ error: "method not allowed" }, 405);

  if ((await sha256(req.headers.get("x-upload-key") || "")) !== KEY_SHA256) return json({ error: "bad upload key" }, 403);
  let body;
  try { body = await req.json(); } catch { return json({ error: "bad json" }, 400); }
  const keepFrom = new Date(Date.now() + 8 * 3600e3 - KEEP_DAYS * 864e5).toISOString().slice(0, 10);
  const byId = new Map(cur.items.map(r => [r.id, r]));
  let added = 0;
  for (const r of Array.isArray(body.items) ? body.items : []) {
    if (!r || typeof r.id !== "string" || !/^\d{4}-\d\d-\d\d$/.test(r.d || "")) continue;
    const old = byId.get(r.id);
    if (!old) added++;
    // keep details looked up earlier (code, amount) if this upload didn't fetch them again
    byId.set(r.id, { ...(old && { code: old.code, key: old.key }), ...r });
  }
  const items = [...byId.values()].filter(r => r.d >= keepFrom).slice(-5000);
  const status = body.status && typeof body.status === "object" ? body.status : {};
  const next = {
    status: { ...status, lastOkAt: status.ok ? status.fetchedAt : cur.status?.lastOkAt || null, total: items.length, new: added },
    items,
  };
  await store.setJSON("ann", next);
  return json({ ok: true, total: items.length, added });
};

export const config = { path: "/api/ann" };
