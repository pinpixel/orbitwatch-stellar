"""THE ORBIT SCORE — OrbitWatch's named mechanic.

Every Stellar account and asset gets a 0-100 Orbit Score built from four
transparent components, so a human (or an AI agent) can rank activity at a
glance instead of reading raw Horizon pages:

  velocity   (0-35)  how much value moved recently (log-scaled)
  diversity  (0-25)  distinct counterparties / assets touched
  reliability(0-25)  share of successful transactions
  freshness  (0-15)  how recently the account was active

Bands: 80+ "Inner Orbit" (hot), 55+ "Stable Orbit", 30+ "Outer Orbit",
below that "Drifting". The score is deterministic and unit-tested; it never
needs a key and never moves funds.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone

PAYMENT_TYPES = {"payment", "path_payment_strict_receive", "path_payment_strict_send", "create_account"}


def _parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def asset_label(record: dict) -> str:
    if record.get("asset_type") == "native" or record.get("type") == "create_account":
        return "XLM"
    code = record.get("asset_code") or "?"
    issuer = record.get("asset_issuer") or ""
    return f"{code}:{issuer[:6]}…" if issuer else code


def amount_of(record: dict) -> float:
    raw = record.get("amount") or record.get("starting_balance") or "0"
    try:
        return float(raw)
    except (TypeError, ValueError):
        return 0.0


@dataclass
class AccountOrbit:
    account: str
    sent: float = 0.0
    received: float = 0.0
    payments: int = 0
    counterparties: set = field(default_factory=set)
    assets: set = field(default_factory=set)
    last_seen: datetime | None = None

    @property
    def volume(self) -> float:
        return self.sent + self.received


def orbit_score(orbit: AccountOrbit, success_rate: float = 1.0, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    velocity = min(35.0, 7.0 * math.log10(1.0 + orbit.volume))
    diversity = min(25.0, 3.0 * len(orbit.counterparties) + 2.0 * len(orbit.assets))
    reliability = 25.0 * max(0.0, min(1.0, success_rate))
    if orbit.last_seen is None:
        freshness = 0.0
    else:
        age_min = max(0.0, (now - orbit.last_seen).total_seconds() / 60.0)
        freshness = 15.0 * math.exp(-age_min / 180.0)
    total = round(velocity + diversity + reliability + freshness, 1)
    band = (
        "Inner Orbit" if total >= 80 else
        "Stable Orbit" if total >= 55 else
        "Outer Orbit" if total >= 30 else
        "Drifting"
    )
    return {
        "score": total,
        "band": band,
        "components": {
            "velocity": round(velocity, 1),
            "diversity": round(diversity, 1),
            "reliability": round(reliability, 1),
            "freshness": round(freshness, 1),
        },
    }


def aggregate_payments(payments: list[dict]) -> dict:
    """Turn raw Horizon payment records into accounts/assets/alerts."""
    accounts: dict[str, AccountOrbit] = {}
    asset_volume: Counter = Counter()
    asset_count: Counter = Counter()
    type_count: Counter = Counter()
    soroban_invokes = 0
    large: list[dict] = []

    def touch(acct: str) -> AccountOrbit:
        if acct not in accounts:
            accounts[acct] = AccountOrbit(account=acct)
        return accounts[acct]

    for rec in payments:
        rtype = rec.get("type", "unknown")
        type_count[rtype] += 1
        if rtype == "invoke_host_function":
            soroban_invokes += 1
        if rtype not in PAYMENT_TYPES:
            continue
        src = rec.get("from") or rec.get("funder") or rec.get("source_account")
        dst = rec.get("to") or rec.get("account") or rec.get("into")
        amt = amount_of(rec)
        label = asset_label(rec)
        asset_volume[label] += amt
        asset_count[label] += 1
        ts = _parse_ts(rec.get("created_at"))
        for acct, other, is_sender in ((src, dst, True), (dst, src, False)):
            if not acct:
                continue
            o = touch(acct)
            o.payments += 1
            o.assets.add(label)
            if other:
                o.counterparties.add(other)
            if is_sender:
                o.sent += amt
            else:
                o.received += amt
            if ts and (o.last_seen is None or ts > o.last_seen):
                o.last_seen = ts
        if amt >= 10_000:
            large.append({
                "amount": amt, "asset": label, "from": src, "to": dst,
                "tx": rec.get("transaction_hash"), "at": rec.get("created_at"),
            })

    ranked = []
    for o in accounts.values():
        s = orbit_score(o)
        ranked.append({
            "account": o.account,
            "short": o.account[:6] + "…" + o.account[-4:],
            "volume": round(o.volume, 2),
            "sent": round(o.sent, 2),
            "received": round(o.received, 2),
            "payments": o.payments,
            "counterparties": len(o.counterparties),
            "assets": sorted(o.assets),
            "last_seen": o.last_seen.isoformat() if o.last_seen else None,
            **s,
        })
    ranked.sort(key=lambda r: (r["score"], r["volume"]), reverse=True)

    return {
        "accounts": ranked,
        "assets": [
            {"asset": a, "volume": round(vol, 2), "payments": asset_count[a]}
            for a, vol in asset_volume.most_common(12)
        ],
        "types": dict(type_count.most_common()),
        "soroban_invokes": soroban_invokes,
        "payment_records": sum(asset_count.values()),
        "large_payments": sorted(large, key=lambda x: -x["amount"])[:10],
    }


def network_pulse(ledgers: list[dict], transactions: list[dict]) -> dict:
    """Ledger cadence + success rate from the newest Horizon pages."""
    closes = [t for t in (_parse_ts(l.get("closed_at")) for l in ledgers) if t]
    closes.sort()
    gaps = [(b - a).total_seconds() for a, b in zip(closes, closes[1:])]
    ok = sum(1 for t in transactions if t.get("successful"))
    total = len(transactions)
    return {
        "latest_ledger": ledgers[0].get("sequence") if ledgers else None,
        "latest_ledger_hash": ledgers[0].get("hash") if ledgers else None,
        "latest_closed_at": ledgers[0].get("closed_at") if ledgers else None,
        "avg_close_seconds": round(sum(gaps) / len(gaps), 2) if gaps else None,
        "tx_sample": total,
        "tx_success_rate": round(ok / total, 4) if total else None,
        "tx_failed": total - ok,
        "ops_in_sample": sum(t.get("operation_count", 0) for t in transactions),
    }
