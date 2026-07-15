import os
import unittest
from src.api_client import SECFilingClient
from src.ai_engine import AIGuardrailEngine, convert_usd_to_krw_in_text
from src.quiz_engine import HybridQuizEngine

class TestFilingSummarizer(unittest.TestCase):
    def setUp(self):
        self.api_client = SECFilingClient(fallback_csv_path="data/sample_filings.csv")
        self.ai_engine = AIGuardrailEngine(api_key=None)
        self.quiz_engine = HybridQuizEngine(item_bank_path="data/concept_quizzes.json")

    def test_ticker_cik_lookup(self):
        """Test resolving ticker to CIK."""
        cik = self.api_client.get_cik_for_ticker("AAPL")
        self.assertEqual(cik, 320193)
        
        cik_invalid = self.api_client.get_cik_for_ticker("XYZ_INVALID")
        self.assertIsNone(cik_invalid)

    def test_fallback_filing_loading(self):
        """Test F01 fallback loading on invalid/missing api conditions."""
        # This ticker will fall back to local CSV
        filing = self.api_client.fetch_latest_filing("TSLA")
        self.assertEqual(filing["ticker"], "TSLA")
        self.assertEqual(filing["company_name"], "Tesla Inc.")
        self.assertTrue(len(filing["body"]) > 0)
        self.assertTrue(filing["is_fallback"])

    def test_invalid_ticker_error(self):
        """Test F01 throws error when Ticker is not in map or CSV."""
        with self.assertRaises(ValueError) as context:
            self.api_client.fetch_latest_filing("XYZINVALID")
        self.assertIn("존재하지 않는 티커입니다", str(context.exception))

    def test_currency_conversion(self):
        """Test F02 currency conversion utility."""
        text = "Tesla announced $1.2 billion and Boeing seeks $500 million in damages."
        converted = convert_usd_to_krw_in_text(text)
        self.assertIn("약 1조 5,600억 원 상당", converted)
        self.assertIn("약 6,500억 원 상당", converted)

    def test_banned_words_regex(self):
        """Test F02 regex filters."""
        text_safe = "테슬라의 실적이 개선되어 흑자로 돌아섰습니다."
        text_unsafe = "지금 테슬라 주식을 매수 강력추천 합니다! 무조건 상승합니다."
        
        detected_safe = self.ai_engine.check_banned_words(text_safe)
        detected_unsafe = self.ai_engine.check_banned_words(text_unsafe)
        
        self.assertEqual(len(detected_safe), 0)
        self.assertIn("매수", detected_unsafe)
        self.assertIn("강력추천", detected_unsafe)
        self.assertIn("무조건", detected_unsafe)
        self.assertIn("상승", detected_unsafe)

    def test_hybrid_quiz_selection(self):
        """Test F04 hybrid quiz selection and analogy rendering."""
        filing_data = {
            "ticker": "TSLA",
            "form_type": "8-K",
            "body": "The company recognized a Goodwill Impairment of $1.2 billion.",
            "company_name": "Tesla Inc."
        }
        
        quizzes = self.quiz_engine.select_quizzes_for_filing(filing_data)
        self.assertEqual(len(quizzes), 3)
        
        # Verify that Goodwill Impairment quiz was pulled and populated with TSLA values
        goodwill_quiz = next((q for q in quizzes if q["id"] == "goodwill_01"), None)
        self.assertIsNotNone(goodwill_quiz)
        self.assertIn("TSLA", goodwill_quiz["question"])
        self.assertIn("1.2 billion", goodwill_quiz["question"])
        
        # Verify explanation character limit constraint
        for q in quizzes:
            self.assertTrue(len(q["explanation"]) <= 150, "Explanation length exceeds 150 characters.")

if __name__ == "__main__":
    unittest.main()
