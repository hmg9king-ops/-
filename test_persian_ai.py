import tempfile
import unittest
from pathlib import Path

from persian_ai import PersianAssistant, normalize


class PersianAssistantTests(unittest.TestCase):
    def test_normalize_arabic_letters(self):
        self.assertEqual(normalize("كتاب"), normalize("کتاب"))

    def test_builtin_greeting(self):
        bot = PersianAssistant(Path(tempfile.mkdtemp()) / "memory.json")
        self.assertIn("سلام", bot.answer("سلام"))

    def test_teach_and_persist(self):
        path = Path(tempfile.mkdtemp()) / "memory.json"
        bot = PersianAssistant(path)
        bot.teach("پایتخت ایران چیست؟", "تهران")
        another_bot = PersianAssistant(path)
        self.assertEqual(another_bot.answer("پایتخت ایران چیست؟"), "تهران")


if __name__ == "__main__":
    unittest.main()
