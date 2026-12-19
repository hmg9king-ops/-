#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""شبیه‌ساز متنی مدیریت کشورها؛ اجرا با: python persian_ai.py"""

from __future__ import annotations

import random
import textwrap
from dataclasses import dataclass, field
from typing import Dict, List

CATEGORIES = {
    "education": "آموزش و پرورش",
    "health": "بهداشت و درمان",
    "infrastructure": "زیرساخت و حمل‌ونقل",
    "industry": "صنعت و تولید",
    "agriculture": "کشاورزی و امنیت غذایی",
    "energy": "انرژی پاک و شبکهٔ برق",
    "research": "علم و فناوری",
    "environment": "محیط زیست و منابع طبیعی",
}

COUNTRIES = [
    "ایران", "ترکیه", "عراق", "افغانستان", "پاکستان", "هند", "چین",
    "ژاپن", "کرهٔ جنوبی", "اندونزی", "مالزی", "عربستان", "امارات",
    "قطر", "مصر", "آفریقای جنوبی", "نیجریه", "کنیا", "آلمان", "فرانسه",
    "ایتالیا", "اسپانیا", "بریتانیا", "سوئد", "نروژ", "روسیه", "اوکراین",
    "برزیل", "آرژانتین", "مکزیک", "کانادا", "ایالات متحده", "استرالیا",
    "نیوزیلند", "هلند", "سوئیس", "لهستان", "یونان", "تایلند", "ویتنام",
]

EVENTS = [
    ("رونق تجارت منطقه‌ای", "industry", 5, "بازارهای منطقه‌ای فعال‌تر شدند و تولیدکنندگان فرصت تازه‌ای پیدا کردند."),
    ("خشکسالی محدود", "agriculture", -6, "بارندگی کمتر از انتظار بود و بخشی از تولید کشاورزی آسیب دید."),
    ("پیشرفت علمی", "research", 7, "یک دستاورد علمی تازه بهره‌وری بخش‌های مختلف را افزایش داد."),
    ("فشار بر شبکهٔ درمان", "health", -5, "افزایش تقاضا، ظرفیت مراکز درمانی را تحت فشار قرار داد."),
    ("بهبود شرایط محیطی", "environment", 5, "برنامه‌های حفاظت از منابع طبیعی نتیجهٔ مثبتی نشان دادند."),
    ("اختلال زنجیرهٔ تأمین", "infrastructure", -5, "اختلال در حمل‌ونقل، تحویل کالاها را کندتر کرد."),
    ("افزایش بهره‌وری انرژی", "energy", 6, "بهینه‌سازی مصرف انرژی هزینهٔ تولید را کاهش داد."),
    ("رشد تقاضای داخلی", "industry", 4, "تقاضای داخلی افزایش یافت و به کسب‌وکارها رونق داد."),
    ("بهبود کیفیت آموزش", "education", 4, "برنامه‌های آموزشی جدید به بهبود مهارت نیروی کار کمک کردند."),
    ("سال نسبتاً آرام", None, 0, "اتفاق غیرمنتظرهٔ بزرگی رخ نداد و کشور فرصت تثبیت دستاوردها را داشت."),
]


@dataclass
class CountryState:
    name: str
    budget: int
    treasury: int = 0
    metrics: Dict[str, float] = field(default_factory=lambda: {
        key: 50.0 for key in CATEGORIES
    })
    gdp: float = 100.0
    happiness: float = 50.0


def title(text: str) -> None:
    print("\n" + "═" * 58)
    print(text.center(58))
    print("═" * 58)


def narrator(text: str) -> None:
    print("\n🎙️ راوی: " + textwrap.fill(
        text, width=70, subsequent_indent="      "
    ))


def read_int(prompt: str, minimum: int, maximum: int) -> int:
    while True:
        try:
            value = int(input(prompt).strip())
        except ValueError:
            print("لطفاً یک عدد صحیح وارد کنید.")
            continue
        if minimum <= value <= maximum:
            return value
        print(f"عدد باید بین {minimum} و {maximum} باشد.")


def draw_countries(player_count: int) -> List[str]:
    pool = COUNTRIES[:]
    random.shuffle(pool)
    return pool[:player_count]


def collect_allocations(country: CountryState) -> Dict[str, int]:
    print(f"\nکشور: {country.name}")
    print(f"بودجهٔ قابل‌تصمیم این دور: {country.budget:,} واحد")
    print("درصد بودجه را برای هر بخش وارد کنید؛ مجموع باید دقیقاً ۱۰۰ باشد.")

    percentages: Dict[str, int] = {}
    remaining = 100
    items = list(CATEGORIES.items())

    for index, (key, label) in enumerate(items):
        if index == len(items) - 1:
            value = remaining
            print(f"{label}: {value}% (باقی‌ماندهٔ خودکار)")
        else:
            value = read_int(
                f"{label} (درصد، باقی‌مانده {remaining}%): ",
                0, remaining
            )
        percentages[key] = value
        remaining -= value

    return {
        key: country.budget * percent // 100
        for key, percent in percentages.items()
    }


def clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def calculate_country(
    country: CountryState, allocations: Dict[str, int]
) -> List[str]:
    """تبدیل بودجه به تغییر شاخص‌ها با بازده کاهنده."""
    notes: List[str] = []
    total_spent = sum(allocations.values())
    if total_spent > country.budget:
        raise ValueError("هزینه از بودجه بیشتر شده است.")

    country.treasury += country.budget - total_spent

    for key, amount in allocations.items():
        share = amount / max(country.budget, 1)
        improvement = (share * 34.0) / (1.0 + country.metrics[key] / 120.0)
        country.metrics[key] = clamp(country.metrics[key] + improvement)

    m = country.metrics
    growth = (
        (m["industry"] - 50) * 0.055
        + (m["infrastructure"] - 50) * 0.035
        + (m["energy"] - 50) * 0.025
        + (m["research"] - 50) * 0.035
        + (m["education"] - 50) * 0.020
        + (m["agriculture"] - 50) * 0.015
    )
    country.gdp = max(40.0, country.gdp + 1.8 + growth)

    social = (
        (m["health"] - 50) * 0.10
        + (m["education"] - 50) * 0.08
        + (m["environment"] - 50) * 0.06
        + (m["infrastructure"] - 50) * 0.03
    )
    country.happiness = clamp(country.happiness + social * 0.08)

    revenue = int(country.gdp * 2.2)
    country.treasury += revenue
    notes.append(f"درآمد عمومی این دور: {revenue:,} واحد بودجه.")
    notes.append(f"کل سرمایه‌گذاری انجام‌شده: {total_spent:,} واحد بودجه.")
    return notes


def apply_event(country: CountryState) -> str:
    name, category, impact, description = random.choice(EVENTS)
    if category:
        country.metrics[category] = clamp(
            country.metrics[category] + impact
        )
        country.happiness = clamp(
            country.happiness + (0.5 if impact > 0 else -0.7)
        )
    return f"رویداد سال: {name}. {description}"


def score(country: CountryState) -> float:
    average = sum(country.metrics.values()) / len(country.metrics)
    return country.gdp * 0.25 + country.happiness * 0.30 + average * 0.45


def grade(country: CountryState) -> str:
    result = score(country)
    if result >= 78:
        return "درخشان"
    if result >= 65:
        return "موفق"
    if result >= 52:
        return "در حال پیشرفت"
    return "نیازمند اصلاحات"


def report_country(
    country: CountryState, notes: List[str], event_text: str
) -> None:
    title(f"گزارش عملکرد کشور {country.name}")
    narrator(event_text)
    for note in notes:
        print(" • " + note)

    print("\nشاخص‌های کلیدی:")
    print(f"  تولید ناخالص داخلی (شاخص بازی): {country.gdp:.1f}")
    print(f"  رضایت عمومی: {country.happiness:.1f} از ۱۰۰")
    print(f"  خزانه: {country.treasury:,} واحد")
    for key, label in CATEGORIES.items():
        print(f"  {label}: {country.metrics[key]:.1f}/100")

    narrator(
        f"پس از بررسی تصمیم‌ها و رویدادهای این سال، وضعیت {country.name} "
        f"«{grade(country)}» ارزیابی می‌شود."
    )


def next_budget(country: CountryState) -> int:
    factor = max(0.75, min(1.35, country.gdp / 100.0))
    base = int(1000 * factor)
    available = min(country.treasury, base + country.treasury // 8)
    return max(300, available)


def play() -> None:
    title("شبیه‌ساز متنی مدیریت کشورها")
    narrator(
        "به یک جهان تازه خوش آمدید. هر بازیکن سرپرستی یک کشور را بر عهده "
        "می‌گیرد. شما بودجه را میان بخش‌های مختلف تقسیم می‌کنید و من نتیجهٔ "
        "تصمیم‌ها را روایت می‌کنم."
    )

    player_count = read_int(
        f"چند بازیکن در بازی حضور دارند؟ (۱ تا {min(8, len(COUNTRIES))}): ",
        1, min(8, len(COUNTRIES))
    )
    countries = [
        CountryState(name=name, budget=random.randint(900, 1200))
        for name in draw_countries(player_count)
    ]

    title("قرعه‌کشی کشورها")
    for index, country in enumerate(countries, 1):
        print(f"بازیکن {index}: {country.name}")
        print(f"  بودجهٔ اولیه: {country.budget:,} واحد")
    narrator("قرعه‌کشی انجام شد. هر کشور اکنون بودجهٔ اولیهٔ خود را در اختیار دارد.")

    round_number = 1
    while True:
        title(f"آغاز سال {round_number}")
        narrator(
            "اکنون نوبت تصمیم‌گیری است. هر بازیکن بودجهٔ کشورش را میان هشت "
            "حوزه تقسیم می‌کند. ترتیب بازیکنان در این دور ثابت است."
        )

        for index, country in enumerate(countries, 1):
            title(f"نوبت بازیکن {index}: {country.name}")
            allocations = collect_allocations(country)
            notes = calculate_country(country, allocations)
            event_text = apply_event(country)
            report_country(country, notes, event_text)

        title("جدول وضعیت جهان")
        ranked = sorted(countries, key=score, reverse=True)
        for rank, country in enumerate(ranked, 1):
            print(
                f"{rank}. {country.name:<18} | اقتصاد: {country.gdp:6.1f} "
                f"| رضایت: {country.happiness:5.1f} | ارزیابی: {grade(country)}"
            )

        again = input("\nسال بعدی را آغاز کنیم؟ (بله/خیر): ").strip().lower()
        if again not in {"بله", "ب", "yes", "y"}:
            narrator("این فصل از تاریخ جهان به پایان رسید. از همهٔ بازیکنان سپاسگزاریم.")
            break

        for country in countries:
            country.budget = next_budget(country)
        round_number += 1


def main() -> None:
    try:
        play()
    except (KeyboardInterrupt, EOFError):
        print("\nبازی متوقف شد. تا دیداری دیگر!")


if __name__ == "__main__":
    main()
