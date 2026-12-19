#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
World Simulator Core
====================
ماژول مستقل برای هستهٔ شبیه‌سازی جهان.

این فایل یک پایهٔ توسعه‌پذیر و قابل‌اجرا برای سند جامع سیستم شبیه‌ساز جهان است.
اجرا:
    python world_simulator.py
آزمون سریع:
    python world_simulator.py --self-test

وابستگی‌ها: فقط کتابخانهٔ استاندارد Python
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import random
import sqlite3
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, getcontext
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

getcontext().prec = 28
ZERO = Decimal("0")
ONE = Decimal("1")
DB_PATH = Path(__file__).with_name("world_simulator.sqlite3")
SCHEMA_VERSION = 1


def dec(value: Any) -> Decimal:
    """تبدیل امن مقدار عددی به Decimal."""
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"مقدار عددی نامعتبر است: {value!r}") from exc
    if not result.is_finite():
        raise ValueError("NaN و Infinity مجاز نیستند.")
    return result


def json_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if hasattr(value, "__dataclass_fields__"):
        return asdict(value)
    raise TypeError(f"نوع قابل تبدیل به JSON نیست: {type(value).__name__}")


def canonical_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=json_default)


def clamp(value: Decimal, low: Decimal = ZERO,
          high: Decimal = Decimal("100")) -> Decimal:
    return max(low, min(high, value))


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Country:
    name: str
    country_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    region: str = "نامشخص"
    population: int = 1_000_000
    area_km2: Decimal = Decimal("10000")
    gdp: Decimal = Decimal("1000000")
    treasury: Decimal = Decimal("100000")
    debt: Decimal = ZERO
    tax_rate: Decimal = Decimal("0.15")
    inflation: Decimal = Decimal("0.02")
    unemployment: Decimal = Decimal("0.08")
    happiness: Decimal = Decimal("50")
    stability: Decimal = Decimal("60")
    education: Decimal = Decimal("50")
    healthcare: Decimal = Decimal("50")
    infrastructure: Decimal = Decimal("50")
    technology: Decimal = Decimal("30")
    environment: Decimal = Decimal("60")
    energy_capacity: Decimal = Decimal("100")
    energy_demand: Decimal = Decimal("80")
    natural_resources: Dict[str, Decimal] = field(default_factory=dict)
    goals: List[str] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)
    policies: Dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=now_iso)

    def validate(self) -> None:
        if not self.name.strip():
            raise ValueError("نام کشور نمی‌تواند خالی باشد.")
        if self.population < 0:
            raise ValueError("جمعیت نمی‌تواند منفی باشد.")
        if self.area_km2 < ZERO or self.gdp < ZERO or self.treasury < ZERO:
            raise ValueError("مساحت، تولید ناخالص داخلی و خزانه نباید منفی باشند.")
        if self.debt < ZERO:
            raise ValueError("بدهی نمی‌تواند منفی باشد.")
        if not ZERO <= self.tax_rate <= ONE:
            raise ValueError("نرخ مالیات باید بین صفر و یک باشد.")
        for key in ("inflation", "unemployment"):
            value = getattr(self, key)
            if not ZERO <= value <= ONE:
                raise ValueError(f"{key} باید بین صفر و یک باشد.")
        for key in ("happiness", "stability", "education", "healthcare",
                    "infrastructure", "technology", "environment"):
            setattr(self, key, clamp(dec(getattr(self, key))))
        for key, value in self.natural_resources.items():
            self.natural_resources[key] = max(ZERO, dec(value))


@dataclass
class Factory:
    name: str
    country_id: str
    product: str
    capacity_per_period: Decimal
    utilization: Decimal = Decimal("0.75")
    unit_price: Decimal = Decimal("10")
    unit_cost: Decimal = Decimal("6")
    employees: int = 10
    technology_level: Decimal = Decimal("1")
    factory_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    active: bool = True
    last_output: Decimal = ZERO
    last_revenue: Decimal = ZERO
    last_cost: Decimal = ZERO

    def validate(self) -> None:
        if not self.name.strip() or not self.product.strip():
            raise ValueError("نام کارخانه و محصول الزامی است.")
        if self.capacity_per_period < ZERO or self.employees < 0:
            raise ValueError("ظرفیت و تعداد کارکنان نامعتبر است.")
        self.utilization = clamp(dec(self.utilization), ZERO, ONE)
        if self.unit_price < ZERO or self.unit_cost < ZERO:
            raise ValueError("قیمت و هزینه نمی‌توانند منفی باشند.")
        if self.technology_level <= ZERO:
            raise ValueError("سطح فناوری باید مثبت باشد.")


@dataclass
class TradeContract:
    seller_country_id: str
    buyer_country_id: str
    product: str
    quantity_per_period: Decimal
    unit_price: Decimal
    duration_periods: int
    contract_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    active: bool = True
    periods_completed: int = 0

    def validate(self) -> None:
        if self.seller_country_id == self.buyer_country_id:
            raise ValueError("طرفین قرارداد باید دو کشور متفاوت باشند.")
        if self.quantity_per_period <= ZERO or self.unit_price < ZERO:
            raise ValueError("مقدار قرارداد یا قیمت نامعتبر است.")
        if self.duration_periods <= 0:
            raise ValueError("مدت قرارداد باید مثبت باشد.")


@dataclass
class WorldEvent:
    event_type: str
    description: str
    country_ids: List[str] = field(default_factory=list)
    severity: Decimal = Decimal("1")
    duration: int = 1
    cause: str = "نامشخص"
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: str = field(default_factory=now_iso)
    active: bool = True

    def validate(self) -> None:
        if not self.event_type.strip():
            raise ValueError("نوع رویداد الزامی است.")
        self.severity = clamp(dec(self.severity), ZERO, Decimal("10"))
        if self.duration < 1:
            raise ValueError("مدت رویداد باید حداقل یک دوره باشد.")


@dataclass
class LedgerEntry:
    country_id: str
    account: str
    amount: Decimal
    entry_type: str
    description: str
    period: int
    entry_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: str = field(default_factory=now_iso)


@dataclass
class MemoryRecord:
    category: str
    summary: str
    importance: Decimal = Decimal("1")
    country_id: Optional[str] = None
    data: Dict[str, Any] = field(default_factory=dict)
    memory_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: str = field(default_factory=now_iso)


class ValidationEngine:
    """اعتبارسنجی داده‌ها و تولید خطا/هشدار."""

    @staticmethod
    def validate_country(country: Country) -> List[str]:
        country.validate()
        warnings = []
        if country.debt > max(country.gdp * 2, Decimal("1")):
            warnings.append("هشدار: نسبت بدهی به تولید ناخالص داخلی بالاست.")
        if country.unemployment > Decimal("0.20"):
            warnings.append("هشدار: نرخ بیکاری بالاتر از ۲۰ درصد است.")
        if country.energy_demand > country.energy_capacity:
            warnings.append("هشدار: تقاضای انرژی از ظرفیت موجود بیشتر است.")
        return warnings

    @staticmethod
    def validate_factory(factory: Factory) -> None:
        factory.validate()


class PersistenceEngine:
    """ذخیره‌سازی SQLite با نسخه‌بندی سادهٔ طرح داده."""

    def __init__(self, path: Path | str = DB_PATH):
        self._memory_uri = path == ":memory:"
        self.path = ("file:world_simulator_shared?mode=memory&cache=shared"
                     if self._memory_uri else str(path))
        self._keeper = sqlite3.connect(self.path, uri=self._memory_uri) if self._memory_uri else None
        self._initialize()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, uri=self._memory_uri)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS metadata (
                    key TEXT PRIMARY KEY, value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS countries (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS factories (
                    id TEXT PRIMARY KEY, country_id TEXT NOT NULL, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS contracts (
                    id TEXT PRIMARY KEY, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS events (
                    id TEXT PRIMARY KEY, period INTEGER NOT NULL, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ledger (
                    id TEXT PRIMARY KEY, period INTEGER NOT NULL, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY, country_id TEXT, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT UNIQUE NOT NULL, payload TEXT NOT NULL,
                    previous_hash TEXT NOT NULL, event_hash TEXT NOT NULL
                );
            """)
            db.execute("INSERT OR IGNORE INTO metadata(key,value) VALUES('schema_version',?)",
                       (str(SCHEMA_VERSION),))
            db.execute("INSERT OR IGNORE INTO metadata(key,value) VALUES('period','0')")

    def save_world(self, world: "World") -> None:
        with self.connect() as db:
            db.execute("DELETE FROM countries")
            db.execute("DELETE FROM factories")
            db.execute("DELETE FROM contracts")
            for country in world.countries.values():
                db.execute("INSERT INTO countries VALUES(?,?,?)",
                           (country.country_id, country.name, canonical_json(country)))
            for factory in world.factories.values():
                db.execute("INSERT INTO factories VALUES(?,?,?)",
                           (factory.factory_id, factory.country_id, canonical_json(factory)))
            for contract in world.contracts.values():
                db.execute("INSERT INTO contracts VALUES(?,?)",
                           (contract.contract_id, canonical_json(contract)))
            db.execute("INSERT OR REPLACE INTO metadata(key,value) VALUES('period',?)",
                       (str(world.period),))

    def load_country_payloads(self) -> List[dict]:
        with self.connect() as db:
            rows = db.execute("SELECT payload FROM countries").fetchall()
        return [json.loads(row["payload"]) for row in rows]

    def load_factory_payloads(self) -> List[dict]:
        with self.connect() as db:
            rows = db.execute("SELECT payload FROM factories").fetchall()
        return [json.loads(row["payload"]) for row in rows]

    def load_contract_payloads(self) -> List[dict]:
        with self.connect() as db:
            rows = db.execute("SELECT payload FROM contracts").fetchall()
        return [json.loads(row["payload"]) for row in rows]

    def load_period(self) -> int:
        with self.connect() as db:
            row = db.execute("SELECT value FROM metadata WHERE key='period'").fetchone()
        return int(row["value"]) if row else 0

    def append_audit(self, event: dict) -> str:
        payload = canonical_json(event)
        event_id = str(event.get("event_id") or uuid.uuid4())
        with self.connect() as db:
            row = db.execute(
                "SELECT event_hash FROM audit ORDER BY sequence DESC LIMIT 1"
            ).fetchone()
            previous_hash = row["event_hash"] if row else "GENESIS"
            digest = hashlib.sha256((previous_hash + payload).encode("utf-8")).hexdigest()
            db.execute(
                "INSERT INTO audit(event_id,payload,previous_hash,event_hash) VALUES(?,?,?,?)",
                (event_id, payload, previous_hash, digest),
            )
        return digest

    def verify_audit(self) -> bool:
        previous_hash = "GENESIS"
        with self.connect() as db:
            rows = db.execute("SELECT * FROM audit ORDER BY sequence").fetchall()
        for row in rows:
            expected = hashlib.sha256(
                (previous_hash + row["payload"]).encode("utf-8")
            ).hexdigest()
            if row["previous_hash"] != previous_hash or row["event_hash"] != expected:
                return False
            previous_hash = row["event_hash"]
        return True

    def save_memory(self, record: MemoryRecord) -> None:
        with self.connect() as db:
            db.execute("INSERT OR REPLACE INTO memories VALUES(?,?,?)",
                       (record.memory_id, record.country_id, canonical_json(record)))

    def load_memories(self, country_id: Optional[str] = None) -> List[dict]:
        with self.connect() as db:
            if country_id:
                rows = db.execute(
                    "SELECT payload FROM memories WHERE country_id=? OR country_id IS NULL",
                    (country_id,)
                ).fetchall()
            else:
                rows = db.execute("SELECT payload FROM memories").fetchall()
        return [json.loads(row["payload"]) for row in rows]


class FinanceEngine:
    """دفتر ثبت درآمد و هزینه؛ ثبت هر تراکنش فقط یک‌بار."""

    def __init__(self, world: "World"):
        self.world = world

    def post(self, country: Country, account: str, amount: Decimal,
             entry_type: str, description: str) -> LedgerEntry:
        amount = dec(amount)
        if entry_type not in {"income", "expense", "transfer"}:
            raise ValueError("نوع ثبت مالی نامعتبر است.")
        if entry_type == "expense" and country.treasury < amount:
            raise ValueError(f"خزانهٔ {country.name} برای این هزینه کافی نیست.")
        if entry_type == "income":
            country.treasury += amount
        elif entry_type == "expense":
            country.treasury -= amount
        entry = LedgerEntry(country.country_id, account, amount, entry_type,
                            description, self.world.period)
        self.world.ledger.append(entry)
        self.world.record_event("finance.posted", description, {
            "country_id": country.country_id, "account": account,
            "amount": amount, "entry_type": entry_type
        })
        return entry

    def summary(self, country_id: str, period: Optional[int] = None) -> dict:
        entries = [e for e in self.world.ledger if e.country_id == country_id
                   and (period is None or e.period == period)]
        income = sum((e.amount for e in entries if e.entry_type == "income"), ZERO)
        expense = sum((e.amount for e in entries if e.entry_type == "expense"), ZERO)
        return {"income": income, "expense": expense, "net": income - expense,
                "entries": len(entries)}


class IndustryEngine:
    def __init__(self, world: "World"):
        self.world = world

    def add_factory(self, factory: Factory) -> None:
        ValidationEngine.validate_factory(factory)
        if factory.country_id not in self.world.countries:
            raise ValueError("کشور مالک کارخانه در جهان وجود ندارد.")
        if factory.factory_id in self.world.factories:
            raise ValueError("شناسهٔ کارخانه تکراری است.")
        self.world.factories[factory.factory_id] = factory
        self.world.record_event("factory.created", "کارخانه ایجاد شد",
                                {"factory_id": factory.factory_id,
                                 "country_id": factory.country_id})

    def produce(self) -> List[dict]:
        results = []
        for factory in self.world.factories.values():
            if not factory.active:
                continue
            country = self.world.countries[factory.country_id]
            energy_ratio = ONE
            if country.energy_demand > ZERO:
                energy_ratio = min(ONE, country.energy_capacity / country.energy_demand)
            output = (factory.capacity_per_period * factory.utilization
                      * factory.technology_level * energy_ratio)
            revenue = output * factory.unit_price
            cost = output * factory.unit_cost
            factory.last_output = output
            factory.last_revenue = revenue
            factory.last_cost = cost
            country.gdp += max(ZERO, revenue - cost)
            results.append({"factory": factory.name, "output": output,
                            "revenue": revenue, "cost": cost,
                            "profit": revenue - cost})
        return results


class MarketEngine:
    """مدل سادهٔ عرضه/تقاضا؛ قیمت‌ها در بازهٔ مثبت باقی می‌مانند."""

    def equilibrium_price(self, base_price: Decimal, supply: Decimal,
                          demand: Decimal) -> Decimal:
        base_price, supply, demand = map(dec, (base_price, supply, demand))
        if base_price <= ZERO:
            raise ValueError("قیمت پایه باید مثبت باشد.")
        if supply <= ZERO and demand > ZERO:
            return base_price * Decimal("2")
        if demand <= ZERO:
            return base_price * Decimal("0.5")
        imbalance = (demand - supply) / max(supply, Decimal("0.000001"))
        factor = clamp(ONE + imbalance * Decimal("0.1"),
                       Decimal("0.5"), Decimal("2"))
        return base_price * factor


class CausalEngine:
    """روابط علت و معلولی قابل توضیح با تأخیر دوره‌ای."""

    def __init__(self):
        self.rules: List[dict] = []

    def add_rule(self, source: str, target: str, coefficient: Decimal,
                 delay: int = 0, condition: Optional[str] = None) -> None:
        if delay < 0:
            raise ValueError("تأخیر نمی‌تواند منفی باشد.")
        self.rules.append({"source": source, "target": target,
                           "coefficient": dec(coefficient),
                           "delay": delay, "condition": condition})

    def explain(self) -> List[dict]:
        return copy.deepcopy(self.rules)


class AgentEngine:
    """عامل تصمیم‌گیر قاعده‌محور؛ جایگزین مدل زبانی خارجی نیست."""

    def __init__(self, world: "World"):
        self.world = world
        self.memories: Dict[str, List[MemoryRecord]] = {}

    def remember(self, country_id: str, category: str, summary: str,
                 importance: Decimal = Decimal("1"), data: Optional[dict] = None) -> None:
        record = MemoryRecord(category, summary, dec(importance), country_id,
                              data or {})
        self.memories.setdefault(country_id, []).append(record)
        self.world.persistence.save_memory(record)

    def propose(self, country: Country) -> dict:
        options = []
        if country.unemployment > Decimal("0.10"):
            options.append({"action": "training_investment",
                            "reason": "بیکاری بالاست؛ ارتقای مهارت می‌تواند کمک کند.",
                            "cost": country.gdp * Decimal("0.01"),
                            "risk": "اثرگذاری با تأخیر"})
        if country.debt > country.gdp:
            options.append({"action": "fiscal_review",
                            "reason": "بدهی از تولید ناخالص داخلی بیشتر است.",
                            "cost": ZERO, "risk": "کاهش هزینه ممکن است رشد کوتاه‌مدت را کند کند"})
        if country.energy_demand > country.energy_capacity:
            options.append({"action": "energy_efficiency",
                            "reason": "تقاضای انرژی از ظرفیت بیشتر است.",
                            "cost": country.gdp * Decimal("0.005"),
                            "risk": "نیازمند سرمایه‌گذاری"})
        if not options:
            options.append({"action": "maintain_and_monitor",
                            "reason": "شاخص فوری بحرانی شناسایی نشد.",
                            "cost": ZERO, "risk": "احتمال تغییر شرایط"})
        # شخصیت کشور از طریق سیاست‌ها و اولویت‌های ذخیره‌شده قابل توسعه است.
        risk_tolerance = dec(country.policies.get("risk_tolerance", "0.5"))
        selected = min(options, key=lambda item: item["cost"] *
                       (ONE - risk_tolerance / 2))
        decision = {"country_id": country.country_id, "period": self.world.period,
                    "selected": selected, "options": options,
                    "automatic_execution": False}
        self.remember(country.country_id, "decision",
                      f"پیشنهاد عامل: {selected['action']}",
                      data=decision)
        return decision


class EventEngine:
    def __init__(self, world: "World"):
        self.world = world

    def add(self, event: WorldEvent) -> None:
        event.validate()
        unknown = set(event.country_ids) - set(self.world.countries)
        if unknown:
            raise ValueError(f"کشورهای ناشناخته در رویداد: {sorted(unknown)}")
        self.world.events.append(event)
        self.world.record_event("world.event_created", event.description,
                                asdict(event))

    def apply_active(self) -> List[str]:
        notes = []
        for event in self.world.events:
            if not event.active:
                continue
            for country_id in event.country_ids:
                country = self.world.countries[country_id]
                impact = event.severity
                if event.event_type == "economic_slowdown":
                    country.gdp *= max(Decimal("0.5"), ONE - impact / 100)
                    country.unemployment = clamp(country.unemployment + impact / 100,
                                                  ZERO, ONE)
                elif event.event_type == "education_progress":
                    country.education = clamp(country.education + impact)
                elif event.event_type == "environmental_pressure":
                    country.environment = clamp(country.environment - impact)
                elif event.event_type == "energy_shortage":
                    country.energy_capacity = max(
                        ZERO, country.energy_capacity - impact)
                notes.append(f"{country.name}: {event.description}")
            event.duration -= 1
            if event.duration <= 0:
                event.active = False
        return notes


class ForecastEngine:
    """پیش‌بینی خطی ساده با اعلام صریح فرضیات و عدم‌قطعیت."""

    def forecast_gdp(self, country: Country, periods: int = 3) -> dict:
        if periods < 1 or periods > 100:
            raise ValueError("تعداد دورهٔ پیش‌بینی باید بین ۱ تا ۱۰۰ باشد.")
        growth_rate = Decimal("0.02") - country.inflation * Decimal("0.2")
        growth_rate -= country.unemployment * Decimal("0.05")
        growth_rate += (country.technology - 50) / Decimal("5000")
        baseline = country.gdp
        scenarios = {}
        for label, adjustment in (("optimistic", Decimal("0.01")),
                                  ("baseline", ZERO),
                                  ("pessimistic", Decimal("-0.01"))):
            value = baseline
            for _ in range(periods):
                value *= max(Decimal("0.5"), ONE + growth_rate + adjustment)
            scenarios[label] = value
        return {"country": country.name, "periods": periods,
                "assumption": "نرخ‌های فعلی در طول افق پیش‌بینی ثابت فرض شده‌اند.",
                "uncertainty": "بالا؛ این خروجی پیش‌بینی قطعی نیست.",
                "scenarios": scenarios}


class ReportEngine:
    def __init__(self, world: "World"):
        self.world = world

    def country_report(self, country_id: str) -> dict:
        country = self.world.countries[country_id]
        finance = self.world.finance.summary(country_id)
        return {
            "country": country.name, "period": self.world.period,
            "population": country.population, "gdp": country.gdp,
            "treasury": country.treasury, "debt": country.debt,
            "inflation": country.inflation, "unemployment": country.unemployment,
            "happiness": country.happiness, "stability": country.stability,
            "education": country.education, "healthcare": country.healthcare,
            "infrastructure": country.infrastructure,
            "technology": country.technology, "environment": country.environment,
            "finance": finance,
            "warnings": ValidationEngine.validate_country(country),
            "factories": [f.name for f in self.world.factories.values()
                          if f.country_id == country_id],
        }

    def world_report(self) -> dict:
        return {"period": self.world.period,
                "countries": [self.country_report(cid)
                              for cid in self.world.countries],
                "active_events": [e.description for e in self.world.events if e.active],
                "event_count": len(self.world.events)}


class NarratorAssistant:
    """پاسخ‌های مبتنی بر دادهٔ واقعی جهان؛ بدون ادعای اتصال به LLM."""

    def __init__(self, world: "World"):
        self.world = world

    def ask(self, question: str) -> str:
        q = question.strip().lower()
        if not q:
            return "لطفاً پرسش را وارد کنید."
        if any(word in q for word in ("بحران", "بحرانی", "هشدار")):
            warnings = []
            for cid in self.world.countries:
                report = self.world.reports.country_report(cid)
                warnings.extend(f"{report['country']}: {w}" for w in report["warnings"])
            return "\n".join(warnings) if warnings else "در شاخص‌های پایه هشدار فعالی یافت نشد."
        if any(word in q for word in ("اقتصاد", "تولید", "gdp")):
            ranked = sorted(self.world.countries.values(),
                            key=lambda c: c.gdp, reverse=True)
            return "رتبه‌بندی کشورها بر اساس GDP:\n" + "\n".join(
                f"{i}. {c.name}: {c.gdp}" for i, c in enumerate(ranked, 1))
        if any(word in q for word in ("بدهی", "مالی")):
            return "\n".join(f"{c.name}: بدهی {c.debt}، خزانه {c.treasury}"
                              for c in self.world.countries.values())
        return ("می‌توانم بر اساس داده‌های موجود دربارهٔ اقتصاد، بدهی و هشدارهای "
                "کشورها گزارش بدهم. برای تحلیل تخصصی‌تر، موتورهای تکمیلی را توسعه دهید.")


class World:
    """هماهنگ‌کنندهٔ موتورهای مستقل جهان."""

    def __init__(self, database: Path | str = DB_PATH, seed: Optional[int] = None):
        self.period = 0
        self.countries: Dict[str, Country] = {}
        self.factories: Dict[str, Factory] = {}
        self.contracts: Dict[str, TradeContract] = {}
        self.events: List[WorldEvent] = []
        self.ledger: List[LedgerEntry] = []
        self.audit_log: List[dict] = []
        self.random = random.Random(seed)
        self.persistence = PersistenceEngine(database)
        self.finance = FinanceEngine(self)
        self.industry = IndustryEngine(self)
        self.market = MarketEngine()
        self.causality = CausalEngine()
        self.agents = AgentEngine(self)
        self.event_engine = EventEngine(self)
        self.forecast = ForecastEngine()
        self.reports = ReportEngine(self)
        self.narrator = NarratorAssistant(self)

    def record_event(self, event_type: str, description: str,
                     data: Optional[dict] = None) -> dict:
        event = {"event_id": str(uuid.uuid4()), "type": event_type,
                 "description": description, "period": self.period,
                 "timestamp": now_iso(), "data": data or {}}
        self.audit_log.append(event)
        self.persistence.append_audit(event)
        return event

    def add_country(self, country: Country) -> None:
        country.validate()
        if country.country_id in self.countries:
            raise ValueError("شناسهٔ کشور تکراری است.")
        if any(c.name == country.name for c in self.countries.values()):
            raise ValueError("نام کشور تکراری است.")
        self.countries[country.country_id] = country
        self.record_event("country.created", "کشور جدید ایجاد شد",
                          {"country_id": country.country_id, "name": country.name})

    def add_contract(self, contract: TradeContract) -> None:
        contract.validate()
        if contract.seller_country_id not in self.countries:
            raise ValueError("کشور فروشنده وجود ندارد.")
        if contract.buyer_country_id not in self.countries:
            raise ValueError("کشور خریدار وجود ندارد.")
        if contract.contract_id in self.contracts:
            raise ValueError("شناسهٔ قرارداد تکراری است.")
        self.contracts[contract.contract_id] = contract
        self.record_event("trade.contract_created", "قرارداد تجاری ثبت شد",
                          asdict(contract))

    def run_period(self) -> dict:
        """اجرای یک دوره با ترتیب ثابت و ثبت گزارش."""
        self.period += 1
        period_notes = []

        # ۱) تولید واقعی کارخانه‌ها
        production = self.industry.produce()

        # ۲) درآمد مالیاتی ساده بر مبنای سود مثبت ثبت‌شدهٔ کارخانه‌ها
        profits: Dict[str, Decimal] = {}
        for factory in self.factories.values():
            profits[factory.country_id] = (
                profits.get(factory.country_id, ZERO)
                + max(ZERO, factory.last_revenue - factory.last_cost))
        for country_id, profit in profits.items():
            country = self.countries[country_id]
            tax = profit * country.tax_rate
            if tax > ZERO:
                self.finance.post(country, "tax_revenue", tax, "income",
                                  "درآمد مالیاتی از فعالیت صنعتی")

        # ۳) تغییرات جمعیتی و اجتماعی در سطح کلان
        for country in self.countries.values():
            natural_growth = int(country.population * 0.005)
            country.population = max(0, country.population + natural_growth)
            if country.energy_demand > country.energy_capacity:
                country.stability = clamp(country.stability - Decimal("1"))
            country.happiness = clamp(
                country.happiness
                + (country.healthcare - 50) / 100
                + (country.education - 50) / 150
                - country.unemployment * 2
            )

        # ۴) اعمال رویدادهای فعال
        period_notes.extend(self.event_engine.apply_active())

        # ۵) تولید پیشنهاد عامل‌ها؛ اجرا نیازمند تأیید راوی است
        decisions = [self.agents.propose(country)
                     for country in self.countries.values()]

        # ۶) اعتبارسنجی و ذخیره
        warnings = {}
        for country_id, country in self.countries.items():
            warnings[country_id] = ValidationEngine.validate_country(country)
        self.persistence.save_world(self)
        self.record_event("world.period_completed", "دورهٔ جهان تکمیل شد",
                          {"production_count": len(production),
                           "decision_count": len(decisions)})
        return {"period": self.period, "production": production,
                "decisions": decisions, "notes": period_notes,
                "warnings": warnings, "report": self.reports.world_report()}

    def simulate(self, periods: int) -> List[dict]:
        if periods < 1 or periods > 1000:
            raise ValueError("تعداد دوره‌ها باید بین ۱ تا ۱۰۰۰ باشد.")
        return [self.run_period() for _ in range(periods)]

    def scenario(self, country_id: str, changes: dict,
                 periods: int = 1) -> dict:
        """سناریوی آزمایشی روی کپی حافظه‌ای؛ جهان اصلی تغییر نمی‌کند."""
        if country_id not in self.countries:
            raise KeyError("کشور موردنظر وجود ندارد.")
        sandbox = copy.deepcopy(self)
        country = sandbox.countries[country_id]
        for key, value in changes.items():
            if not hasattr(country, key):
                raise ValueError(f"ویژگی ناشناختهٔ کشور: {key}")
            setattr(country, key, dec(value) if isinstance(
                getattr(country, key), Decimal) else value)
        country.validate()
        results = []
        # سناریو نباید در پایگاه دادهٔ اصلی رویداد ثبت کند.
        sandbox.persistence = PersistenceEngine(":memory:")
        sandbox.finance.world = sandbox
        sandbox.industry.world = sandbox
        sandbox.agents.world = sandbox
        sandbox.event_engine.world = sandbox
        sandbox.reports.world = sandbox
        sandbox.narrator.world = sandbox
        for _ in range(periods):
            results.append(sandbox.run_period())
        return {"assumption_changes": changes, "results": results,
                "original_world_unchanged": True}

    def snapshot(self) -> dict:
        return {"period": self.period,
                "countries": [asdict(c) for c in self.countries.values()],
                "factories": [asdict(f) for f in self.factories.values()],
                "contracts": [asdict(c) for c in self.contracts.values()]}


def build_demo_world(database: Path | str = DB_PATH) -> World:
    world = World(database=database, seed=7)
    country_a = Country(name="آریانا", region="آسیا",
                        gdp=Decimal("1000000"), treasury=Decimal("200000"))
    country_b = Country(name="مهرگان", region="اروپا",
                        gdp=Decimal("850000"), treasury=Decimal("150000"),
                        unemployment=Decimal("0.12"))
    world.add_country(country_a)
    world.add_country(country_b)
    world.industry.add_factory(Factory(
        name="کارخانه فولاد آریانا", country_id=country_a.country_id,
        product="فولاد", capacity_per_period=Decimal("5000"),
        unit_price=Decimal("12"), unit_cost=Decimal("8"), employees=500))
    world.industry.add_factory(Factory(
        name="کارخانه ماشین‌سازی مهرگان", country_id=country_b.country_id,
        product="ماشین‌آلات", capacity_per_period=Decimal("2500"),
        unit_price=Decimal("30"), unit_cost=Decimal("21"), employees=300))
    world.event_engine.add(WorldEvent(
        event_type="education_progress",
        description="برنامهٔ بهبود آموزش اجرا شد.",
        country_ids=[country_a.country_id], severity=Decimal("1.5"),
        duration=2, cause="سرمایه‌گذاری آموزشی"))
    return world


def self_test() -> None:
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        world = build_demo_world(Path(tmp) / "test.sqlite3")
        before = world.countries[next(iter(world.countries))].gdp
        result = world.run_period()
        assert result["period"] == 1
        assert world.countries
        assert world.persistence.verify_audit()
        country_id = next(iter(world.countries))
        original_treasury = world.countries[country_id].treasury
        world.scenario(country_id, {"tax_rate": Decimal("0.20")}, periods=1)
        assert world.countries[country_id].treasury == original_treasury
        assert world.countries[country_id].gdp >= before
    print("تمام آزمون‌های پایه با موفقیت اجرا شدند.")


def main() -> None:
    parser = argparse.ArgumentParser(description="هستهٔ مستقل شبیه‌ساز جهان")
    parser.add_argument("--self-test", action="store_true",
                        help="اجرای آزمون‌های پایه")
    parser.add_argument("--periods", type=int, default=1,
                        help="تعداد دوره‌های شبیه‌سازی نمونه")
    parser.add_argument("--db", default=str(DB_PATH),
                        help="مسیر پایگاه داده SQLite")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return

    world = build_demo_world(args.db)
    for result in world.simulate(args.periods):
        print(f"\nدورهٔ {result['period']} تکمیل شد.")
        print(canonical_json(result["report"]))
        for decision in result["decisions"]:
            print("پیشنهاد عامل:", canonical_json(decision))
    print("\nاعتبار زنجیرهٔ تاریخچه:", world.persistence.verify_audit())


if __name__ == "__main__":
    main()
