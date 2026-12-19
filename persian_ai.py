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
