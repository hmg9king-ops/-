#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
شبیه‌ساز مستقل مدیریت جهان و کشورها
Python 3.10+ | فقط کتابخانه استاندارد

اجرا:
  python world_simulator.py                 رابط گرافیکی (Tkinter)
  python world_simulator.py --demo          اجرای یک دوره و گزارش متنی
  python world_simulator.py --periods 12    اجرای ۱۲ دوره
  python world_simulator.py --self-test     اجرای آزمون‌های خودکار

این نسخه یک هسته واقعی و قابل توسعه است؛ مدل‌سازی آن کلان و انتزاعی است،
نه پیش‌بینی اقتصادی دنیای واقعی. عامل‌ها الگوریتمی/چندمعیاره‌اند و LLM نیستند.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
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
D = Decimal
ZERO = D("0")
ONE = D("1")
HUNDRED = D("100")
DB_FILE = Path(__file__).with_name("world_simulator.sqlite3")
LOG_FILE = Path(__file__).with_name("world_simulator.log")
SCHEMA_VERSION = 1

logging.basicConfig(filename=LOG_FILE, level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s",
                    encoding="utf-8")
log = logging.getLogger("worldsim")


def number(value: Any) -> Decimal:
    try:
        result = value if isinstance(value, Decimal) else D(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"عدد نامعتبر: {value!r}") from exc
    if not result.is_finite():
        raise ValueError("NaN و Infinity مجاز نیستند.")
    return result


def clamp(value: Decimal, low: Decimal = ZERO, high: Decimal = HUNDRED) -> Decimal:
    return max(low, min(high, value))


def uid() -> str:
    return str(uuid.uuid4())


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def encode(obj: Any) -> Any:
    if isinstance(obj, Decimal):
        return str(obj)
    if hasattr(obj, "__dataclass_fields__"):
        return asdict(obj)
    raise TypeError(type(obj).__name__)


def canonical(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=encode)


def dec_fields(data: dict, names: tuple[str, ...]) -> dict:
    for name in names:
        if name in data:
            data[name] = number(data[name])
    return data


@dataclass
class Country:
    name: str
    region: str = "نامشخص"
    country_id: str = field(default_factory=uid)
    flag: str = "🏳️"
    area_km2: Decimal = D("100000")
    population: int = 5_000_000
    birth_rate: Decimal = D("0.014")       # نرخ سالانه؛ هر دوره یک ماه است
    death_rate: Decimal = D("0.008")
    net_migration: int = 0                 # نفر در ماه
    gdp: Decimal = D("1000000")            # واحد پولی مدل
    cash: Decimal = D("250000")
    debt: Decimal = ZERO
    tax_rate: Decimal = D("0.15")
    welfare: Decimal = D("55")
    satisfaction: Decimal = D("55")
    stability: Decimal = D("60")
    security: Decimal = D("60")
    infrastructure: Decimal = D("45")
    technology: Decimal = D("35")
    education: Decimal = D("50")
    health: Decimal = D("50")
    energy_capacity: Decimal = D("100")
    energy_demand: Decimal = D("80")
    unemployment: Decimal = D("0.08")
    governance: Decimal = D("50")
    reputation: Decimal = D("50")
    resources: dict[str, Decimal] = field(default_factory=dict)
    policies: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=utcnow)

    def validate(self) -> None:
        if not self.name.strip():
            raise ValueError("نام کشور الزامی است.")
        if self.population < 0 or self.area_km2 < 0 or self.cash < 0 or self.debt < 0:
            raise ValueError("جمعیت، مساحت، خزانه و بدهی نمی‌توانند منفی باشند.")
        if not ZERO <= self.tax_rate <= ONE:
            raise ValueError("نرخ مالیات باید بین صفر و یک باشد.")
        for key in ("birth_rate", "death_rate", "unemployment"):
            value = number(getattr(self, key))
            if not ZERO <= value <= ONE:
                raise ValueError(f"{key} خارج از محدوده است.")
        for key in ("welfare", "satisfaction", "stability", "security",
                    "infrastructure", "technology", "education", "health",
                    "governance", "reputation"):
            setattr(self, key, clamp(number(getattr(self, key))))
        self.gdp = number(self.gdp)
        self.energy_capacity = max(ZERO, number(self.energy_capacity))
        self.energy_demand = max(ZERO, number(self.energy_demand))
        self.resources = {str(k): max(ZERO, number(v)) for k, v in self.resources.items()}


@dataclass
class Industry:
    country_id: str
    name: str
    sector: str
    capacity: Decimal
    price: Decimal
    unit_cost: Decimal
    employees: int
    utilization: Decimal = D("0.75")
    technology: Decimal = ONE
    automation: Decimal = ZERO
    demand: Decimal = D("100000")
    active: bool = True
    industry_id: str = field(default_factory=uid)
    last_output: Decimal = ZERO
    last_revenue: Decimal = ZERO
    last_cost: Decimal = ZERO

    def validate(self) -> None:
        if not self.name.strip() or not self.sector.strip():
            raise ValueError("نام و بخش صنعت الزامی است.")
        for key in ("capacity", "price", "unit_cost", "utilization", "technology",
                    "automation", "demand"):
            setattr(self, key, number(getattr(self, key)))
        if self.capacity < 0 or self.price < 0 or self.unit_cost < 0 or self.demand < 0:
            raise ValueError("ظرفیت، قیمت، هزینه و تقاضا نباید منفی باشند.")
        if self.employees < 0 or not ZERO <= self.utilization <= ONE:
            raise ValueError("تعداد کارکنان یا بهره‌برداری نامعتبر است.")
        if not ZERO <= self.automation <= ONE or self.technology <= 0:
            raise ValueError("خودکارسازی یا فناوری نامعتبر است.")


@dataclass
class LedgerEntry:
    entry_id: str
    country_id: str
    period: int
    kind: str
    account: str
    amount: Decimal
    reason: str
    created_at: str = field(default_factory=utcnow)


@dataclass
class WorldEvent:
    event_id: str
    period: int
    kind: str
    title: str
    cause: str
    country_ids: list[str]
    severity: Decimal
    effects: dict[str, Any]
    created_at: str = field(default_factory=utcnow)


@dataclass
class AgentProfile:
    country_id: str
    personality: str = "توسعه‌گرا"
    risk_tolerance: Decimal = D("0.5")
    priorities: dict[str, Decimal] = field(default_factory=lambda: {
        "economy": D("0.25"), "welfare": D("0.25"),
        "stability": D("0.20"), "technology": D("0.15"),
        "diplomacy": D("0.15")})
    goals: list[str] = field(default_factory=lambda: ["رشد پایدار", "افزایش رفاه"])
    memory: list[dict] = field(default_factory=list)
    last_decision: dict = field(default_factory=dict)


class Store:
    """ذخیره اتمیک snapshot و دفتر رویداد append-only در SQLite."""
    def __init__(self, path: str | Path = DB_FILE):
        self.path = str(path)
        self._init()

    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def _init(self):
        with self.connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS snapshots(id INTEGER PRIMARY KEY CHECK(id=1),
                version INTEGER NOT NULL, payload TEXT NOT NULL, saved_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS event_log(seq INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT UNIQUE NOT NULL, period INTEGER NOT NULL,
                payload TEXT NOT NULL, previous_hash TEXT NOT NULL, digest TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS ledger(entry_id TEXT PRIMARY KEY, period INTEGER NOT NULL,
                country_id TEXT NOT NULL, payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS agent_memory(memory_id TEXT PRIMARY KEY,
                country_id TEXT NOT NULL, period INTEGER NOT NULL, payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS checkpoints(id INTEGER PRIMARY KEY AUTOINCREMENT,
                seq INTEGER NOT NULL, digest TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS idx_events_period ON event_log(period);
            CREATE INDEX IF NOT EXISTS idx_ledger_country_period ON ledger(country_id,period);
            """)
            db.execute("INSERT OR IGNORE INTO meta VALUES('schema_version',?)",
                       (str(SCHEMA_VERSION),))

    def append_event(self, event: dict) -> str:
        payload = canonical(event)
        with self.connect() as db:
            old = db.execute("SELECT digest FROM event_log ORDER BY seq DESC LIMIT 1").fetchone()
            prev = old["digest"] if old else "GENESIS"
            digest = hashlib.sha256((prev + payload).encode("utf-8")).hexdigest()
            db.execute("INSERT INTO event_log(event_id,period,payload,previous_hash,digest) VALUES(?,?,?,?,?)",
                       (event["event_id"], event["period"], payload, prev, digest))
            return digest

    def append_ledger(self, entry: LedgerEntry):
        with self.connect() as db:
            db.execute("INSERT INTO ledger VALUES(?,?,?,?)",
                       (entry.entry_id, entry.period, entry.country_id, canonical(entry)))

    def save_memory(self, country_id: str, period: int, record: dict):
        with self.connect() as db:
            db.execute("INSERT OR IGNORE INTO agent_memory VALUES(?,?,?,?)",
                       (record["memory_id"], country_id, period, canonical(record)))

    def save(self, world: "World"):
        payload = canonical(world.snapshot())
        # تراکنش واحد؛ نسخه قبلی تا commit موفق حفظ می‌شود.
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT OR REPLACE INTO snapshots VALUES(1,?,?,?)",
                       (SCHEMA_VERSION, payload, utcnow()))
            db.execute("COMMIT")

    def load(self) -> Optional[dict]:
        with self.connect() as db:
            row = db.execute("SELECT version,payload FROM snapshots WHERE id=1").fetchone()
        if not row:
            return None
        if row["version"] != SCHEMA_VERSION:
            raise RuntimeError(f"نسخه ذخیره ناسازگار است: {row['version']}")
        return json.loads(row["payload"])

    def verify_chain(self) -> tuple[bool, int, str]:
        previous = "GENESIS"
        with self.connect() as db:
            rows = db.execute("SELECT * FROM event_log ORDER BY seq").fetchall()
            checkpoint = db.execute("SELECT seq,digest FROM checkpoints ORDER BY id DESC LIMIT 1").fetchone()
        for row in rows:
            expected = hashlib.sha256((previous + row["payload"]).encode("utf-8")).hexdigest()
            if row["previous_hash"] != previous or row["digest"] != expected:
                return False, row["seq"], "زنجیره هش ناسازگار است."
            previous = row["digest"]
        if checkpoint and (checkpoint["seq"] > len(rows) or
                           rows[checkpoint["seq"] - 1]["digest"] != checkpoint["digest"]):
            return False, checkpoint["seq"], "نقطه کنترل با تاریخچه تطبیق ندارد."
        return True, len(rows), previous

    def checkpoint(self):
        with self.connect() as db:
            row = db.execute("SELECT seq,digest FROM event_log ORDER BY seq DESC LIMIT 1").fetchone()
            if row:
                db.execute("INSERT INTO checkpoints(seq,digest,created_at) VALUES(?,?,?)",
                           (row["seq"], row["digest"], utcnow()))

    def history(self, limit: int = 100) -> list[dict]:
        with self.connect() as db:
            rows = db.execute("SELECT payload FROM event_log ORDER BY seq DESC LIMIT ?",
                              (limit,)).fetchall()
        return [json.loads(r["payload"]) for r in rows]


class FinanceEngine:
    def __init__(self, world: "World"):
        self.world = world

    def post(self, country: Country, kind: str, account: str,
             amount: Decimal, reason: str, transaction_id: Optional[str] = None):
        amount = number(amount)
        if amount < ZERO or kind not in {"income", "expense"}:
            raise ValueError("تراکنش مالی نامعتبر است.")
        entry_id = transaction_id or uid()
        if entry_id in self.world.ledger_ids:
            raise ValueError("تراکنش تکراری رد شد.")
        if kind == "expense" and amount > country.cash:
            raise ValueError("موجودی خزانه برای هزینه کافی نیست.")
        country.cash += amount if kind == "income" else -amount
        entry = LedgerEntry(entry_id, country.country_id, self.world.period,
                            kind, account, amount, reason)
        self.world.ledger.append(entry)
        self.world.ledger_ids.add(entry_id)
        self.world.store.append_ledger(entry)
        self.world.emit("ledger.posted", reason, [country.country_id],
                        {"entry_id": entry_id, "kind": kind, "amount": amount,
                         "account": account})
        return entry

    def period_totals(self, country_id: str, period: Optional[int] = None):
        entries = [e for e in self.world.ledger if e.country_id == country_id
                   and (period is None or e.period == period)]
        income = sum((e.amount for e in entries if e.kind == "income"), ZERO)
        expense = sum((e.amount for e in entries if e.kind == "expense"), ZERO)
        return {"income": income, "expense": expense, "net": income-expense}


class IndustryEngine:
    def __init__(self, world: "World"):
        self.world = world

    def add(self, industry: Industry):
        industry.validate()
        if industry.country_id not in self.world.countries:
            raise ValueError("کشور مالک صنعت یافت نشد.")
        if industry.industry_id in self.world.industries:
            raise ValueError("شناسه صنعت تکراری است.")
        self.world.industries[industry.industry_id] = industry
        self.world.emit("industry.created", f"صنعت {industry.name} ایجاد شد",
                        [industry.country_id], {"industry_id": industry.industry_id})

    def produce(self):
        results = []
        for item in self.world.industries.values():
            if not item.active:
                item.last_output = item.last_revenue = item.last_cost = ZERO
                continue
            country = self.world.countries[item.country_id]
            labor_factor = ONE if item.automation >= D("0.95") else min(
                ONE, D(item.employees) / max(D("1"), item.capacity / D("10")))
            energy_factor = ONE if country.energy_demand <= 0 else min(
                ONE, country.energy_capacity / country.energy_demand)
            demand_factor = min(ONE, item.demand / max(D("1"), item.capacity))
            output = item.capacity * item.utilization * item.technology * labor_factor
            output *= energy_factor * demand_factor
            revenue = output * item.price
            variable_cost = output * item.unit_cost
            wage = D(item.employees) * D("1.2")
            operating_cost = variable_cost + wage
            tax_base = max(ZERO, revenue - operating_cost)
            tax = tax_base * country.tax_rate
            item.last_output, item.last_revenue, item.last_cost = output, revenue, operating_cost
            # GDP به ارزش افزوده نزدیک می‌شود؛ درآمد ناخالص فروش با GDP جمع نمی‌شود.
            country.gdp = max(ZERO, country.gdp + revenue - variable_cost)
            results.append({"industry": item.name, "country": country.name,
                            "output": output, "revenue": revenue,
                            "cost": operating_cost, "tax": tax,
                            "profit": revenue-operating_cost-tax})
            if revenue > ZERO:
                self.world.finance.post(country, "income", "business_revenue",
                                        revenue, f"فروش تولید {item.name}")
            if operating_cost > ZERO:
                self.world.finance.post(country, "expense", "operating_cost",
                                        operating_cost, f"هزینه عملیات {item.name}")
            if tax > ZERO:
                self.world.finance.post(country, "income", "tax_revenue",
                                        tax, f"مالیات تولید {item.name}")
        return results


class AgentEngine:
    """عامل قاعده‌محور چندمعیاره با شخصیت، گزینه‌ها، حافظه و ارزیابی نتیجه."""
    def __init__(self, world: "World"):
        self.world = world
        self.profiles: dict[str, AgentProfile] = {}

    def profile(self, country_id: str) -> AgentProfile:
        if country_id not in self.profiles:
            self.profiles[country_id] = AgentProfile(country_id)
        return self.profiles[country_id]

    def decide(self, country: Country) -> dict:
        agent = self.profile(country.country_id)
        options = [
            {"action": "education", "cost": country.gdp*D("0.004"),
             "benefit": (HUNDRED-country.education)*D("0.12"),
             "risk": D("0.18"), "reason": "افزایش آموزش و بهره‌وری بلندمدت"},
            {"action": "health", "cost": country.gdp*D("0.004"),
             "benefit": (HUNDRED-country.health)*D("0.10"),
             "risk": D("0.12"), "reason": "بهبود سلامت و سرمایه انسانی"},
            {"action": "infrastructure", "cost": country.gdp*D("0.006"),
             "benefit": (HUNDRED-country.infrastructure)*D("0.13"),
             "risk": D("0.22"), "reason": "کاهش گلوگاه‌های زیرساختی"},
            {"action": "debt_reduction", "cost": ZERO,
             "benefit": min(D("20"), country.debt/max(D("1"),country.gdp)*D("8")),
             "risk": D("0.05"), "reason": "کاهش فشار بدهی؛ بدون هزینه فوری"},
            {"action": "maintain", "cost": ZERO, "benefit": D("2"),
             "risk": D("0.01"), "reason": "حفظ ذخایر و پایش وضعیت"}
        ]
        weights = agent.priorities
        for option in options:
            social = (country.satisfaction + country.welfare)/D("200")
            growth = option["benefit"] / HUNDRED
            cost_ratio = option["cost"] / max(D("1"), country.gdp)
            personality_bonus = D("0.08") if (
                agent.personality == "فناوری‌محور" and option["action"] == "education") else ZERO
            option["score"] = (growth*(weights["economy"]+weights["technology"])
                + social*weights["welfare"] + country.stability/HUNDRED*weights["stability"]
                + personality_bonus - cost_ratio*(ONE-agent.risk_tolerance)
                - option["risk"]*agent.risk_tolerance)
        affordable = [o for o in options if o["cost"] <= country.cash]
        chosen = max(affordable or [options[-1]], key=lambda o: o["score"])
        decision = {"decision_id": uid(), "period": self.world.period,
                    "action": chosen["action"], "reason": chosen["reason"],
                    "expected_score": str(chosen["score"]),
                    "options": [{k: str(v) if isinstance(v, Decimal) else v for k,v in o.items()}
                                for o in options]}
        agent.last_decision = decision
        self.remember(country.country_id, "decision", decision)
        return decision

    def execute(self, country: Country, decision: dict):
        action = decision["action"]
        costs = {"education": country.gdp*D("0.004"),
                 "health": country.gdp*D("0.004"),
                 "infrastructure": country.gdp*D("0.006"),
                 "debt_reduction": ZERO, "maintain": ZERO}
        cost = costs[action]
        if cost:
            self.world.finance.post(country, "expense", "government_investment",
                                    cost, f"اجرای سیاست {action}",
                                    transaction_id="policy:"+decision["decision_id"])
        if action == "education":
            country.education = clamp(country.education + D("0.7"))
        elif action == "health":
            country.health = clamp(country.health + D("0.7"))
        elif action == "infrastructure":
            country.infrastructure = clamp(country.infrastructure + D("0.6"))
        elif action == "debt_reduction":
            payment = min(country.cash, country.debt, country.gdp*D("0.002"))
            if payment:
                self.world.finance.post(country, "expense", "debt_service", payment,
                    "بازپرداخت اصل بدهی",
                    transaction_id="debt:"+decision["decision_id"])
                country.debt -= payment
        self.remember(country.country_id, "outcome",
                      {"action": action, "cost": str(cost), "period": self.world.period})

    def remember(self, country_id: str, category: str, data: dict):
        profile = self.profile(country_id)
        record = {"memory_id": uid(), "category": category, "period": self.world.period,
                  "data": data, "created_at": utcnow()}
        profile.memory.append(record)
        profile.memory = profile.memory[-100:]  # سقف حافظه عامل
        self.world.store.save_memory(country_id, self.world.period, record)


class World:
    def __init__(self, db_path: str | Path = DB_FILE, seed: int = 7):
        self.period = 0
        self.countries: dict[str, Country] = {}
        self.industries: dict[str, Industry] = {}
        self.ledger: list[LedgerEntry] = []
        self.ledger_ids: set[str] = set()
        self.events: list[dict] = []
        self.relations: dict[str, dict[str, Decimal]] = {}
        self.random = random.Random(seed)
        self.store = Store(db_path)
        self.finance = FinanceEngine(self)
        self.industry = IndustryEngine(self)
        self.agents = AgentEngine(self)
        self.paused = True

    def emit(self, kind: str, title: str, country_ids: list[str], data: dict):
        event = {"event_id": uid(), "period": self.period, "kind": kind,
                 "title": title, "country_ids": country_ids,
                 "data": data, "created_at": utcnow()}
        self.events.append(event)
        self.store.append_event(event)
        return event

    def add_country(self, country: Country):
        country.validate()
        if country.country_id in self.countries or any(
            c.name.casefold() == country.name.casefold() for c in self.countries.values()):
            raise ValueError("شناسه یا نام کشور تکراری است.")
        self.countries[country.country_id] = country
        self.relations[country.country_id] = {}
        for other in self.countries:
            if other != country.country_id:
                self.relations[country.country_id][other] = D("0")
                self.relations.setdefault(other, {})[country.country_id] = D("0")
        self.emit("country.created", f"کشور {country.name} ایجاد شد",
                  [country.country_id], {"name": country.name})

    def add_event(self, kind: str, title: str, country_ids: list[str],
                  severity: Decimal, cause: str):
        if any(cid not in self.countries for cid in country_ids):
            raise ValueError("کشور نامعتبر در رویداد.")
        event = WorldEvent(uid(), self.period, kind, title, cause,
                           country_ids, number(severity), {})
        self.events.append(asdict(event))
        self.emit("world.event", title, country_ids,
                  {"kind": kind, "severity": severity, "cause": cause})

    def run_period(self) -> dict:
        """هر ماه: تصمیم‌ها، اعتبارسنجی، تولید/حسابداری، جامعه، دیپلماسی، رویداد، ثبت."""
        self.period += 1
        decisions = []
        # تصمیمات عامل‌ها و اجرای سیاست؛ هر تصمیم شناسه مستقل دارد.
        for country in self.countries.values():
            decision = self.agents.decide(country)
            self.agents.execute(country, decision)
            decisions.append({"country": country.name, **decision})
        production = self.industry.produce()
        # جامعه: نرخ‌های سالانه به نرخ ماهانه تبدیل شده‌اند.
        for country in self.countries.values():
            births = int(D(country.population)*country.birth_rate/D("12"))
            deaths = int(D(country.population)*country.death_rate/D("12"))
            migration = country.net_migration
            country.population = max(0, country.population + births - deaths + migration)
            jobs = sum(i.employees for i in self.industries.values()
                       if i.country_id == country.country_id and i.active)
            labor_force = max(1, int(country.population*D("0.62")))
            employment_pressure = min(D("0.02"), D(jobs)/D(labor_force)*D("0.01"))
            country.unemployment = clamp(country.unemployment-employment_pressure
                                         + D("0.001"), ZERO, ONE)
            energy_gap = max(ZERO, country.energy_demand-country.energy_capacity)
            country.stability = clamp(country.stability-energy_gap/D("20")
                                      + (country.governance-D("50"))/D("100"))
            country.welfare = clamp(country.welfare
                + (country.health-D("50"))/D("200")
                + (country.education-D("50"))/D("250")
                - country.unemployment*D("1.5"))
            country.satisfaction = clamp(country.satisfaction
                + (country.welfare-country.satisfaction)/D("20")
                + (country.stability-D("50"))/D("100"))
        # رویدادهای شرطی با seed ثابت و شدت محدود
        for country in self.countries.values():
            if country.energy_demand > country.energy_capacity*D("1.25") and self.random.random() < 0.08:
                self.add_event("energy_stress", "فشار بر شبکه انرژی",
                               [country.country_id], D("2"), "تقاضای انرژی بالاتر از ظرفیت")
                country.stability = clamp(country.stability-D("1"))
        # به‌روزرسانی روابط بر اساس تجارت/همکاری؛ مقادیر محدود
        ids = list(self.countries)
        for i, a in enumerate(ids):
            for b in ids[i+1:]:
                score = self.relations[a][b]
                score += D("0.05") if self.random.random() < 0.55 else D("-0.02")
                self.relations[a][b] = self.relations[b][a] = clamp(score, D("-100"), HUNDRED)
        for c in self.countries.values():
            c.validate()
        report = self.report()
        self.emit("period.completed", f"پایان دوره {self.period}",
                  list(self.countries), {"industry_count": len(production),
                  "decisions": decisions})
        self.store.save(self)
        return {"period": self.period, "production": production,
                "decisions": decisions, "report": report}

    def report(self) -> dict:
        countries = []
        for c in self.countries.values():
            totals = self.finance.period_totals(c.country_id, self.period)
            countries.append({"id": c.country_id, "name": c.name, "region": c.region,
                "population": c.population, "gdp": str(c.gdp), "cash": str(c.cash),
                "debt": str(c.debt), "welfare": str(c.welfare),
                "satisfaction": str(c.satisfaction), "stability": str(c.stability),
                "unemployment": str(c.unemployment), "education": str(c.education),
                "health": str(c.health), "period_income": str(totals["income"]),
                "period_expense": str(totals["expense"])})
        return {"period": self.period, "country_count": len(countries),
                "world_population": sum(c.population for c in self.countries.values()),
                "countries": countries}

    def snapshot(self) -> dict:
        return {"period": self.period,
            "countries": [asdict(c) for c in self.countries.values()],
            "industries": [asdict(i) for i in self.industries.values()],
            "ledger": [asdict(e) for e in self.ledger],
            "events": self.events, "relations": self.relations,
            "agents": {k: asdict(v) for k,v in self.agents.profiles.items()},
            "rng_state": self.random.getstate()}

    @classmethod
    def from_snapshot(cls, data: dict, db_path: str | Path = DB_FILE) -> "World":
        world = cls(db_path)
        world.period = int(data["period"])
        for raw in data["countries"]:
            raw = dec_fields(raw, ("area_km2","birth_rate","death_rate","gdp","cash",
                "debt","tax_rate","welfare","satisfaction","stability","security",
                "infrastructure","technology","education","health","energy_capacity",
                "energy_demand","unemployment","governance","reputation"))
            raw["resources"] = {k:number(v) for k,v in raw.get("resources",{}).items()}
            c = Country(**raw); c.validate(); world.countries[c.country_id] = c
        for raw in data["industries"]:
            raw = dec_fields(raw, ("capacity","price","unit_cost","utilization",
                                   "technology","automation","demand","last_output",
                                   "last_revenue","last_cost"))
            item = Industry(**raw); item.validate(); world.industries[item.industry_id] = item
        for raw in data.get("ledger", []):
            raw["amount"] = number(raw["amount"])
            entry = LedgerEntry(**raw); world.ledger.append(entry); world.ledger_ids.add(entry.entry_id)
        world.events = data.get("events", [])
        world.relations = {a:{b:number(v) for b,v in rel.items()}
                           for a,rel in data.get("relations",{}).items()}
        for cid, raw in data.get("agents",{}).items():
            raw["risk_tolerance"] = number(raw["risk_tolerance"])
            raw["priorities"] = {k:number(v) for k,v in raw["priorities"].items()}
            world.agents.profiles[cid] = AgentProfile(**raw)
        if data.get("rng_state"):
            world.random.setstate(_tuple_tree(data["rng_state"]))
        return world


def _tuple_tree(value):
    return tuple(_tuple_tree(x) for x in value) if isinstance(value, list) else value


def demo_world(db_path: str | Path = DB_FILE) -> World:
    world = World(db_path, seed=17)
    a = Country("آریانا", region="آسیا", population=82_000_000,
                gdp=D("250000000"), cash=D("9000000"),
                resources={"نفت":D("500000"),"مس":D("120000")})
    b = Country("مهرگان", region="اروپا", population=47_000_000,
                gdp=D("190000000"), cash=D("7000000"),
                unemployment=D("0.11"), technology=D("62"))
    world.add_country(a); world.add_country(b)
    world.industry.add(Industry(a.country_id,"فولاد آریانا","industry",
        D("5000"),D("12"),D("7"),800, demand=D("4500")))
    world.industry.add(Industry(b.country_id,"خدمات دیجیتال مهرگان","technology",
        D("3200"),D("22"),D("9"),500, automation=D("0.35")))
    world.agents.profile(a.country_id).personality = "توسعه‌گرا"
    world.agents.profile(b.country_id).personality = "فناوری‌محور"
    return world


def run_tests():
    import tempfile
    from decimal import Decimal
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/"test.sqlite3"
        w = demo_world(path)
        c = next(iter(w.countries.values()))
        old_cash = c.cash
        w.finance.post(c,"income","test",D("100"),"test income","test-tx-1")
        try:
            w.finance.post(c,"income","test",D("100"),"duplicate","test-tx-1")
            raise AssertionError("تراکنش تکراری پذیرفته شد")
        except ValueError:
            pass
        assert c.cash == old_cash + D("100")
        before = c.cash
        w.run_period()
        totals = w.finance.period_totals(c.country_id, w.period)
        # تمام تغییرات خزانه در دوره از ledger عبور می‌کنند.
        period_start = before
        assert c.cash == period_start + totals["income"] - totals["expense"]
        assert w.store.verify_chain()[0]
        w.store.checkpoint()
        assert w.store.verify_chain()[0]
        w.store.save(w)
        restored = World.from_snapshot(w.store.load(), path)
        assert restored.period == w.period
        assert len(restored.countries) == 2
        for _ in range(3): restored.run_period()
        assert restored.period == 4
        try:
            Country("بد", tax_rate=D("2")).validate()
            raise AssertionError("اعتبارسنجی نرخ مالیات شکست خورد")
        except ValueError:
            pass
    print("PASS: مالی، تراکنش تکراری، زنجیره هش، checkpoint، ذخیره/بازیابی، چنددوره‌ای، اعتبارسنجی")


def text_run(periods: int, db_path: str | Path):
    world = demo_world(db_path)
    for _ in range(periods):
        result = world.run_period()
        print(f"\nدوره {result['period']}")
        for c in result["report"]["countries"]:
            print(f"- {c['name']}: جمعیت {c['population']:,} | GDP {c['gdp']} | "
                  f"خزانه {c['cash']} | رفاه {c['welfare']}")
        for d in result["decisions"]:
            print(f"  تصمیم {d['country']}: {d['action']} — {d['reason']}")
    print("\nصحت زنجیره رویداد:", world.store.verify_chain())


def launch_gui(db_path: str | Path):
    try:
        import tkinter as tk
        from tkinter import ttk, messagebox, simpledialog
    except ImportError as exc:
        raise RuntimeError("Tkinter در این نصب Python موجود نیست.") from exc

    stored = Store(db_path).load()
    world = World.from_snapshot(stored, db_path) if stored else demo_world(db_path)
    root = tk.Tk()
    root.title("شبیه‌ساز مدیریت جهان")
    root.geometry("1120x720")
    root.minsize(850, 560)
    style = ttk.Style(root)
    try: style.theme_use("clam")
    except tk.TclError: pass
    style.configure("Treeview", rowheight=30, font=("TkDefaultFont", 10))
    style.configure("Treeview.Heading", font=("TkDefaultFont", 10, "bold"))

    header = ttk.Frame(root, padding=12); header.pack(fill="x")
    ttk.Label(header, text="شبیه‌ساز مدیریت جهان", font=("TkDefaultFont",18,"bold")).pack(side="right")
    period_var = tk.StringVar()
    ttk.Label(header, textvariable=period_var).pack(side="left")

    body = ttk.Panedwindow(root, orient="horizontal"); body.pack(fill="both",expand=True,padx=12,pady=8)
    left = ttk.Frame(body,padding=8); right = ttk.Frame(body,padding=8)
    body.add(left,weight=2); body.add(right,weight=3)
    ttk.Label(left,text="کشورها",font=("TkDefaultFont",13,"bold")).pack(anchor="e")
    cols=("name","population","gdp","cash","welfare")
    tree=ttk.Treeview(left,columns=cols,show="headings",height=14)
    labels={"name":"کشور","population":"جمعیت","gdp":"تولید","cash":"خزانه","welfare":"رفاه"}
    for col in cols:
        tree.heading(col,text=labels[col]); tree.column(col,width=120,anchor="center")
    tree.pack(fill="both",expand=True,pady=8)
    ttk.Label(right,text="گزارش و رویدادها",font=("TkDefaultFont",13,"bold")).pack(anchor="e")
    output=tk.Text(right,wrap="word",font=("TkDefaultFont",10),state="disabled")
    output.pack(fill="both",expand=True,pady=8)

    def show(text):
        output.configure(state="normal"); output.delete("1.0","end")
        output.insert("end",text); output.configure(state="disabled")

    def refresh():
        period_var.set(f"دوره: {world.period} | کشورها: {len(world.countries)}")
        tree.delete(*tree.get_children())
        for c in world.countries.values():
            tree.insert("","end",iid=c.country_id,values=(c.name,f"{c.population:,}",
                str(c.gdp.quantize(D("0.01"))),str(c.cash.quantize(D("0.01"))),
                str(c.welfare.quantize(D("0.1")))))
        report=world.report()
        lines=[f"جمعیت جهان: {report['world_population']:,}", "",
               "کشورها و شاخص‌های اصلی:"]
        for c in report["countries"]:
            lines.append(f"\n{c['name']} ({c['region']})")
            lines.append(f"تولید: {c['gdp']} | خزانه: {c['cash']} | بدهی: {c['debt']}")
            lines.append(f"رفاه: {c['welfare']} | رضایت: {c['satisfaction']} | ثبات: {c['stability']}")
            agent=world.agents.profiles.get(c["id"])
            if agent and agent.last_decision:
                lines.append(f"آخرین تصمیم: {agent.last_decision.get('action')} — {agent.last_decision.get('reason')}")
        show("\n".join(lines))

    def step():
        try:
            result=world.run_period()
            refresh()
            messagebox.showinfo("پایان دوره",f"دوره {result['period']} با موفقیت اجرا شد.")
        except Exception as exc:
            log.exception("period execution failed")
            messagebox.showerror("خطا",str(exc))

    def save():
        try:
            world.store.save(world); world.store.checkpoint()
            messagebox.showinfo("ذخیره","جهان ذخیره شد.")
        except Exception as exc:
            log.exception("save failed"); messagebox.showerror("خطا",str(exc))

    def add_country():
        name=simpledialog.askstring("کشور جدید","نام کشور:",parent=root)
        if not name: return
        try:
            world.add_country(Country(name=name.strip()))
            world.store.save(world); refresh()
        except Exception as exc: messagebox.showerror("خطا",str(exc))

    def add_industry():
        selected=tree.selection()
        if not selected:
            messagebox.showwarning("انتخاب کشور","ابتدا یک کشور انتخاب کنید."); return
        name=simpledialog.askstring("صنعت جدید","نام صنعت:",parent=root)
        if not name: return
        try:
            item=Industry(selected[0],name.strip(),"custom",D("100"),D("10"),D("6"),50)
            world.industry.add(item); world.store.save(world); refresh()
        except Exception as exc: messagebox.showerror("خطا",str(exc))

    actions=ttk.Frame(root,padding=12); actions.pack(fill="x")
    ttk.Button(actions,text="اجرای یک ماه",command=step).pack(side="right",padx=4)
    ttk.Button(actions,text="افزودن کشور",command=add_country).pack(side="right",padx=4)
    ttk.Button(actions,text="افزودن صنعت به کشور انتخاب‌شده",command=add_industry).pack(side="right",padx=4)
    ttk.Button(actions,text="ذخیره",command=save).pack(side="left",padx=4)
    ttk.Button(actions,text="بررسی تاریخچه",command=lambda:messagebox.showinfo(
        "زنجیره هش",str(world.store.verify_chain()))).pack(side="left",padx=4)
    tree.bind("<<TreeviewSelect>>",lambda _e: refresh())
    refresh()
    root.mainloop()


def main():
    parser=argparse.ArgumentParser(description="شبیه‌ساز مستقل مدیریت جهان")
    parser.add_argument("--self-test",action="store_true")
    parser.add_argument("--demo",action="store_true")
    parser.add_argument("--periods",type=int,default=1)
    parser.add_argument("--db",default=str(DB_FILE))
    args=parser.parse_args()
    if args.self_test: run_tests(); return
    if not 1 <= args.periods <= 1200:
        parser.error("--periods باید بین ۱ تا ۱۲۰۰ باشد.")
    if args.demo: text_run(args.periods,args.db)
    else: launch_gui(args.db)


if __name__ == "__main__":
    main()
