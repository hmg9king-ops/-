#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WORLD SIMULATOR — single-file edition
Python 3.10+ | Standard library only | SQLite persistence

A deterministic, auditable, extensible world simulation toolkit.
Security is represented only by high-level resilience and readiness indicators.
No tactical, weapons, or operational military modeling is implemented.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import random
import sqlite3
import sys
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, getcontext
from pathlib import Path
from typing import Any, Optional

getcontext().prec = 28
DB_DEFAULT = "world_simulator.db"
ZERO = Decimal("0")
ONE = Decimal("1")


def D(value: Any, default: str = "0") -> Decimal:
    """Convert input to a finite Decimal; reject NaN and Infinity."""
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        result = Decimal(default)
    if not result.is_finite():
        raise ValueError("NaN و Infinity مجاز نیستند.")
    return result


def decstr(value: Decimal) -> str:
    return format(value, "f")


def clamp(value: Decimal, low: Decimal, high: Decimal) -> Decimal:
    return max(low, min(high, value))


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def json_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return decstr(value)
    if hasattr(value, "__dataclass_fields__"):
        return asdict(value)
    raise TypeError(f"Cannot serialize {type(value).__name__}")


def stable_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=json_default)


@dataclass
class Country:
    id: str
    name: str
    region: str = "نامشخص"
    population: int = 1_000_000
    area_km2: Decimal = Decimal("10000")
    gdp: Decimal = Decimal("1000000000")
    treasury: Decimal = Decimal("100000000")
    debt: Decimal = ZERO
    tax_rate: Decimal = Decimal("0.15")
    inflation: Decimal = Decimal("0.03")
    unemployment: Decimal = Decimal("0.08")
    welfare: Decimal = Decimal("55")
    satisfaction: Decimal = Decimal("55")
    stability: Decimal = Decimal("70")
    education: Decimal = Decimal("50")
    technology: Decimal = Decimal("40")
    infrastructure: Decimal = Decimal("50")
    environment: Decimal = Decimal("70")
    water: Decimal = Decimal("70")
    energy_capacity: Decimal = Decimal("100")
    energy_demand: Decimal = Decimal("70")
    security_readiness: Decimal = Decimal("50")
    government: str = "جمهوری"
    policies: dict[str, Any] = field(default_factory=dict)
    goals: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    traits: dict[str, Decimal] = field(default_factory=lambda: {
        "risk_tolerance": Decimal("0.5"),
        "welfare_priority": Decimal("0.7"),
        "growth_priority": Decimal("0.6"),
        "cooperation": Decimal("0.5"),
        "debt_sensitivity": Decimal("0.6"),
        "long_term_focus": Decimal("0.6"),
    })
    memory: dict[str, list[dict[str, Any]]] = field(default_factory=lambda: {
        "recent": [], "decisions": [], "lessons": [], "relations": [], "crises": []
    })
    created_at: str = field(default_factory=now_iso)

    def validate(self) -> list[str]:
        errors = []
        if not self.id or not self.name.strip():
            errors.append("شناسه و نام کشور الزامی است.")
        if self.population < 0:
            errors.append(f"{self.name}: جمعیت منفی است.")
        if self.area_km2 < ZERO or self.gdp < ZERO or self.treasury < ZERO or self.debt < ZERO:
            errors.append(f"{self.name}: مقادیر مالی و مساحت نمی‌توانند منفی باشند.")
        for key in ("tax_rate", "unemployment"):
            if not ZERO <= getattr(self, key) <= ONE:
                errors.append(f"{self.name}: {key} باید بین صفر و یک باشد.")
        for key in ("welfare", "satisfaction", "stability", "education", "technology",
                    "infrastructure", "environment", "water", "security_readiness"):
            if not ZERO <= getattr(self, key) <= Decimal("100"):
                errors.append(f"{self.name}: {key} باید بین صفر و صد باشد.")
        for key, value in self.traits.items():
            if not D(value).is_finite() or not ZERO <= D(value) <= ONE:
                errors.append(f"{self.name}: ویژگی {key} باید بین صفر و یک باشد.")
        return errors


@dataclass
class Factory:
    id: str
    name: str
    country_id: str
    sector: str
    capacity: Decimal
    utilization: Decimal = Decimal("0.75")
    unit_price: Decimal = Decimal("100")
    unit_cost: Decimal = Decimal("65")
    energy_per_unit: Decimal = Decimal("0.1")
    workers: int = 100
    technology: Decimal = Decimal("1")
    demand: Decimal = Decimal("100000")
    active: bool = True
    market_share: Decimal = ZERO
    last_output: Decimal = ZERO
    last_revenue: Decimal = ZERO
    last_profit: Decimal = ZERO

    def validate(self) -> list[str]:
        errors = []
        if self.capacity < ZERO or self.unit_price < ZERO or self.unit_cost < ZERO:
            errors.append(f"کارخانه {self.name}: ظرفیت و قیمت/هزینه نامعتبر است.")
        if not ZERO <= self.utilization <= ONE:
            errors.append(f"کارخانه {self.name}: بهره‌برداری باید بین صفر و یک باشد.")
        if self.workers < 0 or self.technology <= ZERO or self.demand < ZERO:
            errors.append(f"کارخانه {self.name}: نیروی کار، فناوری یا تقاضا نامعتبر است.")
        return errors


@dataclass
class Contract:
    id: str
    exporter_id: str
    importer_id: str
    product: str
    quantity_per_turn: Decimal
    unit_price: Decimal
    turns_remaining: int
    active: bool = True


@dataclass
class WorldEvent:
    id: str
    turn: int
    kind: str
    title: str
    cause: str
    severity: Decimal
    countries: list[str]
    effects: dict[str, Any]
    status: str = "active"
    parent_event_id: Optional[str] = None
    created_at: str = field(default_factory=now_iso)


class Store:
    """SQLite state store plus append-only hash-chained event log."""

    def __init__(self, path: str = DB_DEFAULT):
        self.path = path
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self._schema()

    def _schema(self) -> None:
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS snapshots (
            turn INTEGER PRIMARY KEY, state_json TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS events (
            seq INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT UNIQUE NOT NULL,
            turn INTEGER NOT NULL, payload TEXT NOT NULL, previous_hash TEXT NOT NULL,
            event_hash TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ledger (
            id TEXT PRIMARY KEY, turn INTEGER NOT NULL, country_id TEXT NOT NULL,
            account TEXT NOT NULL, amount TEXT NOT NULL, description TEXT NOT NULL,
            source TEXT NOT NULL, created_at TEXT NOT NULL
        );
        """)
        self.db.commit()

    def set_meta(self, key: str, value: Any) -> None:
        self.db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (key, str(value)))
        self.db.commit()

    def get_meta(self, key: str, default: str = "") -> str:
        row = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def append_event(self, event: dict[str, Any]) -> str:
        previous = self.db.execute("SELECT event_hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        prev_hash = previous["event_hash"] if previous else "GENESIS"
        payload = stable_json(event)
        digest = hashlib.sha256((prev_hash + payload).encode("utf-8")).hexdigest()
        self.db.execute(
            "INSERT INTO events(event_id,turn,payload,previous_hash,event_hash,created_at) VALUES(?,?,?,?,?,?)",
            (event["id"], int(event.get("turn", 0)), payload, prev_hash, digest, now_iso())
        )
        self.db.commit()
        return digest

    def verify_chain(self) -> tuple[bool, Optional[int]]:
        previous = "GENESIS"
        rows = self.db.execute("SELECT seq,payload,previous_hash,event_hash FROM events ORDER BY seq").fetchall()
        for row in rows:
            expected = hashlib.sha256((previous + row["payload"]).encode("utf-8")).hexdigest()
            if row["previous_hash"] != previous or row["event_hash"] != expected:
                return False, row["seq"]
            previous = row["event_hash"]
        return True, None

    def ledger_entry(self, turn: int, country_id: str, account: str, amount: Decimal,
                     description: str, source: str) -> None:
        self.db.execute(
            "INSERT INTO ledger VALUES(?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), turn, country_id, account, decstr(amount), description, source, now_iso())
        )
        self.db.commit()

    def ledger_sum(self, turn: int, country_id: str, account: Optional[str] = None) -> Decimal:
        query = "SELECT amount FROM ledger WHERE turn=? AND country_id=?"
        args: list[Any] = [turn, country_id]
        if account:
            query += " AND account=?"
            args.append(account)
        return sum((D(row["amount"]) for row in self.db.execute(query, args)), ZERO)

    def save_snapshot(self, turn: int, state: dict[str, Any]) -> None:
        self.db.execute("INSERT OR REPLACE INTO snapshots VALUES(?,?,?)",
                        (turn, stable_json(state), now_iso()))
        self.db.commit()

    def load_latest(self) -> Optional[dict[str, Any]]:
        row = self.db.execute("SELECT state_json FROM snapshots ORDER BY turn DESC LIMIT 1").fetchone()
        return json.loads(row["state_json"]) if row else None

    def load_turn(self, turn: int) -> Optional[dict[str, Any]]:
        row = self.db.execute("SELECT state_json FROM snapshots WHERE turn=?", (turn,)).fetchone()
        return json.loads(row["state_json"]) if row else None

    def close(self) -> None:
        self.db.close()


class World:
    def __init__(self, db_path: str = DB_DEFAULT, seed: int = 7):
        self.store = Store(db_path)
        self.rng = random.Random(seed)
        self.turn = 0
        self.paused = False
        self.period_name = "ماه"
        self.countries: dict[str, Country] = {}
        self.factories: dict[str, Factory] = {}
        self.contracts: dict[str, Contract] = {}
        self.relations: dict[str, Decimal] = {}
        self.events: list[WorldEvent] = []
        self.market_prices: dict[str, Decimal] = {}
        self.forecasts: list[dict[str, Any]] = []
        self.pending_proposals: list[dict[str, Any]] = []
        self.settings = {"random_events": True, "auto_agents": True, "approval_required": False}
        self.causal_log: list[dict[str, Any]] = []
        self.load()

    @staticmethod
    def pair_key(a: str, b: str) -> str:
        return "|".join(sorted((a, b)))

    def add_country(self, name: str, country_id: Optional[str] = None, **kwargs: Any) -> Country:
        cid = country_id or str(uuid.uuid4())[:8]
        if cid in self.countries:
            raise ValueError("شناسه کشور تکراری است.")
        allowed = {k: v for k, v in kwargs.items() if k in Country.__dataclass_fields__}
        for key in ("area_km2", "gdp", "treasury", "debt", "tax_rate", "inflation", "unemployment",
                    "welfare", "satisfaction", "stability", "education", "technology", "infrastructure",
                    "environment", "water", "energy_capacity", "energy_demand", "security_readiness"):
            if key in allowed:
                allowed[key] = D(allowed[key])
        country = Country(id=cid, name=name, **allowed)
        errors = country.validate()
        if errors:
            raise ValueError("; ".join(errors))
        self.countries[cid] = country
        self._record("country_created", f"کشور {name} ایجاد شد", "اقدام راوی", [cid], {"country": cid})
        return country

    def add_factory(self, name: str, country_id: str, sector: str, capacity: Any,
                    unit_price: Any = 100, unit_cost: Any = 65, workers: int = 100,
                    demand: Any = 100000, utilization: Any = "0.75") -> Factory:
        if country_id not in self.countries:
            raise ValueError("کشور مالک پیدا نشد.")
        factory = Factory(str(uuid.uuid4())[:8], name, country_id, sector, D(capacity),
                          D(utilization), D(unit_price), D(unit_cost), workers=workers, demand=D(demand))
        errors = factory.validate()
        if errors:
            raise ValueError("; ".join(errors))
        self.factories[factory.id] = factory
        self._record("factory_created", f"کارخانه {name} ایجاد شد", "اقدام راوی", [country_id],
                     {"factory": factory.id, "sector": sector})
        return factory

    def set_relation(self, a: str, b: str, score: Any) -> None:
        if a == b or a not in self.countries or b not in self.countries:
            raise ValueError("دو کشور معتبر و متفاوت لازم است.")
        self.relations[self.pair_key(a, b)] = clamp(D(score), Decimal("-100"), Decimal("100"))
        self._record("diplomacy", "رابطه دیپلماتیک تغییر کرد", "اقدام راوی", [a, b],
                     {"score": decstr(self.relations[self.pair_key(a, b)])})

    def add_contract(self, exporter: str, importer: str, product: str, quantity: Any,
                     price: Any, turns: int) -> Contract:
        if exporter == importer or exporter not in self.countries or importer not in self.countries:
            raise ValueError("طرفین قرارداد معتبر نیستند.")
        if turns <= 0 or D(quantity) <= ZERO or D(price) < ZERO:
            raise ValueError("شرایط قرارداد نامعتبر است.")
        contract = Contract(str(uuid.uuid4())[:8], exporter, importer, product,
                            D(quantity), D(price), turns)
        self.contracts[contract.id] = contract
        self._record("trade_contract", "قرارداد تجاری ایجاد شد", "اقدام راوی", [exporter, importer],
                     {"contract": contract.id, "product": product})
        return contract

    def _record(self, kind: str, title: str, cause: str, countries: list[str],
                effects: dict[str, Any], severity: Any = 0, parent: Optional[str] = None) -> WorldEvent:
        event = WorldEvent(str(uuid.uuid4()), self.turn, kind, title, cause, D(severity),
                           countries, effects, parent_event_id=parent)
        self.events.append(event)
        self.store.append_event(asdict(event))
        return event

    def _ledger(self, country: Country, account: str, amount: Decimal,
                description: str, source: str) -> None:
        self.store.ledger_entry(self.turn, country.id, account, amount, description, source)

    def apply_policy(self, country_id: str, policy: str, value: Any) -> None:
        c = self.countries[country_id]
        if policy == "tax_rate":
            new_value = D(value)
            if not ZERO <= new_value <= Decimal("0.6"):
                raise ValueError("نرخ مالیات باید بین صفر و ۰٫۶ باشد.")
            c.tax_rate = new_value
        elif policy == "education_spending":
            c.policies[policy] = decstr(max(ZERO, D(value)))
        elif policy == "infrastructure_spending":
            c.policies[policy] = decstr(max(ZERO, D(value)))
        elif policy == "renewable_investment":
            c.policies[policy] = decstr(max(ZERO, D(value)))
        elif policy == "public_spending":
            c.policies[policy] = decstr(max(ZERO, D(value)))
        else:
            c.policies[policy] = value
        self._record("policy_change", f"سیاست {policy} تغییر کرد", "اقدام راوی", [country_id],
                     {"policy": policy, "value": value})

    def _factory_economy(self, country: Country) -> tuple[Decimal, Decimal, int, Decimal]:
        revenue = ZERO
        profit = ZERO
        jobs = 0
        energy = ZERO
        for f in self.factories.values():
            if f.country_id != country.id or not f.active:
                continue
            output = min(f.capacity * f.utilization * f.technology,
                         f.demand)
            sales = min(output, f.demand)
            rev = sales * f.unit_price
            variable_cost = sales * f.unit_cost
            wage_cost = D(f.workers) * Decimal("900")
            energy_use = output * f.energy_per_unit
            energy_cost = energy_use * Decimal("2")
            maintenance = f.capacity * Decimal("0.015")
            p = rev - variable_cost - wage_cost - energy_cost - maintenance
            f.last_output, f.last_revenue, f.last_profit = output, rev, p
            revenue += rev
            profit += p
            jobs += f.workers
            energy += energy_use
        return revenue, profit, jobs, energy

    def _market_update(self) -> None:
        sectors: dict[str, list[Factory]] = {}
        for f in self.factories.values():
            if f.active:
                sectors.setdefault(f.sector, []).append(f)
        for sector, factories in sectors.items():
            supply = sum((f.last_output for f in factories), ZERO)
            demand = sum((f.demand for f in factories), ZERO)
            ratio = demand / supply if supply > ZERO else Decimal("2")
            adjustment = clamp((ratio - ONE) * Decimal("0.08"), Decimal("-0.12"), Decimal("0.12"))
            for f in factories:
                f.unit_price = max(Decimal("0.01"), f.unit_price * (ONE + adjustment))
                f.market_share = f.last_output / supply if supply > ZERO else ZERO
            self.market_prices[sector] = sum((f.unit_price for f in factories), ZERO) / D(len(factories))

    def _finance_and_society(self, c: Country) -> dict[str, Decimal]:
        revenue, industry_profit, jobs, energy_used = self._factory_economy(c)
        tax_income = max(ZERO, c.gdp * c.tax_rate * Decimal("0.08"))
        wage_income = D(jobs) * Decimal("900")
        operating_cost = c.gdp * Decimal("0.045")
        public_spending = D(c.policies.get("public_spending", "0"))
        education_spending = D(c.policies.get("education_spending", "0"))
        infra_spending = D(c.policies.get("infrastructure_spending", "0"))
        green_spending = D(c.policies.get("renewable_investment", "0"))
        total_spending = operating_cost + public_spending + education_spending + infra_spending + green_spending
        net = tax_income - total_spending
        if net >= ZERO:
            c.treasury += net
        else:
            shortfall = -net
            cash_used = min(c.treasury, shortfall)
            c.treasury -= cash_used
            c.debt += shortfall - cash_used
        c.gdp = max(Decimal("1"), c.gdp + revenue * Decimal("0.35") + industry_profit * Decimal("0.15")
                    - operating_cost * Decimal("0.1"))
        self._ledger(c, "tax_income", tax_income, "درآمد مالیاتی دوره", "finance_engine")
        self._ledger(c, "industry_revenue_reference", revenue, "درآمد ناخالص صنایع؛ غیر از درآمد دولت", "industry_engine")
        self._ledger(c, "public_spending", -total_spending, "هزینه عمومی دوره", "finance_engine")
        self._ledger(c, "net_budget", net, "خالص بودجه دوره", "finance_engine")

        labor_force = max(1, int(c.population * 0.62))
        employment_ratio = min(1.0, jobs / labor_force) if jobs else 0.0
        c.unemployment = clamp(Decimal("0.12") - D(employment_ratio) * Decimal("0.04")
                               + (c.inflation * Decimal("0.2")), Decimal("0.02"), Decimal("0.35"))
        c.inflation = clamp(c.inflation + (energy_used / max(ONE, c.energy_capacity) - ONE) * Decimal("0.002"),
                            Decimal("-0.02"), Decimal("0.5"))
        c.energy_demand = max(ZERO, c.energy_demand * Decimal("0.99") + energy_used * Decimal("0.01"))
        energy_gap = max(ZERO, c.energy_demand - c.energy_capacity)
        c.infrastructure = clamp(c.infrastructure + (infra_spending / max(ONE, c.gdp) * Decimal("1000"))
                                 - Decimal("0.15"), ZERO, Decimal("100"))
        c.education = clamp(c.education + education_spending / max(ONE, c.gdp) * Decimal("700")
                            - Decimal("0.03"), ZERO, Decimal("100"))
        c.technology = clamp(c.technology + (c.education / Decimal("1000"))
                              + green_spending / max(ONE, c.gdp) * Decimal("100"), ZERO, Decimal("100"))
        c.environment = clamp(c.environment - energy_used / max(ONE, c.energy_capacity) * Decimal("0.02")
                              + green_spending / max(ONE, c.gdp) * Decimal("50"), ZERO, Decimal("100"))
        c.welfare = clamp(c.welfare + (c.gdp / max(ONE, c.population) / Decimal("1000"))
                          - c.unemployment * Decimal("10") - energy_gap * Decimal("0.02"), ZERO, Decimal("100"))
        c.satisfaction = clamp(c.satisfaction + (c.welfare - c.satisfaction) * Decimal("0.04")
                               - c.inflation * Decimal("8"), ZERO, Decimal("100"))
        c.stability = clamp(c.stability + (c.satisfaction - Decimal("50")) * Decimal("0.015")
                            - c.unemployment * Decimal("5"), ZERO, Decimal("100"))
        c.water = clamp(c.water - Decimal("0.1") + (c.environment - Decimal("50")) * Decimal("0.001"),
                        ZERO, Decimal("100"))
        c.population = max(0, int(c.population * (1 + float(Decimal("0.0008") - c.unemployment * Decimal("0.0005")))))
        c.security_readiness = clamp(c.security_readiness + (c.stability - Decimal("50")) * Decimal("0.005"),
                                     ZERO, Decimal("100"))
        return {"factory_revenue": revenue, "industry_profit": industry_profit,
                "tax_income": tax_income, "spending": total_spending, "net_budget": net,
                "energy_use": energy_used, "jobs": D(jobs)}

    def _agent_decision(self, c: Country) -> Optional[dict[str, Any]]:
        if not self.settings.get("auto_agents", True):
            return None
        options: list[dict[str, Any]] = []
        if c.unemployment > Decimal("0.10"):
            options.append({"action": "infrastructure_spending", "value": decstr(c.gdp * Decimal("0.002")),
                            "reason": "کاهش بیکاری و تقویت زیرساخت"})
        if c.education < Decimal("65"):
            options.append({"action": "education_spending", "value": decstr(c.gdp * Decimal("0.0015")),
                            "reason": "افزایش سرمایه انسانی در بلندمدت"})
        if c.environment < Decimal("55"):
            options.append({"action": "renewable_investment", "value": decstr(c.gdp * Decimal("0.001")),
                            "reason": "کاهش فشار محیط‌زیستی"})
        if c.debt > c.gdp * Decimal("0.8") and c.tax_rate < Decimal("0.35"):
            options.append({"action": "tax_rate", "value": decstr(min(Decimal("0.35"), c.tax_rate + Decimal("0.01"))),
                            "reason": "تقویت درآمد پایدار دولت"})
        if not options:
            return None
        # Personality weights rank choices; this is a transparent heuristic agent, not an external LLM.
        def score(item: dict[str, Any]) -> Decimal:
            action = item["action"]
            if action == "education_spending":
                return c.traits["long_term_focus"] * c.traits["growth_priority"]
            if action == "infrastructure_spending":
                return c.traits["growth_priority"] + c.traits["welfare_priority"] / 2
            if action == "renewable_investment":
                return c.traits["long_term_focus"] * c.traits["cooperation"]
            return c.traits["debt_sensitivity"] * (ONE - c.traits["risk_tolerance"])
        chosen = max(options, key=score)
        decision = {"turn": self.turn, "country_id": c.id, **chosen,
                    "score": decstr(score(chosen)), "status": "proposed"}
        c.memory["decisions"].append(decision)
        c.memory["recent"].append({"turn": self.turn, "type": "decision", "action": chosen["action"]})
        c.memory["decisions"] = c.memory["decisions"][-100:]
        if self.settings.get("approval_required"):
            self.pending_proposals.append(decision)
        else:
            self.apply_policy(c.id, chosen["action"], chosen["value"])
            decision["status"] = "applied"
        return decision

    def _random_event(self) -> Optional[WorldEvent]:
        if not self.settings.get("random_events") or not self.countries:
            return None
        c = self.rng.choice(list(self.countries.values()))
        stress = (c.debt / max(ONE, c.gdp)) + c.unemployment + c.inflation
        probability = float(clamp(stress * Decimal("0.015"), Decimal("0.002"), Decimal("0.08")))
        if self.rng.random() >= probability:
            return None
        kind = self.rng.choice(["supply_disruption", "weather_stress", "market_slowdown"])
        severity = D(str(round(self.rng.uniform(0.1, 0.6), 3)))
        if kind == "supply_disruption":
            c.gdp *= ONE - severity * Decimal("0.01")
            c.inflation += severity * Decimal("0.005")
            title = "اختلال زنجیره تأمین"
            effects = {"gdp_factor": decstr(ONE - severity * Decimal("0.01"))}
        elif kind == "weather_stress":
            c.water = max(ZERO, c.water - severity * Decimal("5"))
            c.environment = max(ZERO, c.environment - severity * Decimal("2"))
            title = "تنش زیست‌محیطی"
            effects = {"water_change": decstr(-severity * Decimal("5"))}
        else:
            c.gdp *= ONE - severity * Decimal("0.008")
            title = "کاهش موقت تقاضای بازار"
            effects = {"gdp_factor": decstr(ONE - severity * Decimal("0.008"))}
        return self._record(kind, title, "رویداد احتمالی مبتنی بر شرایط کشور", [c.id], effects, severity)

    def advance(self, periods: int = 1) -> list[dict[str, Any]]:
        if periods < 1 or periods > 1000:
            raise ValueError("تعداد دوره باید بین ۱ تا ۱۰۰۰ باشد.")
        reports = []
        for _ in range(periods):
            if self.paused:
                break
            self.turn += 1
            period = {"turn": self.turn, "countries": {}, "decisions": [], "events": []}
            for c in list(self.countries.values()):
                finance = self._finance_and_society(c)
                period["countries"][c.id] = finance
            self._market_update()
            for c in list(self.countries.values()):
                decision = self._agent_decision(c)
                if decision:
                    period["decisions"].append(decision)
            event = self._random_event()
            if event:
                period["events"].append(asdict(event))
            self._update_diplomacy()
            self._update_contracts()
            self._detect_anomalies()
            self._record("turn_completed", f"دوره {self.turn} تکمیل شد", "world_engine",
                         list(self.countries), {"country_count": len(self.countries)})
            self.store.save_snapshot(self.turn, self.to_dict())
            reports.append(period)
        return reports

    def _update_diplomacy(self) -> None:
        ids = list(self.countries)
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                key = self.pair_key(a, b)
                score = self.relations.get(key, ZERO)
                ca, cb = self.countries[a], self.countries[b]
                shared_trade = any(x.active and {x.exporter_id, x.importer_id} == {a, b}
                                   for x in self.contracts.values())
                if shared_trade:
                    score += Decimal("0.15") * min(ca.traits["cooperation"], cb.traits["cooperation"])
                score += ((ca.stability + cb.stability) / 2 - Decimal("50")) * Decimal("0.0005")
                self.relations[key] = clamp(score, Decimal("-100"), Decimal("100"))

    def _update_contracts(self) -> None:
        for contract in self.contracts.values():
            if not contract.active:
                continue
            exporter = self.countries.get(contract.exporter_id)
            importer = self.countries.get(contract.importer_id)
            if not exporter or not importer:
                contract.active = False
                continue
            value = contract.quantity_per_turn * contract.unit_price
            exporter.treasury += value
            cash_used = min(importer.treasury, value)
            importer.treasury -= cash_used
            importer.debt += value - cash_used
            self._ledger(exporter, "export_receipt", value, f"صادرات {contract.product}", contract.id)
            self._ledger(importer, "import_payment", -value, f"واردات {contract.product}", contract.id)
            contract.turns_remaining -= 1
            if contract.turns_remaining <= 0:
                contract.active = False

    def _detect_anomalies(self) -> list[str]:
        warnings = []
        for f in self.factories.values():
            errors = f.validate()
            if errors:
                warnings.extend(errors)
            if f.last_output > f.capacity * f.technology + Decimal("0.000001"):
                warnings.append(f"تولید غیرعادی کارخانه {f.name}")
        for c in self.countries.values():
            warnings.extend(c.validate())
            if c.debt > c.gdp * 2:
                warnings.append(f"{c.name}: نسبت بدهی به تولید ناخالص داخلی بسیار بالاست.")
            if c.energy_demand > c.energy_capacity * Decimal("1.2"):
                warnings.append(f"{c.name}: فشار شدید بر ظرفیت انرژی.")
        for warning in warnings:
            self._record("anomaly", "هشدار اعتبارسنجی/ناهنجاری", warning, [], {"warning": warning}, 0)
        return warnings

    def forecast(self, country_id: str, periods: int = 12) -> dict[str, Any]:
        if country_id not in self.countries or not 1 <= periods <= 120:
            raise ValueError("کشور یا افق پیش‌بینی نامعتبر است.")
        c = self.countries[country_id]
        baseline = copy.deepcopy(c)
        results = {}
        for name, factor in (("optimistic", Decimal("1.015")),
                              ("baseline", Decimal("1.0")),
                              ("pessimistic", Decimal("0.985"))):
            gdp = baseline.gdp
            debt = baseline.debt
            welfare = baseline.welfare
            path = []
            for n in range(1, periods + 1):
                gdp *= factor + (baseline.technology - Decimal("40")) / Decimal("10000")
                debt = max(ZERO, debt + max(ZERO, baseline.gdp * Decimal("0.01") - baseline.treasury * Decimal("0.002")))
                welfare = clamp(welfare + (baseline.education - Decimal("50")) * Decimal("0.0005")
                                - baseline.unemployment * Decimal("0.02"), ZERO, Decimal("100"))
                path.append({"period": n, "gdp": decstr(gdp), "debt": decstr(debt), "welfare": decstr(welfare)})
            results[name] = path
        forecast = {"country_id": country_id, "created_at": now_iso(), "horizon": periods,
                    "assumptions": "سناریوهای ساده و قطعی؛ پیش‌بینی تضمین‌شده نیست.", "scenarios": results}
        self.forecasts.append(forecast)
        return forecast

    def resolve_proposal(self, index: int, approve: bool) -> dict[str, Any]:
        if index < 0 or index >= len(self.pending_proposals):
            raise ValueError("شماره پیشنهاد معتبر نیست.")
        proposal = self.pending_proposals.pop(index)
        proposal["status"] = "approved" if approve else "rejected"
        if approve:
            self.apply_policy(proposal["country_id"], proposal["action"], proposal["value"])
        self._record("proposal_resolution", "پیشنهاد عامل تعیین تکلیف شد", "اقدام راوی",
                     [proposal["country_id"]], {"proposal": proposal, "approved": approve})
        return proposal

    def simulate_scenario(self, country_id: str, policy: str, value: Any, periods: int = 3) -> dict[str, Any]:
        clone = World(":memory:", seed=11)
        clone.restore_dict(self.to_dict())
        clone.apply_policy(country_id, policy, value)
        before = clone.countries[country_id].gdp
        clone.advance(periods)
        after = clone.countries[country_id].gdp
        result = {"country_id": country_id, "policy": policy, "value": value,
                  "periods": periods, "gdp_before": decstr(before), "gdp_after": decstr(after),
                  "gdp_change": decstr(after - before), "isolated": True}
        clone.store.close()
        return result

    def report_country(self, country_id: str) -> dict[str, Any]:
        c = self.countries[country_id]
        factories = [asdict(f) for f in self.factories.values() if f.country_id == country_id]
        relations = {key: decstr(value) for key, value in self.relations.items() if country_id in key.split("|")}
        return {"turn": self.turn, "country": asdict(c), "factories": factories,
                "relations": relations, "warnings": self._country_warnings(c)}

    def _country_warnings(self, c: Country) -> list[str]:
        out = []
        if c.debt > c.gdp:
            out.append("بدهی از تولید ناخالص داخلی بیشتر است.")
        if c.unemployment > Decimal("0.12"):
            out.append("بیکاری بالاتر از محدوده هدف نمونه است.")
        if c.water < Decimal("30"):
            out.append("ذخایر/شاخص آب پایین است.")
        if c.stability < Decimal("35"):
            out.append("ثبات اجتماعی نیازمند توجه است.")
        return out

    def report_world(self) -> dict[str, Any]:
        return {"turn": self.turn, "country_count": len(self.countries),
                "factory_count": len(self.factories),
                "countries": [{"id": c.id, "name": c.name, "gdp": decstr(c.gdp),
                               "debt": decstr(c.debt), "welfare": decstr(c.welfare),
                               "stability": decstr(c.stability)} for c in self.countries.values()],
                "active_events": [asdict(e) for e in self.events if e.status == "active"][-30:],
                "pending_proposals": self.pending_proposals[-30:]}

    def narrator_answer(self, question: str) -> str:
        q = question.strip().lower()
        if not self.countries:
            return "هنوز کشوری در جهان ثبت نشده است."
        if any(word in q for word in ("بحران", "بحرانی", "مشکل", "هشدار")):
            ranked = sorted(self.countries.values(), key=lambda c: c.stability + c.welfare - c.unemployment * 100)
            c = ranked[0]
            return (f"کشوری که در شاخص ترکیبی نمونه نیازمند توجه بیشتری است: {c.name}. "
                    f"ثبات={c.stability}، رفاه={c.welfare}، بیکاری={c.unemployment}. "
                    f"این رتبه‌بندی تشخیص قطعی بحران نیست؛ شاخص‌های تفصیلی را بررسی کنید.")
        if any(word in q for word in ("رشد", "بیشترین")):
            c = max(self.countries.values(), key=lambda x: x.gdp)
            return f"بیشترین GDP فعلی متعلق به {c.name} با مقدار {c.gdp} است. این مقدار سطح GDP است، نه نرخ رشد."
        if any(word in q for word in ("بدهی", "مالی", "اقتصاد")):
            c = max(self.countries.values(), key=lambda x: x.debt / max(ONE, x.gdp))
            return (f"بالاترین نسبت بدهی به GDP در داده‌های فعلی متعلق به {c.name} است: "
                    f"{(c.debt / max(ONE, c.gdp) * 100):.2f} درصد.")
        return ("داده‌های جهان آماده تحلیل است. نام کشور یا شاخص موردنظر را مشخص کنید؛ "
                "برای نمونه: گزارش کشور، بدهی، اقتصاد، بحران یا روابط.")

    def audit(self) -> dict[str, Any]:
        chain_ok, bad_seq = self.store.verify_chain()
        errors = []
        for c in self.countries.values():
            errors.extend(c.validate())
        for f in self.factories.values():
            errors.extend(f.validate())
        return {"hash_chain_valid": chain_ok, "first_invalid_sequence": bad_seq,
                "validation_errors": errors, "country_count": len(self.countries),
                "factory_count": len(self.factories), "turn": self.turn}

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": 1, "turn": self.turn, "paused": self.paused,
            "period_name": self.period_name, "settings": self.settings,
            "countries": {k: asdict(v) for k, v in self.countries.items()},
            "factories": {k: asdict(v) for k, v in self.factories.items()},
            "contracts": {k: asdict(v) for k, v in self.contracts.items()},
            "relations": {k: decstr(v) for k, v in self.relations.items()},
            "events": [asdict(v) for v in self.events],
            "market_prices": {k: decstr(v) for k, v in self.market_prices.items()},
            "pending_proposals": self.pending_proposals,
            "causal_log": self.causal_log,
        }

    def restore_dict(self, data: dict[str, Any]) -> None:
        version = int(data.get("version", 1))
        if version != 1:
            raise ValueError(f"نسخه ذخیره‌سازی پشتیبانی نمی‌شود: {version}")
        self.turn = int(data.get("turn", 0))
        self.paused = bool(data.get("paused", False))
        self.period_name = data.get("period_name", "ماه")
        self.settings.update(data.get("settings", {}))
        self.countries = {}
        for key, raw in data.get("countries", {}).items():
            raw = dict(raw)
            decimal_fields = set(Country.__dataclass_fields__) - {"id", "name", "region", "population",
                "government", "policies", "goals", "problems", "traits", "memory", "created_at"}
            for field_name in decimal_fields:
                raw[field_name] = D(raw.get(field_name, 0))
            raw["traits"] = {k: D(v) for k, v in raw.get("traits", {}).items()}
            self.countries[key] = Country(**raw)
        self.factories = {}
        for key, raw in data.get("factories", {}).items():
            raw = dict(raw)
            for name in ("capacity", "utilization", "unit_price", "unit_cost", "energy_per_unit",
                         "technology", "demand", "market_share", "last_output", "last_revenue", "last_profit"):
                raw[name] = D(raw.get(name, 0))
            self.factories[key] = Factory(**raw)
        self.contracts = {}
        for key, raw in data.get("contracts", {}).items():
            raw = dict(raw)
            raw["quantity_per_turn"], raw["unit_price"] = D(raw["quantity_per_turn"]), D(raw["unit_price"])
            self.contracts[key] = Contract(**raw)
        self.relations = {k: D(v) for k, v in data.get("relations", {}).items()}
        self.events = []
        for raw in data.get("events", []):
            raw = dict(raw)
            raw["severity"] = D(raw.get("severity", 0))
            self.events.append(WorldEvent(**raw))
        self.market_prices = {k: D(v) for k, v in data.get("market_prices", {}).items()}
        self.pending_proposals = data.get("pending_proposals", [])
        self.causal_log = data.get("causal_log", [])

    def save(self) -> None:
        self.store.save_snapshot(self.turn, self.to_dict())

    def load(self) -> None:
        data = self.store.load_latest()
        if data:
            self.restore_dict(data)

    def rollback(self, turn: int) -> None:
        data = self.store.load_turn(turn)
        if not data:
            raise ValueError("ذخیره‌ای برای این دوره پیدا نشد.")
        self.restore_dict(data)
        self._record("rollback", f"بازیابی وضعیت دوره {turn}", "اقدام راوی", list(self.countries),
                     {"restored_turn": turn})


def print_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2, default=json_default))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="موتور یک‌فایلی شبیه‌ساز جهان")
    parser.add_argument("--db", default=DB_DEFAULT, help="مسیر پایگاه داده SQLite")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="ساخت جهان نمونه")
    p.add_argument("--demo", action="store_true", help="افزودن کشورها و کارخانه نمونه")

    p = sub.add_parser("add-country", help="افزودن کشور")
    p.add_argument("name")
    p.add_argument("--id")
    p.add_argument("--population", type=int, default=1000000)
    p.add_argument("--gdp", default="1000000000")
    p.add_argument("--treasury", default="100000000")

    p = sub.add_parser("add-factory", help="افزودن کارخانه")
    p.add_argument("country_id")
    p.add_argument("name")
    p.add_argument("sector")
    p.add_argument("--capacity", required=True)
    p.add_argument("--price", default="100")
    p.add_argument("--cost", default="65")
    p.add_argument("--workers", type=int, default=100)
    p.add_argument("--demand", default="100000")

    p = sub.add_parser("advance", help="اجرای یک یا چند دوره")
    p.add_argument("--periods", type=int, default=1)

    p = sub.add_parser("report", help="گزارش جهان یا کشور")
    p.add_argument("--country")

    p = sub.add_parser("policy", help="تغییر سیاست کشور")
    p.add_argument("country_id")
    p.add_argument("name")
    p.add_argument("value")

    p = sub.add_parser("relation", help="تنظیم رابطه دیپلماتیک")
    p.add_argument("country_a")
    p.add_argument("country_b")
    p.add_argument("score")

    p = sub.add_parser("trade", help="ایجاد قرارداد تجاری")
    p.add_argument("exporter")
    p.add_argument("importer")
    p.add_argument("product")
    p.add_argument("quantity")
    p.add_argument("price")
    p.add_argument("--turns", type=int, default=12)

    p = sub.add_parser("forecast", help="پیش‌بینی سناریویی")
    p.add_argument("country_id")
    p.add_argument("--periods", type=int, default=12)

    p = sub.add_parser("scenario", help="آزمایش سیاست بدون تغییر جهان اصلی")
    p.add_argument("country_id")
    p.add_argument("policy")
    p.add_argument("value")
    p.add_argument("--periods", type=int, default=3)

    p = sub.add_parser("ask", help="پرسش از دستیار راوی")
    p.add_argument("question")

    p = sub.add_parser("approve", help="تأیید پیشنهاد عامل؛ شماره از گزارش پیشنهادها")
    p.add_argument("index", type=int)
    p = sub.add_parser("reject", help="رد پیشنهاد عامل")
    p.add_argument("index", type=int)

    sub.add_parser("audit", help="اعتبارسنجی و بررسی زنجیره هش")
    sub.add_parser("pause", help="توقف زمان")
    sub.add_parser("resume", help="ادامه زمان")
    p = sub.add_parser("rollback", help="بازیابی snapshot یک دوره")
    p.add_argument("turn", type=int)
    sub.add_parser("save", help="ذخیره وضعیت فعلی")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    world = World(args.db)
    try:
        if args.command == "init":
            if args.demo and not world.countries:
                a = world.add_country("آریانا", "ARI", population=12_000_000,
                                      gdp="85000000000", treasury="12000000000")
                b = world.add_country("نورستان", "NOR", population=7_000_000,
                                      gdp="42000000000", treasury="6000000000")
                world.add_factory("فولاد آریانا", a.id, "steel", "120000", "900", "620", 1800, "100000")
                world.add_factory("غذای نورستان", b.id, "food", "90000", "80", "51", 900, "85000")
                world.set_relation(a.id, b.id, 25)
            world.save()
            print("جهان مقداردهی و ذخیره شد.")
        elif args.command == "add-country":
            c = world.add_country(args.name, args.id, population=args.population,
                                  gdp=args.gdp, treasury=args.treasury)
            world.save()
            print_json(asdict(c))
        elif args.command == "add-factory":
            f = world.add_factory(args.name, args.country_id, args.sector, args.capacity,
                                  args.price, args.cost, args.workers, args.demand)
            world.save()
            print_json(asdict(f))
        elif args.command == "advance":
            print_json(world.advance(args.periods))
        elif args.command == "report":
            print_json(world.report_country(args.country) if args.country else world.report_world())
        elif args.command == "policy":
            world.apply_policy(args.country_id, args.name, args.value)
            world.save()
            print("سیاست ثبت شد.")
        elif args.command == "relation":
            world.set_relation(args.country_a, args.country_b, args.score)
            world.save()
            print("رابطه ثبت شد.")
        elif args.command == "trade":
            contract = world.add_contract(args.exporter, args.importer, args.product,
                                          args.quantity, args.price, args.turns)
            world.save()
            print_json(asdict(contract))
        elif args.command == "forecast":
            print_json(world.forecast(args.country_id, args.periods))
        elif args.command == "scenario":
            print_json(world.simulate_scenario(args.country_id, args.policy, args.value, args.periods))
        elif args.command == "ask":
            print(world.narrator_answer(args.question))
        elif args.command == "approve":
            print_json(world.resolve_proposal(args.index, True))
            world.save()
        elif args.command == "reject":
            print_json(world.resolve_proposal(args.index, False))
            world.save()
        elif args.command == "audit":
            print_json(world.audit())
        elif args.command == "pause":
            world.paused = True
            world.save()
            print("زمان متوقف شد.")
        elif args.command == "resume":
            world.paused = False
            world.save()
            print("زمان ادامه یافت.")
        elif args.command == "rollback":
            world.rollback(args.turn)
            world.save()
            print(f"وضعیت دوره {args.turn} بازیابی شد.")
        elif args.command == "save":
            world.save()
            print("ذخیره شد.")
        return 0
    except (ValueError, KeyError, sqlite3.Error) as exc:
        print(f"خطا: {exc}", file=sys.stderr)
        return 2
    finally:
        world.store.close()


if __name__ == "__main__":
    raise SystemExit(main())
