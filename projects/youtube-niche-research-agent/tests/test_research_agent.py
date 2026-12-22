import sys
import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import demo
import test_logic
import test_yt_parse


class YouTubeNicheResearchAgentTests(unittest.TestCase):
    def test_parser_suite(self):
        test_yt_parse.main()

    def test_logic_and_excel_suite(self):
        test_logic.main()

    def test_offline_demo_generates_valid_workbook(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "demo.xlsx"
            result = demo.run_demo(out)
            self.assertTrue(result.exists())
            wb = load_workbook(result)
            self.assertEqual(
                wb.sheetnames,
                ["Сводка", "Финальный отбор", "Первичный отбор", "Отклонённые и ошибки"],
            )
            self.assertGreaterEqual(wb["Финальный отбор"].max_row, 6)
            self.assertGreaterEqual(wb["Первичный отбор"].max_row, 6)


if __name__ == "__main__":
    unittest.main()
