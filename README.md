# 🛰️ OrbitWatch — Stellar Payment & Agent Radar

**OrbitWatch watches Stellar so you don't have to.** It scans live Horizon
data (testnet or mainnet), ranks every active account and asset with
**THE ORBIT SCORE**, raises rule-based alerts, and writes a plain-language
agent brief — in a dashboard, a CLI, or JSON an AI agent can consume.

Built for **Stellar Hacks: Full Orbit** (DoraHacks). Read-only by design:
no keys, no secrets, no funds ever move.

![OrbitWatch dashboard on Stellar testnet](screenshots/dashboard-testnet.png)

## The mechanic: THE ORBIT SCORE

Every account gets a deterministic 0–100 score from four transparent parts:

| Component | Max | What it measures |
|---|---|---|
| Velocity | 35 | Value moved recently (log-scaled) |
| Diversity | 25 | Distinct counterparties + assets touched |
| Reliability | 25 | Share of successful transactions |
| Freshness | 15 | How recently the account was active |

Bands: **Inner Orbit** (80+, hot) · **Stable Orbit** (55+) ·
**Outer Orbit** (30+) · **Drifting** (<30). The dashboard draws top
accounts as satellites: closer to the center = hotter orbit, bigger =
more volume.

## What it does

- **Network pulse** — latest ledger, average close time, transaction
  success rate, Soroban invocation count in the scanned window.
- **Top orbits** — accounts ranked by Orbit Score with volume, payment
  count, counterparties, assets, and explorer links.
- **Busiest assets** — volume by asset (XLM, USDC, anchors, Soroban tokens).
- **Agent alerts** — large payments (≥10,000), failure spikes, Inner-Orbit
  accounts, Soroban activity spikes. Deterministic rules, no LLM key needed.
- **Agent brief** — a short human/AI-readable summary of the scan.
- **Account lookup** — balances, Orbit Score, success rate, recent tx hashes
  for any `G…` account.
- **JSON export** — full scan for agents, cron jobs, or further analysis.

## Run it (one command, zero dependencies)

Requires Python 3.10+. No pip installs for the app itself.

```bash
python3 app.py serve            # dashboard → http://127.0.0.1:8790
python3 app.py scan             # agent brief in your terminal (testnet)
python3 app.py scan --network mainnet
python3 app.py scan --json      # machine-readable scan for AI agents
python3 app.py account G... --network testnet
python3 app.py export report.json
python3 -m unittest discover -s tests   # 4 unit tests, offline
```

No environment variables, no API keys. OrbitWatch talks to the public
Horizon endpoints (`horizon-testnet.stellar.org` / `horizon.stellar.org`).

## Proof it runs on Stellar (testnet)

OrbitWatch's proof script funded two throwaway testnet accounts via
Friendbot and sent a real payment with memo `OrbitWatch`:

- Payment tx: [`56273fd7…8d1f`](https://stellar.expert/explorer/testnet/tx/56273fd7dc2349e63ca7900f204183521459a673200a635a9b7f85b815df8d1f) (ledger 6249072)
- From: `GB3R6BCTOUIQWNTUSPH5RTYBVR6ZA4RFMMRU3GJTYBDPGSRC2MJIQT7R`
- To: `GAHL6UNJYW5K7MGSMV5DHCNZRWJMCZZLPUQOBWATMJKKE7ODHQWVSHXS`

Verify the sender inside OrbitWatch itself:

```bash
python3 app.py account GB3R6BCTOUIQWNTUSPH5RTYBVR6ZA4RFMMRU3GJTYBDPGSRC2MJIQT7R
```

Reproduce fresh proof transactions any time (optional SDK, testnet only,
secret keys are generated in memory and never printed or stored):

```bash
pip install stellar-sdk
python3 scripts/make_testnet_proof.py
```

## Who is it for?

- **Anchor & payments teams** watching corridors, large flows, and failure
  spikes without building Horizon plumbing first.
- **AI agents** that need a compact, ranked, JSON view of "what is happening
  on Stellar right now" before deciding to act.
- **Builders & judges** who want a 60-second health check of testnet/mainnet.

## Architecture

```
app.py                  CLI entry (serve / scan / account / export)
orbitwatch/
  client.py             read-only Horizon client (retries, testnet/mainnet)
  scoring.py            THE ORBIT SCORE + payment aggregation + network pulse
  agent.py              alert rules + agent brief + full scan orchestration
  server.py             zero-dependency dashboard (stdlib http.server)
scripts/
  make_testnet_proof.py optional Friendbot proof transactions (stellar-sdk)
tests/                  offline unit tests for scoring, alerts, brief
```

## Honest scope

- Scans are window-based (latest 100 payments / transactions from Horizon),
  not a full indexer. Scores compare accounts *within the window*.
- Volume mixes assets at face value (no price oracle yet) — ranking signal,
  not accounting.
- No Soroban contract of our own; OrbitWatch *observes* Soroban activity
  (invoke_host_function) alongside classic payments. A contract-based
  watchlist registry is the natural next step.
- Roadmap: persistent watchlists, webhook/Telegram alerts, anchor
  `stellar.toml` health checks, price-normalized volume, streaming mode
  via Horizon SSE.

## License

MIT — see [LICENSE](LICENSE).
