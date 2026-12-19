#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""شبیه‌ساز متنی مدیریت کشورها؛ اجرا با: python persian_ai.py"""

from __future__ import annotations

import random
import textwrap
import json
from pathlib import Path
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

# المان‌های سفارشی در کنار بخش‌های پیش‌فرض نگهداری می‌شوند.
CUSTOM_ELEMENTS_FILE = Path(__file__).with_name("custom_elements.json")
CUSTOM_ELEMENT_DETAILS_FILE = Path(__file__).with_name("custom_element_details.json")
ELEMENT_DETAILS: Dict[str, dict] = {}


def load_element_details() -> None:
    """بارگذاری ویژگی‌ها و رفتار المان‌های سفارشی."""
    try:
        data = json.loads(CUSTOM_ELEMENT_DETAILS_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            ELEMENT_DETAILS.update({
                key: value for key, value in data.items()
                if isinstance(key, str) and isinstance(value, dict)
            })
    except (OSError, json.JSONDecodeError):
        pass


def save_element_details() -> None:
    CUSTOM_ELEMENT_DETAILS_FILE.write_text(
        json.dumps(ELEMENT_DETAILS, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


load_element_details()


def load_custom_elements() -> None:
    """بارگذاری المان‌های سفارشی ذخیره‌شده از اجراهای قبلی."""
    try:
        data = json.loads(CUSTOM_ELEMENTS_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            for key, label in data.items():
                if isinstance(key, str) and key.startswith("custom_") and isinstance(label, str):
                    CATEGORIES[key] = label
    except (OSError, json.JSONDecodeError):
        pass


def save_custom_elements() -> None:
    custom = {key: label for key, label in CATEGORIES.items()
              if key.startswith("custom_")}
    CUSTOM_ELEMENTS_FILE.write_text(
        json.dumps(custom, ensure_ascii=False, indent=2), encoding="utf-8"
    )


load_custom_elements()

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

    # المان‌های سفارشی اقتصادی، متناسب با بودجهٔ تخصیص‌یافته سود ایجاد می‌کنند.
    custom_profit = 0.0
    for key, amount in allocations.items():
        details = ELEMENT_DETAILS.get(key, {})
        element_type = str(details.get("type", "")).strip().lower()
        if element_type in {"اقتصادی", "economic"}:
            try:
                profit_rate = max(0.0, min(100.0, float(details.get("profit_percent", 0))))
            except (TypeError, ValueError):
                profit_rate = 0.0
            custom_profit += amount * profit_rate / 100.0
    if custom_profit:
        profit = int(custom_profit)
        country.treasury += profit
        notes.append(f"سود المان‌های اقتصادی سفارشی: {profit:,} واحد بودجه.")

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




class CountryGameGUI:
    """رابط گرافیکی ساده با کتابخانهٔ استاندارد Tkinter."""

    def __init__(self, root):
        import tkinter as tk
        from tkinter import ttk, messagebox

        self.tk = tk
        self.ttk = ttk
        self.messagebox = messagebox
        self.root = root
        self.root.title("جهان‌ساز | مدیریت کشورها")
        self.root.geometry("920x720")
        self.root.minsize(760, 620)
        self.root.configure(bg="#f4f1eb")

        self.colors = {
            "bg": "#f4f1eb", "card": "#fffdf8", "ink": "#263238",
            "muted": "#718096", "accent": "#477c70", "accent2": "#e7b66b",
            "line": "#e6e0d5", "soft": "#eaf2ee",
        }
        self.countries = []
        self.round_number = 1
        self.player_index = 0
        self.vars = {}
        self._style()
        self.show_start()

    def _style(self):
        style = self.ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background=self.colors["bg"])
        style.configure("Card.TFrame", background=self.colors["card"])
        style.configure("TLabel", background=self.colors["bg"],
                        foreground=self.colors["ink"], font=("Tahoma", 10))
        style.configure("Title.TLabel", font=("Tahoma", 21, "bold"),
                        foreground=self.colors["accent"])
        style.configure("Sub.TLabel", font=("Tahoma", 10),
                        foreground=self.colors["muted"])
        style.configure("Card.TLabel", background=self.colors["card"],
                        foreground=self.colors["ink"], font=("Tahoma", 10))
        style.configure("CardTitle.TLabel", background=self.colors["card"],
                        foreground=self.colors["accent"], font=("Tahoma", 13, "bold"))
        style.configure("TButton", font=("Tahoma", 10, "bold"), padding=(15, 9))
        style.configure("Accent.TButton", background=self.colors["accent"],
                        foreground="white")
        style.map("Accent.TButton", background=[("active", "#35675c")])
        style.configure("TSpinbox", padding=5, font=("Tahoma", 10))

    def _clear(self):
        for child in self.root.winfo_children():
            child.destroy()

    def _page(self, title_text, subtitle=None):
        self._clear()
        outer = self.ttk.Frame(self.root, padding=26)
        outer.pack(fill="both", expand=True)
        self.ttk.Label(outer, text="✦  جهان‌ساز", style="Title.TLabel").pack(anchor="e")
        self.ttk.Label(outer, text=title_text,
                       font=("Tahoma", 16, "bold")).pack(anchor="e", pady=(18, 3))
        if subtitle:
            self.ttk.Label(outer, text=subtitle, style="Sub.TLabel").pack(anchor="e")
        return outer

    def _card(self, parent):
        card = self.ttk.Frame(parent, style="Card.TFrame", padding=18)
        card.pack(fill="x", pady=9)
        return card

    def show_start(self):
        page = self._page("به بازی مدیریت کشورها خوش آمدی!",
                          "تصمیم‌های هوشمندانه بگیر، کشورها را آباد کن و نتیجه را ببین.")
        card = self._card(page)
        self.ttk.Label(card, text="🌍  چند بازیکن دارید؟",
                       style="CardTitle.TLabel").pack(anchor="e", pady=(0, 12))
        self.count_var = self.tk.IntVar(value=2)
        row = self.ttk.Frame(card, style="Card.TFrame")
        row.pack(anchor="e")
        self.ttk.Spinbox(row, from_=1, to=8, width=6,
                         textvariable=self.count_var).pack(side="right", padx=8)
        self.ttk.Label(row, text="تعداد بازیکنان", style="Card.TLabel").pack(side="right")
        self.ttk.Button(card, text="＋ افزودن المان دلخواه",
                        command=self.add_custom_element).pack(anchor="e", pady=(12, 0))
        self.ttk.Button(page, text="شروع بازی  ←", style="Accent.TButton",
                        command=self.start_game).pack(anchor="e", pady=16)

    def add_custom_element(self):
        from tkinter import simpledialog

        label = simpledialog.askstring(
            "افزودن المان",
            "نام المان جدید را وارد کنید؛ مثلاً کارخانه پتروشیمی:",
            parent=self.root,
        )
        if label is None:
            return
        label = label.strip()
        if not label:
            self.messagebox.showwarning("نام خالی", "برای المان یک نام وارد کنید.")
            return
        if label in CATEGORIES.values():
            self.messagebox.showinfo("المان تکراری", "این المان از قبل وجود دارد.")
            return

        # دریافت مشخصات عملکردی المان
        element_type = simpledialog.askstring(
            "نوع المان", "نوع اصلی را وارد کنید (مثلاً اقتصادی):", parent=self.root
        )
        if element_type is None or not element_type.strip():
            return
        subtype = simpledialog.askstring(
            "زیرنوع المان", "زیرنوع را وارد کنید (مثلاً انرژی):", parent=self.root
        )
        if subtype is None or not subtype.strip():
            return
        profit_text = simpledialog.askstring(
            "درصد سود", "درصد سود را وارد کنید (۰ تا ۱۰۰):", parent=self.root
        )
        if profit_text is None:
            return
        try:
            profit_percent = float(profit_text.replace("٪", "").replace(",", "."))
            if not 0 <= profit_percent <= 100:
                raise ValueError
        except ValueError:
            self.messagebox.showerror("درصد نامعتبر", "درصد سود باید عددی بین ۰ تا ۱۰۰ باشد.")
            return
        region = simpledialog.askstring(
            "منطقه", "منطقهٔ فعالیت را وارد کنید (پیش‌فرض: پیش فرض):",
            initialvalue="پیش فرض", parent=self.root
        )
        if region is None or not region.strip():
            region = "پیش فرض"
        security_text = simpledialog.askstring(
            "امنیت", "سطح امنیت را وارد کنید (۰ تا ۱۰۰۰):",
            initialvalue="0", parent=self.root
        )
        if security_text is None:
            return
        try:
            security = int(security_text)
            if not 0 <= security <= 1000:
                raise ValueError
        except ValueError:
            self.messagebox.showerror("امنیت نامعتبر", "امنیت باید عدد صحیحی بین ۰ تا ۱۰۰۰ باشد.")
            return

        number = 1
        while f"custom_{number}" in CATEGORIES:
            number += 1
        key = f"custom_{number}"
        CATEGORIES[key] = label
        ELEMENT_DETAILS[key] = {
            "type": element_type.strip(),
            "subtype": subtype.strip(),
            "profit_percent": profit_percent,
            "region": region.strip(),
            "security": security,
        }
        try:
            save_custom_elements()
            save_element_details()
        except OSError as exc:
            del CATEGORIES[key]
            ELEMENT_DETAILS.pop(key, None)
            self.messagebox.showerror(
                "خطا در ذخیره‌سازی", f"المان ذخیره نشد:\\n{exc}"
            )
            return
        self.messagebox.showinfo(
            "المان اضافه شد",
            f"«{label}» با نوع {element_type.strip()} ({subtype.strip()})، سود {profit_percent:g}٪، "
            f"منطقهٔ {region.strip()} و امنیت {security} ثبت شد. از این پس در تقسیم بودجه نمایش داده می‌شود.",
        )

    def start_game(self):
        count = self.count_var.get()
        if not 1 <= count <= 8:
            self.messagebox.showerror("تعداد نامعتبر", "تعداد بازیکنان باید بین ۱ تا ۸ باشد.")
            return
        self.countries = [
            CountryState(name=name, budget=random.randint(900, 1200))
            for name in draw_countries(count)
        ]
        self.round_number = 1
        self.player_index = 0
        self.show_turn()

    def show_turn(self):
        country = self.countries[self.player_index]
        page = self._page(
            f"سال {self.round_number}  |  نوبت بازیکن {self.player_index + 1}",
            f"کشور: {country.name}     •     بودجهٔ این دور: {country.budget:,} واحد"
        )
        card = self._card(page)
        self.ttk.Label(card, text="بودجه را میان بخش‌ها تقسیم کن",
                       style="CardTitle.TLabel").pack(anchor="e")
        self.ttk.Label(card, text="درصدها باید در مجموع دقیقاً ۱۰۰ شوند.",
                       style="Card.TLabel").pack(anchor="e", pady=(4, 12))

        self.vars = {}
        grid = self.ttk.Frame(card, style="Card.TFrame")
        grid.pack(fill="x")
        for index, (key, label) in enumerate(CATEGORIES.items()):
            row, col = divmod(index, 2)
            cell = self.ttk.Frame(grid, style="Card.TFrame", padding=7)
            cell.grid(row=row, column=col, sticky="ew", padx=5, pady=4)
            self.ttk.Label(cell, text=label, style="Card.TLabel").pack(anchor="e")
            var = self.tk.IntVar(value=12 if index < 7 else 16)
            self.vars[key] = var
            self.ttk.Spinbox(cell, from_=0, to=100, width=7,
                             textvariable=var).pack(anchor="e", pady=4)
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        self.total_var = self.tk.StringVar(value="مجموع: 100٪")
        self.ttk.Label(card, textvariable=self.total_var,
                       style="CardTitle.TLabel").pack(anchor="e", pady=(10, 0))
        for var in self.vars.values():
            var.trace_add("write", self.update_total)

        self.ttk.Button(page, text="ثبت تصمیم‌ها و ادامه  ←",
                        style="Accent.TButton", command=self.submit_turn).pack(
                            anchor="e", pady=12)
        self.ttk.Label(page, text="نکته: اگر مجموع درصدها ۱۰۰ نیست، مقدارها را اصلاح کن.",
                       style="Sub.TLabel").pack(anchor="e")

    def update_total(self, *_):
        try:
            total = sum(v.get() for v in self.vars.values())
            self.total_var.set(f"مجموع: {total}٪")
        except (ValueError, self.tk.TclError):
            self.total_var.set("مجموع: مقدار نامعتبر")

    def submit_turn(self):
        country = self.countries[self.player_index]
        try:
            percentages = {key: var.get() for key, var in self.vars.items()}
        except (ValueError, self.tk.TclError):
            self.messagebox.showerror("ورودی نامعتبر", "همهٔ درصدها باید عدد صحیح باشند.")
            return
        if any(value < 0 or value > 100 for value in percentages.values()):
            self.messagebox.showerror("ورودی نامعتبر", "هر درصد باید بین صفر تا ۱۰۰ باشد.")
            return
        if sum(percentages.values()) != 100:
            self.messagebox.showwarning("تقسیم بودجه", "مجموع درصدها باید دقیقاً ۱۰۰ باشد.")
            return

        allocations = {
            key: country.budget * percent // 100
            for key, percent in percentages.items()
        }
        notes = calculate_country(country, allocations)
        event_text = apply_event(country)
        self.show_report(country, notes, event_text)

    def show_report(self, country, notes, event_text):
        page = self._page(f"گزارش کشور {country.name}",
                          f"سال {self.round_number}  •  {grade(country)}")
        card = self._card(page)
        self.ttk.Label(card, text="رویداد این سال",
                       style="CardTitle.TLabel").pack(anchor="e")
        self.ttk.Label(card, text=event_text, style="Card.TLabel",
                       wraplength=790, justify="right").pack(anchor="e", pady=6)
        self.ttk.Label(card, text=f"اقتصاد: {country.gdp:.1f}    |    "
                                  f"رضایت عمومی: {country.happiness:.1f}/100",
                       style="CardTitle.TLabel").pack(anchor="e", pady=8)
        self.ttk.Label(card, text=f"خزانه: {country.treasury:,} واحد",
                       style="Card.TLabel").pack(anchor="e")
        self.ttk.Label(card, text="شاخص‌های کشور",
                       style="CardTitle.TLabel").pack(anchor="e", pady=(14, 5))
        for key, label in CATEGORIES.items():
            value = country.metrics[key]
            details = ELEMENT_DETAILS.get(key)
            display_label = label
            if details:
                display_label += (
                    f" | {details.get('type', '')} - {details.get('subtype', '')}"
                    f" | سود {details.get('profit_percent', 0)}٪"
                    f" | منطقه: {details.get('region', 'پیش فرض')}"
                    f" | امنیت: {details.get('security', 0)}/۱۰۰۰"
                )
            line = self.ttk.Frame(card, style="Card.TFrame")
            line.pack(fill="x", pady=3)
            self.ttk.Label(line, text=f"{display_label}  —  {value:.1f}/100",
                           style="Card.TLabel", wraplength=650,
                           justify="right").pack(side="right")
            bar = self.ttk.Progressbar(line, maximum=100, value=value, length=190)
            bar.pack(side="left", padx=8)
        self.ttk.Label(card, text="   •   ".join(notes), style="Card.TLabel",
                       wraplength=790, justify="right").pack(anchor="e", pady=(12, 0))

        self.ttk.Button(page, text="ادامه  ←", style="Accent.TButton",
                        command=self.next_player).pack(anchor="e", pady=12)

    def next_player(self):
        self.player_index += 1
        if self.player_index < len(self.countries):
            self.show_turn()
        else:
            self.show_ranking()

    def show_ranking(self):
        page = self._page("جدول وضعیت جهان",
                          f"پایان سال {self.round_number}؛ عملکرد کشورها را مقایسه کن.")
        card = self._card(page)
        ranked = sorted(self.countries, key=score, reverse=True)
        for rank, country in enumerate(ranked, 1):
            line = self.ttk.Frame(card, style="Card.TFrame", padding=8)
            line.pack(fill="x", pady=4)
            self.ttk.Label(line, text=f"{rank}.  {country.name}",
                           style="CardTitle.TLabel").pack(side="right")
            self.ttk.Label(
                line, text=f"امتیاز {score(country):.1f}  |  اقتصاد {country.gdp:.1f}"
                           f"  |  رضایت {country.happiness:.1f}  |  {grade(country)}",
                style="Card.TLabel"
            ).pack(side="left")

        buttons = self.ttk.Frame(page)
        buttons.pack(fill="x", pady=12)
        self.ttk.Button(buttons, text="پایان بازی",
                        command=self.show_start).pack(side="left")
        self.ttk.Button(buttons, text="سال بعدی  ←", style="Accent.TButton",
                        command=self.next_year).pack(side="right")

    def next_year(self):
        for country in self.countries:
            country.budget = next_budget(country)
        self.round_number += 1
        self.player_index = 0
        self.show_turn()


def main() -> None:
    try:
        import tkinter as tk
        root = tk.Tk()
        CountryGameGUI(root)
        root.mainloop()
    except ImportError:
        print("Tkinter در این پایتون نصب نیست؛ برای اجرای نسخهٔ گرافیکی آن را فعال کنید.")
        play()
    except (KeyboardInterrupt, EOFError):
        print("\nبازی متوقف شد. تا دیداری دیگر!")


if __name__ == "__main__":
    main()
