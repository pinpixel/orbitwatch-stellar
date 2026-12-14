"""Zero-dependency dashboard server (Python stdlib only)."""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .agent import run_scan
from .client import HorizonClient, HorizonError
from .scoring import aggregate_payments, orbit_score, AccountOrbit
from datetime import datetime, timezone

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>OrbitWatch — Stellar Payment &amp; Agent Radar</title>
<style>
:root{--bg:#070b18;--card:#101830;--line:#24305c;--txt:#e8ecff;--mut:#93a0c9;--acc:#8b7bff;--ok:#37e0a0;--warn:#ffb347}
*{box-sizing:border-box}body{margin:0;font-family:system-ui,Segoe UI,Roboto,sans-serif;background:radial-gradient(1000px 500px at 70% -10%,#2a1e63,var(--bg));color:var(--txt)}
header{padding:22px 28px;display:flex;flex-wrap:wrap;gap:14px;align-items:center;justify-content:space-between}
h1{margin:0;font-size:30px}h1 span{color:var(--acc)}.sub{color:var(--mut);margin-top:4px}
button,select,input{background:#18224a;color:var(--txt);border:1px solid var(--line);border-radius:10px;padding:9px 14px;font-size:14px}
button{cursor:pointer}button:hover{border-color:var(--acc)}
main{padding:0 28px 34px;display:grid;grid-template-columns:repeat(12,1fr);gap:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px}
.kpis{grid-column:span 12;display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:16px}
.kpi b{font-size:26px;display:block}.kpi small{color:var(--mut)}
.w7{grid-column:span 7}.w5{grid-column:span 5}.w12{grid-column:span 12}
@media(max-width:900px){.w7,.w5{grid-column:span 12}}
table{width:100%;border-collapse:collapse;font-size:13px}td,th{padding:7px 6px;border-bottom:1px solid var(--line);text-align:left}
a{color:#b7aaff}.pill{padding:2px 9px;border-radius:99px;background:#26306b;font-size:12px}
.hot{background:#14532d;color:#b7ffd9}.alert{padding:9px 11px;border-left:4px solid var(--acc);background:#141d42;border-radius:8px;margin:8px 0;font-size:14px}
.warn{border-color:var(--warn)}pre{white-space:pre-wrap;font-size:13.5px;line-height:1.55;color:#dbe2ff}
canvas{width:100%;height:340px;display:block}
</style></head><body>
<header><div><h1>🛰️ Orbit<span>Watch</span></h1>
<div class="sub">Stellar payment &amp; agent radar — live from Horizon, ranked by <b>THE ORBIT SCORE</b>. Read-only, no keys.</div></div>
<div><select id="net"><option value="testnet">Testnet</option><option value="mainnet">Mainnet</option></select>
<button id="refresh">↻ Rescan</button>
<input id="acct" size="26" placeholder="Account G… lookup"><button id="lookup">Lookup</button></div></header>
<main>
<section class="kpis" id="kpis"></section>
<section class="card w7"><h3>Orbit map — top accounts (size = volume, ring = Orbit Score)</h3><canvas id="cv" width="760" height="340"></canvas></section>
<section class="card w5"><h3>Agent brief</h3><pre id="brief">Scanning Horizon…</pre><h3>Alerts</h3><div id="alerts"></div></section>
<section class="card w7"><h3>Top orbits</h3><table><thead><tr><th>Account</th><th>Score</th><th>Band</th><th>Volume</th><th>Pays</th><th>Peers</th><th>Assets</th></tr></thead><tbody id="rows"></tbody></table></section>
<section class="card w5"><h3>Busiest assets</h3><table><thead><tr><th>Asset</th><th>Volume</th><th>Pays</th></tr></thead><tbody id="assets"></tbody></table>
<h3>Operation mix</h3><div id="types"></div></section>
<section class="card w12" id="lookupOut" style="display:none"><h3>Account lookup</h3><pre id="lookupPre"></pre></section>
</main>
<script>
const $=id=>document.getElementById(id);
async function scan(){
  $("brief").textContent="Scanning Horizon…";
  const net=$("net").value;
  const d=await (await fetch("/api/scan?network="+net)).json();
  if(d.error){$("brief").textContent="Error: "+d.error;return}
  const p=d.pulse,s=d.scan;
  $("kpis").innerHTML=[
    ["Latest ledger","#"+p.latest_ledger,p.latest_closed_at],
    ["Avg close",p.avg_close_seconds+"s","last 20 ledgers"],
    ["Tx success",(p.tx_success_rate*100).toFixed(1)+"%",p.tx_failed+" failed / "+p.tx_sample],
    ["Payments scanned",s.payment_records,s.accounts.length+" accounts"],
    ["Soroban invokes",s.soroban_invokes,"in payment window"],
    ["Alerts",d.alerts.length,"agent rules"]
  ].map(k=>`<div class="card kpi"><small>${k[0]}</small><b>${k[1]}</b><small>${k[2]}</small></div>`).join("");
  $("brief").textContent=d.brief;
  $("alerts").innerHTML=d.alerts.map(a=>`<div class="alert ${a.level=='warn'?'warn':''}"><b>${a.kind}</b> — ${a.message}</div>`).join("");
  $("rows").innerHTML=s.accounts.slice(0,12).map(a=>`<tr><td><a target="_blank" href="${a.explorer}">${a.short}</a></td>
    <td><b>${a.score}</b></td><td><span class="pill ${a.band=='Inner Orbit'?'hot':''}">${a.band}</span></td>
    <td>${a.volume.toLocaleString()}</td><td>${a.payments}</td><td>${a.counterparties}</td><td>${a.assets.join(", ")}</td></tr>`).join("");
  $("assets").innerHTML=s.assets.map(a=>`<tr><td>${a.asset}</td><td>${a.volume.toLocaleString()}</td><td>${a.payments}</td></tr>`).join("");
  $("types").innerHTML=Object.entries(s.types).map(([k,v])=>`<span class="pill">${k}: ${v}</span>`).join(" ");
  draw(s.accounts.slice(0,14));
}
function draw(accts){
  const cv=$("cv"),x=cv.getContext("2d");x.clearRect(0,0,cv.width,cv.height);
  const cx=cv.width/2,cy=cv.height/2;
  x.fillStyle="#8b7bff";x.beginPath();x.arc(cx,cy,16,0,7);x.fill();
  x.fillStyle="#fff";x.font="11px system-ui";x.fillText("STELLAR",cx-22,cy+32);
  const maxV=Math.max(1,...accts.map(a=>a.volume));
  accts.forEach((a,i)=>{
    const ring=78+(100-a.score)*1.9, ang=i*(Math.PI*2/Math.max(1,accts.length))+i*0.35;
    const px=cx+Math.cos(ang)*ring*1.55, py=cy+Math.sin(ang)*ring*0.82;
    x.strokeStyle="rgba(139,123,255,.25)";x.beginPath();x.ellipse(cx,cy,ring*1.55,ring*0.82,0,0,7);x.stroke();
    const r=5+13*Math.sqrt(a.volume/maxV);
    x.fillStyle=a.band=="Inner Orbit"?"#37e0a0":a.band=="Stable Orbit"?"#8b7bff":"#5b6ca8";
    x.beginPath();x.arc(px,py,r,0,7);x.fill();
    x.fillStyle="#dbe2ff";x.font="10px system-ui";x.fillText(a.short+" · "+a.score,px+r+3,py+3);
  });
}
$("refresh").onclick=scan;$("net").onchange=scan;
$("lookup").onclick=async()=>{
  const id=$("acct").value.trim();if(!id)return;
  const d=await (await fetch("/api/account?network="+$("net").value+"&id="+encodeURIComponent(id))).json();
  $("lookupOut").style.display="block";
  $("lookupPre").textContent=JSON.stringify(d,null,2);
};
scan();setInterval(scan,60000);
</script></body></html>"""


def account_report(network: str, account_id: str) -> dict:
    client = HorizonClient(network)
    acct = client.account(account_id)
    payments = client.account_payments(account_id, 100)
    txs = client.account_transactions(account_id, 100)
    scan = aggregate_payments(payments)
    mine = next((a for a in scan["accounts"] if a["account"] == account_id), None)
    ok = sum(1 for t in txs if t.get("successful"))
    return {
        "account": account_id,
        "network": network,
        "explorer": client.explorer_account(account_id),
        "balances": [
            {"asset": b.get("asset_code", "XLM"), "balance": b.get("balance")}
            for b in acct.get("balances", [])
        ],
        "sequence": acct.get("sequence"),
        "subentry_count": acct.get("subentry_count"),
        "tx_sample": len(txs),
        "tx_success_rate": round(ok / len(txs), 4) if txs else None,
        "orbit": mine,
        "recent_tx_hashes": [t.get("hash") for t in txs[:5]],
    }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # quiet
        pass

    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        network = qs.get("network", ["testnet"])[0]
        try:
            if parsed.path == "/":
                self._send(200, PAGE.encode(), "text/html; charset=utf-8")
            elif parsed.path == "/api/scan":
                self._send(200, json.dumps(run_scan(network)).encode(), "application/json")
            elif parsed.path == "/api/account":
                report = account_report(network, qs.get("id", [""])[0])
                self._send(200, json.dumps(report).encode(), "application/json")
            elif parsed.path == "/health":
                self._send(200, b'{"ok":true}', "application/json")
            else:
                self._send(404, b'{"error":"not found"}', "application/json")
        except (HorizonError, ValueError) as exc:
            self._send(502, json.dumps({"error": str(exc)}).encode(), "application/json")


def serve(host: str = "127.0.0.1", port: int = 8790):
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"OrbitWatch dashboard: http://{host}:{port}  (Ctrl+C to stop)")
    server.serve_forever()
