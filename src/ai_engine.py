import re
import json
import openai

BANNED_WORDS = ["매수", "매도", "무조건", "상승", "강력추천", "부자", "수익 보장", "손절"]

def format_krw(amount):
    amount = int(amount)
    if amount >= 10**12: # 조
        trillion = amount // 10**12
        billion_amount = amount % 10**12
        billion = billion_amount // 10**8
        if billion:
            return f"{trillion}조 {billion:,}억 원"
        return f"{trillion}조 원"
    elif amount >= 10**8: # 억
        billion = amount // 10**8
        return f"{billion:,}억 원"
    elif amount >= 10**4: # 만
        man = amount // 10**4
        return f"{man:,}만 원"
    return f"{amount:,}원"

def convert_usd_to_krw_in_text(text, exchange_rate=1300):
    """
    Scans the text for USD expressions like '$1.2 billion', '$500 million', or '$100M'
    and appends their KRW equivalents to prevent numeric misunderstanding.
    """
    # Pattern 1: $X.Y billion
    billion_pattern = r'\$\s*(?P<val>\d+(?:\.\d+)?)\s*(?:billion|B)\b'
    def billion_repl(match):
        val = float(match.group('val'))
        amount = val * 10**9 * exchange_rate
        krw_str = format_krw(amount)
        return f"{match.group(0)} (약 {krw_str} 상당)"

    # Pattern 2: $X.Y million
    million_pattern = r'\$\s*(?P<val>\d+(?:\.\d+)?)\s*(?:million|M)\b'
    def million_repl(match):
        val = float(match.group('val'))
        amount = val * 10**6 * exchange_rate
        krw_str = format_krw(amount)
        return f"{match.group(0)} (약 {krw_str} 상당)"

    text = re.sub(billion_pattern, billion_repl, text, flags=re.IGNORECASE)
    text = re.sub(million_pattern, million_repl, text, flags=re.IGNORECASE)
    return text

class AIGuardrailEngine:
    def __init__(self, api_key=None):
        self.api_key = api_key
        if api_key:
            openai.api_key = api_key

    def check_banned_words(self, text):
        """Returns list of detected banned words in the text."""
        detected = []
        for word in BANNED_WORDS:
            if word in text:
                detected.append(word)
        return detected

    def summarize_filing(self, filing_data):
        """
        F02 Engine: Calls LLM or mock fallback to generate a safe 3-line summary,
        traffic light signal, and converts USD values.
        """
        body = filing_data.get("body", "")
        ticker = filing_data.get("ticker", "").upper()
        form_type = filing_data.get("form_type", "")
        
        # If API key is not provided, use the high-quality Mock Generator
        if not self.api_key or self.api_key.strip() == "" or self.api_key.lower().startswith("mock"):
            return self.generate_mock_summary(ticker, form_type, body)

        # Build prompt constraints
        system_instruction = (
            "너는 주식 분석 초보자(주린이)를 위한 친절한 금융 서비스 어시스턴트이다. "
            "제공된 미국 SEC 영문 공시를 분석하여 다음 가이드라인을 엄격히 준수하며 한글 요약 및 분석을 출력하라:\n\n"
            "1. 반드시 초등학생도 이해할 수 있는 아주 쉬운 일상 비유를 포함하여 한글 '3줄 요약'을 작성하라. 각 줄은 1. 2. 3. 형식을 사용하라.\n"
            "2. 공시의 텍스트 뉘앙스를 분석하여 신호등 레이블(긍정적:🟢, 부정적:🔴, 중립:🟡) 중 하나를 반드시 선택하라.\n"
            "3. [중요 경고] 절대로 '매수', '매도', '무조건', '상승', '강력추천', '부자', '수익 보장', '손절' 등의 단정적이거나 투자를 유도하는 단어를 사용하지 마라. 중립적인 팩트만 제공해야 한다.\n"
            "4. 공시 내부의 주요 재무 수치와 사건을 파악하고 달러($) 단위를 표시하라. (예: $1.2 billion, $500 million)\n"
            "5. 답변 형식을 아래의 JSON 구조로만 응답하라. 다른 텍스트는 절대 포함하지 마라:\n"
            "{\n"
            "  \"signal\": \"🟢\" 또는 \"🔴\" 또는 \"🟡\",\n"
            "  \"summary\": [\n"
            "    \"비유를 섞은 첫 번째 줄 요약\",\n"
            "    \"두 번째 줄 요약\",\n"
            "    \"세 번째 줄 요약\"\n"
            "  ],\n"
            "  \"financial_numbers\": \"공시에서 추출된 핵심 수치 요약(예: 매출액 $25.5B, 당기순이익 $1.2B)\"\n"
            "}"
        )

        user_content = f"기업명: {filing_data.get('company_name')}\n공시유형: {form_type}\n공시원문 일부:\n{body}"

        # Call OpenAI Chat Completion
        try:
            client = openai.OpenAI(api_key=self.api_key)
            response = client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": system_instruction},
                    {"role": "user", "content": user_content}
                ],
                temperature=0.2,
                response_format={"type": "json_object"}
            )
            ai_output = response.choices[0].message.content
            parsed = json.loads(ai_output)
            
            # Post-Filtering: Regex Check
            full_summary_text = " ".join(parsed.get("summary", [])) + " " + parsed.get("financial_numbers", "")
            detected_banned = self.check_banned_words(full_summary_text)
            
            if detected_banned:
                # Retry 1: Corrective Prompt
                print(f"[Guardrail Warning] Banned words detected: {detected_banned}. Retrying LLM call...")
                response_retry = client.chat.completions.create(
                    model="gpt-4o",
                    messages=[
                        {"role": "system", "content": system_instruction},
                        {"role": "user", "content": user_content},
                        {"role": "assistant", "content": ai_output},
                        {"role": "user", "content": f"이전 답변에 법적 금지 단어 {detected_banned}가 포함되었습니다. 해당 단어를 절대 사용하지 말고, 이를 우회하여 중립적으로 다시 한 번 작성해주세요."}
                    ],
                    temperature=0.1,
                    response_format={"type": "json_object"}
                )
                ai_output_retry = response_retry.choices[0].message.content
                parsed = json.loads(ai_output_retry)
                
                # Check again
                full_summary_text_retry = " ".join(parsed.get("summary", [])) + " " + parsed.get("financial_numbers", "")
                still_detected = self.check_banned_words(full_summary_text_retry)
                if still_detected:
                    # Fallback to safe mode (raise Exception to trigger fallback UI)
                    raise ValueError(f"Compliance guardrail failed twice: Banned words {still_detected} persisted.")

            # Apply Currency Conversion to LLM outputs
            parsed["summary"] = [convert_usd_to_krw_in_text(line) for line in parsed.get("summary", [])]
            parsed["financial_numbers"] = convert_usd_to_krw_in_text(parsed.get("financial_numbers", ""))
            
            return {
                "signal": parsed.get("signal", "🟡"),
                "summary": parsed.get("summary", ["요약 요류 발생"]),
                "financial_numbers": parsed.get("financial_numbers", ""),
                "is_safe_mode": False
            }

        except Exception as e:
            print(f"[Error in AI Summary] {e}. Falling back to Safe Mode.")
            return self.get_safe_mode_output(filing_data)

    def get_safe_mode_output(self, filing_data):
        """Safe Mode Fallback: Outputs only raw link and disclaimer, no AI translation."""
        return {
            "signal": "🟡",
            "summary": [
                "⚠️ 컴플라이언스 안전 모드 작동: AI 요약 생성 과정에서 투자 권유 우려가 발견되어 안전 요약 제공이 차단되었습니다.",
                f"공시 공식 명칭: {filing_data.get('company_name')} {filing_data.get('form_type')} 공시",
                "아래 제공되는 SEC 공식 공시 원문 링크를 직접 참조하여 팩트 데이터를 직접 확인하시기 바랍니다."
            ],
            "financial_numbers": "공시 데이터 가독 변환 불가",
            "is_safe_mode": True,
            "url": filing_data.get("url")
        }

    def generate_mock_summary(self, ticker, form_type, body):
        """Mock AI output generator for local PoC testing and offline fallback."""
        mock_outputs = {
            "TSLA": {
                "signal": "🟢",
                "summary": [
                    "1. 테슬라가 이번에 자동차를 많이 팔아서 작년보다 매출이 20%나 올랐습니다.",
                    "2. 그동안 적자를 보며 고생하다가, 이번에 드디어 플러스를 기록하며 '흑자'로 돌아섰습니다.",
                    "3. 쉽게 말해 용돈을 쓰기만 하던 아이가 드디어 저금통에 돈을 모으기 시작한 셈이에요."
                ],
                "financial_numbers": "매출액: $25.5 billion (약 33조 1,500억 원 상당), 분기 당기순이익: $1.2 billion (약 1조 5,600억 원 상당)"
            },
            "BA": {
                "signal": "🔴",
                "summary": [
                    "1. 비행기를 만드는 보잉이 새로 만든 비행기에 결함이 생겨 대규모 소송을 당했습니다.",
                    "2. 비행기가 뜨지 못해 손해를 본 항공사들이 약 $500 million (약 6,500억 원 상당)에 달하는 배상금을 요구하고 있어요.",
                    "3. 맛집으로 소문난 식당의 음식에서 이물질이 나와 손님들에게 단체 고소를 당한 상황과 비슷합니다."
                ],
                "financial_numbers": "소송 청구액: $500 million (약 6,500억 원 상당)"
            },
            "ACORP": {
                "signal": "🟡",
                "summary": [
                    "1. 회사 장부상 가지고 있던 무형의 가치(영업권)가 쓸모없어졌다고 판단해 약 $1.2 billion (약 1조 5,600억 원 상당)의 손실 처리를 했습니다.",
                    "2. 직원들에게 보너스로 주식을 나눠주는 비용(주식기준보상)이 작년보다 45%나 크게 늘었습니다.",
                    "3. 맛있는 레시피(영업권)의 가치가 떨어져 상각하고, 직원 성과급을 회사 지분으로 대량 지급해 기존 주주들의 주식 가치가 희석될 수 있는 복잡한 상황입니다."
                ],
                "financial_numbers": "영업권 손상 차손: $1.2 billion (약 1조 5,600억 원 상당), 주식보상 증가율: 45%"
            },
            "AAPL": {
                "signal": "🟡",
                "summary": [
                    "1. 애플이 이번 분기 매출 $90.8 billion (약 118조 원 상당)을 발표했는데, 이는 작년 대비 4% 살짝 줄어든 수치입니다.",
                    "2. 하지만 1주당 벌어들인 이익은 작년과 똑같이 잘 유지했고, 분기 배당금도 주당 $0.25 (약 325원 상당)씩 나누어 주기로 했습니다.",
                    "3. 마트 매출이 살짝 줄었지만, 효율적으로 살림을 잘해서 번 돈은 똑같고 용돈(배당)도 그대로 주는 셈이에요."
                ],
                "financial_numbers": "분기 매출: $90.8 billion (약 118조 원 상당), 분기 당기순이익: $23.64 billion (약 30조 7,320억 원 상당)"
            }
        }

        if ticker in mock_outputs:
            res = mock_outputs[ticker]
            # Convert any dollar values in case of updates
            summary_conv = [convert_usd_to_krw_in_text(line) for line in res["summary"]]
            financials_conv = convert_usd_to_krw_in_text(res["financial_numbers"])
            return {
                "signal": res["signal"],
                "summary": summary_conv,
                "financial_numbers": financials_conv,
                "is_safe_mode": False
            }
        
        # Generic Mock for unspecified tickers
        # Parse numbers from body to make it dynamic
        dollars = re.findall(r'\$\s*\d+(?:\.\d+)?\s*(?:billion|million|B|M)?', body, re.IGNORECASE)
        dollar_summary = ", ".join(dollars[:3]) if dollars else "$100 million (약 1,300억 원 상당)"
        
        # Make a generic neutral summary
        generic = {
            "signal": "🟡",
            "summary": [
                f"1. {ticker}의 이번 {form_type} 공시 내용입니다. 영문 공시 원문이 정성적으로 수집되었습니다.",
                "2. 기업의 주요 사업 지표와 변동 사항이 보고되었으며, 상세 재무 수치들이 기록되어 있습니다.",
                "3. 자세한 분석을 위해서는 추가적인 전문 감사 보고서가 연계될 수 있습니다."
            ],
            "financial_numbers": f"감지된 재무 수치: {dollar_summary}"
        }
        generic["summary"] = [convert_usd_to_krw_in_text(line) for line in generic["summary"]]
        generic["financial_numbers"] = convert_usd_to_krw_in_text(generic["financial_numbers"])
        return {
            "signal": generic["signal"],
            "summary": generic["summary"],
            "financial_numbers": generic["financial_numbers"],
            "is_safe_mode": False
        }
