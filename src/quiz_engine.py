import os
import json
import random
import re

class HybridQuizEngine:
    def __init__(self, item_bank_path="data/concept_quizzes.json"):
        self.item_bank_path = item_bank_path
        self._item_bank = {}
        self.load_item_bank()

    def load_item_bank(self):
        """Load pre-baked concept quizzes from JSON."""
        if not os.path.exists(self.item_bank_path):
            # Safe default fallback structure if JSON file is missing
            self._item_bank = {
                "general": [
                    {
                        "id": "gen_01",
                        "question": "SEC 공시 서류 중 '10-K'는 무엇을 의미하나요?",
                        "options": ["분기 실적 보고서", "연례 결산 보고서", "주요 수시 공시"],
                        "answer": "연례 결산 보고서",
                        "explanation": "10-K는 미국 상장 기업이 매 회계연도 종료 후 제출하는 정기 연례 보고서(결산 서류)입니다."
                    }
                ]
            }
            return
        
        try:
            with open(self.item_bank_path, "r", encoding="utf-8") as f:
                self._item_bank = json.load(f)
        except Exception as e:
            print(f"[Error] Failed to load concept quizzes JSON: {e}")
            self._item_bank = {}

    def select_quizzes_for_filing(self, filing_data):
        """
        F04 Hybrid Pipeline: Analyzes the filing content, detects themes,
        selects matching concept quizzes, and binds actual numbers from the filing.
        Returns a list of 3 quiz objects.
        """
        body_lower = filing_data.get("body", "").lower()
        ticker = filing_data.get("ticker", "").upper()
        form_type = filing_data.get("form_type", "")
        
        selected_templates = []
        
        # 1. Theme Detection
        # Theme A: Goodwill Impairment
        if "goodwill" in body_lower or "impairment" in body_lower or "영업권" in body_lower:
            goodwill_quizzes = self._item_bank.get("goodwill_impairment", [])
            if goodwill_quizzes:
                selected_templates.append(goodwill_quizzes[0])

        # Theme B: Stock-Based Compensation
        if "sbc" in body_lower or "stock-based" in body_lower or "stock compensation" in body_lower or "주식보상" in body_lower:
            sbc_quizzes = self._item_bank.get("stock_based_compensation", [])
            if sbc_quizzes:
                selected_templates.append(sbc_quizzes[0])

        # Theme C: Legal dispute / Lawsuit
        if "lawsuit" in body_lower or "sued" in body_lower or "damages" in body_lower or "소송" in body_lower:
            legal_quizzes = self._item_bank.get("legal_dispute", [])
            if legal_quizzes:
                selected_templates.append(legal_quizzes[0])

        # 2. Fill the rest with general finance knowledge quizzes
        general_quizzes = self._item_bank.get("general", [])
        combined_pool = list(general_quizzes)
        
        # Ensure we have at least 3 questions by pulling from general pool
        while len(selected_templates) < 3 and combined_pool:
            candidate = random.choice(combined_pool)
            if candidate not in selected_templates:
                selected_templates.append(candidate)
            else:
                combined_pool.remove(candidate)

        # 3. Hybrid Assembly: Bind actual numbers to make questions context-specific
        quizzes = []
        for temp in selected_templates:
            # Deep copy template values
            question_text = temp["question"]
            explanation_text = temp["explanation"]
            
            # Dynamic number extraction
            dollars = re.findall(r'\$\s*\d+(?:\.\d+)?\s*(?:billion|million|B|M)?', filing_data.get("body", ""), re.IGNORECASE)
            
            # Bind ticker and specific values if possible
            if temp["id"] == "goodwill_01" and dollars:
                # e.g., Acorp's goodwill impairment was $1.2B
                impairment_val = dollars[0]
                question_text = f"[{ticker} 공시 연계] {ticker}가 이번 공시에서 발표한 영업권 손상({impairment_val})이 발생했을 때, 이것이 의미하는 바는 무엇일까요?"
                explanation_text = f"영업권 손상({impairment_val})은 인수합병 때 지급한 웃돈(권리금)의 가치가 시장 하락 등으로 깎였음을 장부에 손실로 올린 것입니다."
            
            elif temp["id"] == "legal_01" and dollars:
                # e.g., Boeing lawsuit damages of $500M
                damages_val = dollars[0]
                question_text = f"[{ticker} 공시 연계] {ticker}가 직면한 소송 청구액 {damages_val}처럼, 대규모 집단소송이 발생했을 때 가장 직접적인 우려는 무엇인가요?"
            
            elif temp["id"] == "sbc_01" and ticker:
                question_text = f"[{ticker} 공시 연계] 임직원에게 지급하는 주식보상(SBC) 비용이 증가할 때 {ticker}의 기존 주주들이 걱정하는 부분은 무엇일까요?"

            # Apply character limit constraint to explanations (150 chars max for mobile layout)
            if len(explanation_text) > 150:
                explanation_text = explanation_text[:147] + "..."

            quizzes.append({
                "id": temp["id"],
                "question": question_text,
                "options": temp["options"],
                "answer": temp["answer"],
                "explanation": explanation_text
            })

        return quizzes[:3]
