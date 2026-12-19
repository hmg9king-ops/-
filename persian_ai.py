#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""دستیار فارسی آفلاین؛ نمونه‌ای سبک و قابل‌گسترش با کتابخانه‌های استاندارد پایتون."""

from __future__ import annotations

import json
import re
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MEMORY_FILE = ROOT / "data" / "ai_memory.json"

KNOWLEDGE = {
    "سلام": "سلام! خوش آمدی. چطور می‌توانم کمکت کنم؟",
    "خوبی": "ممنون، آماده‌ام کمکت کنم. تو چطوری؟",
    "اسمت چیه": "من دستیار فارسی هستم؛ یک برنامهٔ ساده و آفلاین که با پایتون نوشته شده است.",
    "چه کارهایی بلدی": "فعلاً گفت‌وگوی ساده، پاسخ به پرسش‌های پرتکرار و یادگیری پاسخ‌هایی را که به من آموزش می‌دهی بلدم.",
    "پایتون چیست": "پایتون یک زبان برنامه‌نویسی خوانا و چندمنظوره است که برای وب، داده، اتوماسیون و هوش مصنوعی استفاده می‌شود.",
    "هوش مصنوعی چیست": "هوش مصنوعی شاخه‌ای از علوم رایانه است که سامانه‌هایی برای انجام وظایف نیازمند توانایی‌هایی مانند تشخیص الگو و فهم زبان می‌سازد.",
    "خداحافظ": "خداحافظ! هر وقت خواستی می‌توانی دوباره گفت‌وگو را شروع کنی.",
}


def normalize(text: str) -> str:
    """یکسان‌سازی شکل‌های رایج حروف و فاصله‌ها در متن فارسی."""
    text = unicodedata.normalize("NFKC", str(text)).casefold()
    text = text.replace("ي", "ی").replace("ى", "ی").replace("ك", "ک")
    text = text.replace("\u200c", " ")
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    return " ".join(text.split())


class PersianAssistant:
    def __init__(self, memory_file: Path = MEMORY_FILE):
        self.memory_file = Path(memory_file)
        self.memory = {}
        self.load_memory()

    def load_memory(self) -> None:
        if not self.memory_file.exists():
            return
        try:
            data = json.loads(self.memory_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                self.memory = {
                    normalize(question): str(answer)
                    for question, answer in data.items()
                    if normalize(question) and isinstance(answer, str)
                }
        except (OSError, json.JSONDecodeError):
            # فایل خراب یا غیرقابل‌خواندن نباید اجرای دستیار را متوقف کند.
            self.memory = {}

    def save_memory(self) -> None:
        self.memory_file.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.memory_file.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(self.memory, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(self.memory_file)

    def teach(self, question: str, answer: str) -> str:
        question_key = normalize(question)
        answer = answer.strip()
        if len(question_key) < 2 or not answer:
            return "پرسش و پاسخ نباید خالی باشند."
        self.memory[question_key] = answer
        self.save_memory()
        return "یاد گرفتم! از این به بعد برای این پرسش از پاسخ تو استفاده می‌کنم."

    def answer(self, text: str) -> str:
        query = normalize(text)
        if not query:
            return "لطفاً یک جمله یا پرسش بنویس."

        if query in self.memory:
            return self.memory[query]
        if query in KNOWLEDGE:
            return KNOWLEDGE[query]

        candidates = list(self.memory.items()) + [
            (normalize(question), answer) for question, answer in KNOWLEDGE.items()
        ]
        best_question, best_answer, best_score = "", "", 0.0
        for question, answer in candidates:
            score = SequenceMatcher(None, query, question).ratio()
            if score > best_score:
                best_question, best_answer, best_score = question, answer, score

        if best_score >= 0.72:
            return best_answer
        return (
            "هنوز پاسخ این پرسش را نمی‌دانم. می‌توانی این‌طور به من یاد بدهی:\n"
            "یاد بگیر: پرسش => پاسخ"
        )


def main() -> None:
    assistant = PersianAssistant()
    print("دستیار فارسی آماده است. برای راهنما «کمک» و برای پایان «خروج» را بنویس.")
    while True:
        try:
            user_text = input("\nشما: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nدستیار: خداحافظ!")
            break

        command = normalize(user_text)
        if command in {"خروج", "تمام", "exit", "quit"}:
            print("دستیار: خداحافظ!")
            break
        if command in {"کمک", "راهنما", "help"}:
            print(
                "دستیار: برای گفت‌وگو پیام بنویس.\n"
                "برای آموزش پاسخ جدید:\n"
                "یاد بگیر: پایتون چیست؟ => پایتون یک زبان برنامه‌نویسی است."
            )
            continue

        teach_match = re.match(r"^\s*یاد\s*بگیر\s*:\s*(.*?)\s*=>\s*(.*?)\s*$", user_text)
        if teach_match:
            print("دستیار:", assistant.teach(*teach_match.groups()))
            continue

        print("دستیار:", assistant.answer(user_text))


if __name__ == "__main__":
    main()
