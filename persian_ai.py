#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
دستیار هوشمند فارسی مبتنی بر مدل زبانی
تمام منطق برنامه در همین فایل است.

نصب:
    python -m pip install --upgrade torch transformers

اجرا:
    python persian_ai.py

مدل پیش‌فرض: Qwen/Qwen2.5-0.5B-Instruct
در اولین اجرا، مدل از اینترنت دریافت و در حافظهٔ محلی کش می‌شود.
برای انتخاب مدل دیگر:
    PERSIAN_AI_MODEL=Qwen/Qwen2.5-1.5B-Instruct python persian_ai.py
"""

from __future__ import annotations

import json
import os
import sys
import time
import random
from pathlib import Path
from datetime import datetime
from typing import Dict, List

MODEL_NAME = os.getenv("PERSIAN_AI_MODEL", "Qwen/Qwen2.5-0.5B-Instruct")
MAX_HISTORY_MESSAGES = 12
MAX_NEW_TOKENS = 384
TEMPERATURE = 0.7
TOP_P = 0.9
CHAT_DIR = Path.home() / ".persian_ai"

SYSTEM_PROMPT = """تو یک دستیار هوشمند و مفید هستی که به زبان فارسی معیار و روان پاسخ می‌دهد.
- پاسخ‌ها را تا حد امکان فارسی، روشن، دقیق و مودبانه بنویس.
- اگر اصطلاح تخصصی لازم است، معادل انگلیسی آن را نیز در صورت نیاز ذکر کن.
- اگر پاسخ را نمی‌دانی، صادقانه بگو و اطلاعات ساختگی را واقعیت جلوه نده.
- برای موضوعات پیچیده، پاسخ را مرحله‌بندی کن و مثال کوتاه ارائه بده.
- اگر درخواست مبهم است، یک سؤال روشن‌کننده بپرس.
- اطلاعات شخصی یا محرمانهٔ کاربر را درخواست نکن.
"""

def normalize_fa(text: str) -> str:
    """یکسان‌سازی چند نویسهٔ رایج عربی و فارسی."""
    return (
        str(text).replace("ي", "ی").replace("ى", "ی")
        .replace("ك", "ک").replace("\u0640", "")
        .replace("\u200f", "").replace("\u200e", "").strip()
    )


def choose_device(torch):
    if torch.cuda.is_available():
        return "cuda"
    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


class PersianAI:
    """رابط ساده برای بارگذاری مدل، نگهداری تاریخچه و تولید پاسخ فارسی."""

    def __init__(self, model_name: str = MODEL_NAME):
        self.model_name = model_name
        self.messages: List[Dict[str, str]] = []
        self.torch = None
        self.tokenizer = None
        self.model = None
        self.device = "cpu"

    def load(self) -> None:
        print("\nدر حال آماده‌سازی دستیار فارسی...")
        print(f"مدل انتخاب‌شده: {self.model_name}")
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer
        except ImportError as exc:
            raise RuntimeError(
                "کتابخانه‌های لازم نصب نیستند. این دستور را اجرا کن:\n"
                "python -m pip install --upgrade torch transformers"
            ) from exc

        self.torch = torch
        self.device = choose_device(torch)
        print(f"پردازنده: {self.device}")
        print("اگر اولین اجراست، دریافت مدل به اتصال اینترنت نیاز دارد.")

        try:
            self.tokenizer = AutoTokenizer.from_pretrained(
                self.model_name,
                trust_remote_code=False,
            )
            dtype = torch.float16 if self.device == "cuda" else torch.float32
            self.model = AutoModelForCausalLM.from_pretrained(
                self.model_name,
                torch_dtype=dtype,
                low_cpu_mem_usage=True,
                trust_remote_code=False,
            )
            self.model.to(self.device)
            self.model.eval()
        except Exception as exc:
            raise RuntimeError(
                "بارگذاری مدل انجام نشد. اتصال اینترنت، فضای ذخیره‌سازی، "
                "حافظهٔ دستگاه و نام مدل را بررسی کن.\n"
                f"جزئیات فنی: {exc}"
            ) from exc

        print("دستیار آماده است. پیام خود را بنویس. برای راهنما /help را وارد کن.\n")

    def _trim_history(self) -> None:
        if len(self.messages) > MAX_HISTORY_MESSAGES:
            self.messages = self.messages[-MAX_HISTORY_MESSAGES:]

    def reply(self, user_text: str) -> str:
        user_text = normalize_fa(user_text)
        self.messages.append({"role": "user", "content": user_text})
        self._trim_history()

        conversation = [{"role": "system", "content": SYSTEM_PROMPT}]
        conversation.extend(self.messages)

        try:
            prompt = self.tokenizer.apply_chat_template(
                conversation,
                tokenize=False,
                add_generation_prompt=True,
            )
            inputs = self.tokenizer(prompt, return_tensors="pt")
            inputs = {key: value.to(self.device) for key, value in inputs.items()}

            with self.torch.inference_mode():
                output = self.model.generate(
                    **inputs,
                    max_new_tokens=MAX_NEW_TOKENS,
                    do_sample=True,
                    temperature=TEMPERATURE,
                    top_p=TOP_P,
                    repetition_penalty=1.08,
                    pad_token_id=self.tokenizer.eos_token_id,
                    eos_token_id=self.tokenizer.eos_token_id,
                )

            new_tokens = output[0][inputs["input_ids"].shape[1]:]
            answer = self.tokenizer.decode(
                new_tokens, skip_special_tokens=True
            ).strip()
            if not answer:
                answer = "متأسفم، نتوانستم پاسخ مناسبی تولید کنم. لطفاً دوباره بپرس."

            self.messages.append({"role": "assistant", "content": answer})
            self._trim_history()
            return answer
        except Exception:
            if self.messages and self.messages[-1].get("role") == "user":
                self.messages.pop()
            raise

    def reset(self) -> None:
        self.messages.clear()
        print("تاریخچهٔ همین گفت‌وگو پاک شد.")

    def save_chat(self) -> Path:
        CHAT_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = CHAT_DIR / f"conversation_{stamp}.json"
        data = {
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "model": self.model_name,
            "messages": self.messages,
        }
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return path



# ---------------------------------------------------------------------------
# شبیه‌ساز جهان: اقتصاد و ادارهٔ کشورها به‌صورت نوبتی و متنی
# ---------------------------------------------------------------------------

WORLD_COUNTRIES = [
    "ایران", "ترکیه", "آلمان", "فرانسه", "ژاپن", "هند", "برزیل",
    "مصر", "کانادا", "استرالیا", "اندونزی", "مکزیک", "نروژ",
    "کرهٔ جنوبی", "آرژانتین", "ایتالیا", "اسپانیا", "پاکستان",
    "عربستان", "آفریقای جنوبی",
]
WORLD_BUDGET = 1000
WORLD_CATEGORIES = {
    "economy": ("اقتصاد و صنعت", 1.00),
    "education": ("آموزش و پژوهش", 0.65),
    "infrastructure": ("زیرساخت", 0.80),
    "health": ("سلامت عمومی", 0.55),
    "diplomacy": ("دیپلماسی", 0.35),
    "defense": ("آمادگی دفاعی", 0.30),
}


def _clamp(value: float, low: float = 0, high: float = 100) -> float:
    return max(low, min(high, value))


def _read_number(prompt: str, minimum: int = 0) -> int:
    while True:
        raw = input(prompt).strip()
        try:
            value = int(raw)
            if value < minimum:
                print(f"عدد باید حداقل {minimum} باشد.")
                continue
            return value
        except ValueError:
            print("لطفاً یک عدد صحیح وارد کن.")


class WorldSimulator:
    """شبیه‌ساز نوبتی چندکشوری با بودجه، شاخص‌ها و گزارش فارسی."""

    def __init__(self):
        self.round_number = 1
        self.countries = {}
        self.history = []

    def setup(self):
        print("\n" + "=" * 58)
        print("                 شبیه‌ساز جهان")
        print("=" * 58)
        print("هر بازیکن یک کشور انتخاب می‌کند. انتخاب کشور تکراری نیست.")
        available = WORLD_COUNTRIES.copy()
        random.shuffle(available)
        count = _read_number("تعداد بازیکنان (۱ تا ۱۰): ", 1)
        count = min(count, 10)
        for index in range(count):
            player = input(f"نام بازیکن {index + 1}: ").strip() or f"بازیکن {index + 1}"
            while True:
                print("کشورهای باقی‌مانده: " + "، ".join(available))
                selected = normalize_fa(input(f"{player}، کشور خود را انتخاب کن: "))
                match = next((c for c in available if normalize_fa(c) == selected), None)
                if match:
                    available.remove(match)
                    self.countries[match] = {
                        "player": player,
                        "budget": WORLD_BUDGET,
                        "treasury": 0,
                        "economy": 50.0,
                        "education": 50.0,
                        "infrastructure": 50.0,
                        "health": 50.0,
                        "diplomacy": 50.0,
                        "defense": 50.0,
                        "stability": 60.0,
                        "population": 10.0,
                    }
                    break
                print("این کشور در فهرست نیست یا قبلاً انتخاب شده است.")
        print(f"\nبازی با {len(self.countries)} کشور آغاز شد.")
        print(f"بودجهٔ اولیهٔ هر کشور: {WORLD_BUDGET} واحد")
        print("شاخص‌ها از ۰ تا ۱۰۰ هستند. هر نوبت معادل یک دورهٔ فرضی است.")

    def show_status(self):
        print(f"\n--- وضعیت جهان | دور {self.round_number} ---")
        for name, state in self.countries.items():
            print(
                f"{name} ({state['player']}) | خزانه: {state['treasury']:.0f} | "
                f"بودجهٔ قابل‌تصمیم: {state['budget']:.0f} | "
                f"اقتصاد: {state['economy']:.1f} | ثبات: {state['stability']:.1f}"
            )

    def _collect_orders(self):
        orders = {}
        print("\n--- مرحلهٔ تصمیم‌گیری ---")
        print("بودجه را میان بخش‌ها تقسیم کن. مجموع هزینه‌ها نباید از بودجه بیشتر شود.")
        print("برای هر بخش عدد صفر تا سقف بودجه را وارد کن.")
        for name, state in self.countries.items():
            print(f"\nکشور: {name} | بازیکن: {state['player']} | بودجه: {state['budget']:.0f}")
            allocation = {}
            remaining = int(state["budget"])
            for key, (label, _) in WORLD_CATEGORIES.items():
                amount = _read_number(f"  {label} (مانده {remaining}): ", 0)
                while amount > remaining:
                    print("این مقدار از بودجهٔ باقی‌مانده بیشتر است.")
                    amount = _read_number(f"  {label} (مانده {remaining}): ", 0)
                allocation[key] = amount
                remaining -= amount
            orders[name] = allocation
            print(f"بودجهٔ استفاده‌نشده: {remaining}")
        return orders

    def _resolve_country(self, name, allocation):
        state = self.countries[name]
        spent = sum(allocation.values())
        state["treasury"] += state["budget"] - spent

        # اثرها عمداً کلان و انتزاعی‌اند؛ این بازی شبیه‌ساز سیاست عمومی است.
        for key, amount in allocation.items():
            _, weight = WORLD_CATEGORIES[key]
            state[key] = _clamp(state[key] + (amount / max(WORLD_BUDGET, 1)) * 18 * weight)

        economic_push = allocation["economy"] / WORLD_BUDGET
        education_push = allocation["education"] / WORLD_BUDGET
        infrastructure_push = allocation["infrastructure"] / WORLD_BUDGET
        health_push = allocation["health"] / WORLD_BUDGET
        diplomacy_push = allocation["diplomacy"] / WORLD_BUDGET
        defense_push = allocation["defense"] / WORLD_BUDGET

        # رشد اقتصادی از ترکیب سرمایه‌گذاری و شرایط داخلی به دست می‌آید.
        growth = (
            (state["economy"] - 50) * 0.012
            + economic_push * 1.8
            + education_push * 0.45
            + infrastructure_push * 0.65
            + random.uniform(-0.45, 0.45)
        )
        state["economy"] = _clamp(state["economy"] + growth)
        state["stability"] = _clamp(
            state["stability"] + health_push * 1.2 + education_push * 0.5
            + economic_push * 0.35 - max(0, 0.7 - economic_push) * 0.8
            + random.uniform(-0.8, 0.8)
        )
        state["population"] = max(
            1.0, state["population"] + (state["health"] - 50) * 0.002
            + random.uniform(-0.03, 0.05)
        )
        state["budget"] = max(
            100, int(WORLD_BUDGET * (0.65 + state["economy"] / 125)
                     + state["stability"] * 1.2 + state["treasury"] * 0.08)
        )
        state["treasury"] = max(0, state["treasury"] * 0.92)

        notes = []
        if economic_push >= 0.35:
            notes.append("سرمایه‌گذاری اقتصادی به افزایش ظرفیت تولید کمک کرد")
        if education_push >= 0.25:
            notes.append("بخش آموزش و پژوهش تقویت شد")
        if infrastructure_push >= 0.25:
            notes.append("زیرساخت‌های کشور توسعه یافت")
        if health_push >= 0.20:
            notes.append("خدمات سلامت بهبود پیدا کرد")
        if diplomacy_push >= 0.20:
            notes.append("فعالیت دیپلماتیک کشور گسترش یافت")
        if defense_push >= 0.20:
            notes.append("شاخص آمادگی دفاعی افزایش یافت")
        if not notes:
            notes.append("تغییرات این دوره محدود بود و منابع با احتیاط تخصیص یافت")
        if state["stability"] < 35:
            notes.append("ثبات داخلی پایین است و مدیریت اقتصادی با دشواری روبه‌روست")
        elif state["stability"] > 75:
            notes.append("ثبات داخلی مطلوب، اجرای برنامه‌ها را آسان‌تر کرد")

        return {
            "spent": spent,
            "growth": growth,
            "notes": notes,
            "allocation": allocation.copy(),
        }

    def _diplomatic_effects(self, results):
        # تعامل کشورها فقط در سطح اعتماد و همکاری عمومی مدل می‌شود.
        names = list(self.countries)
        for name in names:
            partners = [other for other in names if other != name]
            if not partners:
                continue
            own = results[name]["allocation"]["diplomacy"]
            if own >= 200:
                partner = random.choice(partners)
                other_diplomacy = results[partner]["allocation"]["diplomacy"]
                if other_diplomacy >= 100:
                    self.countries[name]["diplomacy"] = _clamp(
                        self.countries[name]["diplomacy"] + 0.8
                    )
                    self.countries[partner]["diplomacy"] = _clamp(
                        self.countries[partner]["diplomacy"] + 0.5
                    )
                    results[name]["notes"].append(
                        f"گفت‌وگو با {partner} زمینهٔ همکاری محدودی ایجاد کرد"
                    )
                    results[partner]["notes"].append(
                        f"ارتباط دیپلماتیک با {name} تقویت شد"
                    )

    def _narrate(self, name, result):
        state = self.countries[name]
        direction = "رشد" if result["growth"] >= 0 else "افت"
        print(f"\n╔══ گزارش راوی: {name} ══")
        print(f"║ بازیکن: {state['player']}")
        print(f"║ بودجهٔ مصرف‌شده: {result['spent']} واحد")
        print(f"║ اقتصاد: {direction} {abs(result['growth']):.2f} امتیازی")
        print("║ رویدادهای این دوره:")
        for note in result["notes"]:
            print(f"║ • {note}")
        print(
            f"║ شاخص‌ها | اقتصاد {state['economy']:.1f} | "
            f"آموزش {state['education']:.1f} | زیرساخت {state['infrastructure']:.1f}"
        )
        print(
            f"║ سلامت {state['health']:.1f} | دیپلماسی {state['diplomacy']:.1f} | "
            f"آمادگی دفاعی {state['defense']:.1f} | ثبات {state['stability']:.1f}"
        )
        print(f"║ بودجهٔ دور بعد: {state['budget']} واحد")
        print("╚" + "═" *  thirty if False else "╚════════════════════════════")

    def play_round(self):
        orders = self._collect_orders()
        results = {
            name: self._resolve_country(name, allocation)
            for name, allocation in orders.items()
        }
        self._diplomatic_effects(results)
        print("\n" + "=" * 58)
        print(f"                 نتایج دور {self.round_number}")
        print("=" * 58)
        for name, result in results.items():
            self._narrate(name, result)
        self.history.append({"round": self.round_number, "results": results})
        self.round_number += 1

    def run(self):
        self.setup()
        while True:
            self.show_status()
            choice = input("\n[Enter] شروع دور بعد | /status وضعیت | /end پایان بازی: ").strip().lower()
            if choice in {"/end", "/exit", "پایان"}:
                print("\nراوی: بازی به پایان رسید. جدول نهایی کشورها:")
                ranked = sorted(
                    self.countries.items(),
                    key=lambda item: (
                        item[1]["economy"] + item[1]["stability"]
                        + item[1]["education"] + item[1]["health"]
                    ),
                    reverse=True,
                )
                for rank, (name, state) in enumerate(ranked, 1):
                    score = (
                        state["economy"] + state["stability"]
                        + state["education"] + state["health"]
                    ) / 4
                    print(f"{rank}. {name} — امتیاز توسعه {score:.1f}")
                break
            if choice == "/status":
                continue
            self.play_round()



def print_help() -> None:
    print(
        "\nدستورهای قابل استفاده:\n"
        "  /help   نمایش این راهنما\n"
        "  /reset  پاک کردن تاریخچهٔ گفت‌وگوی جاری\n"
        "  /save   ذخیرهٔ مکالمه در پوشهٔ خانگی\n"
        "  /exit   خروج از برنامه\n"
    )


def main() -> None:
    print("=" * 52)
    print("             دستیار هوشمند فارسی")
    print("=" * 52)
    assistant = PersianAI()

    try:
        assistant.load()
    except RuntimeError as exc:
        print(f"\nخطا: {exc}")
        sys.exit(1)

    print_help()
    while True:
        try:
            user_text = input("شما: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nدستیار: خداحافظ!")
            break

        if not user_text:
            continue

        command = user_text.lower()
        if command in {"/exit", "/quit", "خروج"}:
            print("دستیار: خداحافظ!")
            break
        if command == "/help":
            print_help()
            continue
        if command == "/reset":
            assistant.reset()
            continue
        if command == "/world":
            try:
                WorldSimulator().run()
            except (KeyboardInterrupt, EOFError):
                print("\\nراوی: شبیه‌ساز متوقف شد.")
            continue
        if command == "/save":
            try:
                print(f"گفت‌وگو ذخیره شد: {assistant.save_chat()}")
            except OSError as exc:
                print(f"ذخیره‌سازی ناموفق بود: {exc}")
            continue

        started = time.time()
        print("\nدستیار: ", end="", flush=True)
        try:
            print(assistant.reply(user_text))
            print(f"\n[زمان پاسخ: {time.time() - started:.1f} ثانیه]\n")
        except Exception as exc:
            print(f"\nخطا در تولید پاسخ: {exc}\n")


if __name__ == "__main__":
    main()
