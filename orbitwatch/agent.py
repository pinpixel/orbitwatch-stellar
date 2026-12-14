"""The OrbitWatch agent: turns a Horizon scan into alerts + a plain brief.

Rule-based on purpose: no LLM key, no cost, deterministic output that an AI
agent (or a human on call) can consume as JSON or read as a short brief.
"""
from __future__ import annotations

from .client import HorizonClient
from .scoring import aggregate_payments, network_pulse


def build_alerts(scan: dict, pulse: dict) -> list[dict]:
    alerts: list[dict] = []
    for lp in scan["large_payments"]:
        alerts.append({
            "level": "watch",
            "kind": "large_payment",
            "message": f"Large payment {lp['amount']:,.2f} {lp['asset']} "
                       f"{(lp['from'] or '?')[:6]}… → {(lp['to'] or '?')[:6]}…",
            "tx": lp["tx"],
        })
    if pulse.get("tx_success_rate") is not None and pulse["tx_success_rate"] < 0.9:
        alerts.append({
            "level": "warn",
            "kind": "failure_spike",
            "message": f"Only {pulse['tx_success_rate']:.0%} of the last "
                       f"{pulse['tx_sample']} transactions succeeded "
                       f"({pulse['tx_failed']} failed).",
            "tx": None,
        })
    hot = [a for a in scan["accounts"] if a["band"] == "Inner Orbit"]
    for a in hot[:5]:
        alerts.append({
            "level": "info",
            "kind": "inner_orbit",
            "message": f"{a['short']} is in Inner Orbit (score {a['score']}, "
                       f"{a['payments']} payments, {a['counterparties']} counterparties).",
            "tx": None,
        })
    if scan["soroban_invokes"]:
        alerts.append({
            "level": "info",
            "kind": "soroban_activity",
            "message": f"{scan['soroban_invokes']} Soroban contract invocations "
                       f"in the scanned payment window.",
            "tx": None,
        })
    if not alerts:
        alerts.append({"level": "info", "kind": "quiet",
                       "message": "No alerts: network pulse is calm in this window.", "tx": None})
    return alerts


def write_brief(network: str, scan: dict, pulse: dict, alerts: list[dict]) -> str:
    top = scan["accounts"][:3]
    top_txt = "; ".join(
        f"{a['short']} (Orbit Score {a['score']}, {a['band']}, volume {a['volume']:,.2f})"
        for a in top
    ) or "no payment accounts in window"
    assets = ", ".join(f"{a['asset']} {a['volume']:,.2f}" for a in scan["assets"][:4]) or "none"
    lines = [
        f"OrbitWatch brief — Stellar {network}",
        f"Latest ledger #{pulse['latest_ledger']} closed {pulse['latest_closed_at']} "
        f"(avg close {pulse['avg_close_seconds']}s).",
        f"Scanned {scan['payment_records']} payments across {len(scan['accounts'])} accounts; "
        f"{scan['soroban_invokes']} Soroban invocations in window.",
        f"Transaction success rate in sample: "
        f"{(pulse['tx_success_rate'] or 0):.1%} ({pulse['tx_failed']} failed of {pulse['tx_sample']}).",
        f"Top orbits: {top_txt}.",
        f"Busiest assets by volume: {assets}.",
        f"Alerts: {len(alerts)} — " + " | ".join(a["message"] for a in alerts[:4]),
    ]
    return "\n".join(lines)


def run_scan(network: str = "testnet", limit: int = 100) -> dict:
    client = HorizonClient(network)
    payments = client.latest_payments(limit)
    ledgers = client.latest_ledgers(20)
    txs = client.latest_transactions(100)
    scan = aggregate_payments(payments)
    pulse = network_pulse(ledgers, txs)
    alerts = build_alerts(scan, pulse)
    for a in scan["accounts"]:
        a["explorer"] = client.explorer_account(a["account"])
    for lp in scan["large_payments"]:
        lp["explorer"] = client.explorer_tx(lp["tx"]) if lp["tx"] else None
    return {
        "network": network,
        "pulse": pulse,
        "scan": scan,
        "alerts": alerts,
        "brief": write_brief(network, scan, pulse, alerts),
        "sample_tx_hashes": [p.get("transaction_hash") for p in payments[:5]],
    }
