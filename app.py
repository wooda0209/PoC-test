import streamlit as st
import os
import traceback
from src.api_client import SECFilingClient
from src.ai_engine import AIGuardrailEngine
from src.quiz_engine import HybridQuizEngine

st.set_page_config(
    page_title="주린이 미국 공시 요약 & 금융 퀴즈",
    page_icon="📈",
    layout="centered"
)

# Premium Custom CSS
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;700&family=IBM+Plex+Mono:wght@300;400;600&display=swap');

html, body, [class*="css"] {
    font-family: 'Outfit', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
}

/* Gradient mesh banner at the top */
.gradient-mesh {
    height: 8px;
    background: linear-gradient(90deg, #f5e9d4 0%, #f96bee 25%, #533afd 50%, #ea2261 75%, #9b6829 100%);
    border-radius: 4px;
    margin-bottom: 25px;
    width: 100%;
}

/* Ruby red disclaimer block */
.disclaimer-top {
    background-color: rgba(234, 34, 97, 0.12);
    border-left: 5px solid #ea2261;
    padding: 15px;
    border-radius: 8px;
    font-weight: 300;
    color: #ea2261;
    font-size: 14px;
    line-height: 1.5;
    margin-bottom: 25px;
    text-align: center;
    letter-spacing: -0.01em;
}

.disclaimer-bottom {
    background-color: rgba(234, 34, 97, 0.12);
    border-left: 5px solid #ea2261;
    padding: 15px;
    border-radius: 8px;
    font-weight: 300;
    color: #ea2261;
    font-size: 14px;
    line-height: 1.5;
    margin-top: 40px;
    text-align: center;
    letter-spacing: -0.01em;
}

/* Watermark overlay */
.watermark-overlay {
    position: fixed;
    bottom: 15px;
    right: 15px;
    opacity: 0.18;
    font-size: 13px;
    font-weight: 400;
    color: #ea2261;
    pointer-events: none;
    z-index: 9999;
}

/* Glassmorphic card styling matching Stripe dashboard shell */
.glass-card {
    background: rgba(28, 30, 84, 0.4);
    border-radius: 8px;
    border: 1px solid rgba(168, 195, 222, 0.15);
    padding: 24px;
    margin-top: 15px;
    margin-bottom: 20px;
}

/* Tabular figures for financial numbers */
.tabular-numbers {
    font-family: 'IBM Plex Mono', monospace !important;
    font-variant-numeric: tabular-nums !important;
    font-size: 14px !important;
    line-height: 1.6 !important;
    color: #f6f9fc !important;
}

/* Glowing traffic light labels */
.traffic-badge-green {
    background: linear-gradient(135deg, #2ecc71 0%, #27ae60 100%);
    box-shadow: 0 0 12px rgba(46, 204, 113, 0.3);
    color: white;
    padding: 6px 14px;
    border-radius: 9999px;
    font-weight: 400;
    display: inline-block;
    font-size: 13.5px;
}

.traffic-badge-red {
    background: linear-gradient(135deg, #ea2261 0%, #c0392b 100%);
    box-shadow: 0 0 12px rgba(234, 34, 97, 0.3);
    color: white;
    padding: 6px 14px;
    border-radius: 9999px;
    font-weight: 400;
    display: inline-block;
    font-size: 13.5px;
}

.traffic-badge-yellow {
    background: linear-gradient(135deg, #f1c40f 0%, #f39c12 100%);
    box-shadow: 0 0 12px rgba(241, 196, 15, 0.3);
    color: black;
    padding: 6px 14px;
    border-radius: 9999px;
    font-weight: 400;
    display: inline-block;
    font-size: 13.5px;
}

.text-subtle {
    color: #61718a;
    font-size: 13px;
}

.quiz-explanation {
    background-color: rgba(83, 58, 253, 0.08);
    border-left: 4px solid #533afd;
    padding: 12px;
    border-radius: 6px;
    font-size: 13.5px;
    margin-top: 8px;
    color: #f6f9fc;
}

/* Custom Streamlit component overrides */
div.stButton > button {
    background: #533afd !important;
    color: #ffffff !important;
    border-radius: 9999px !important;
    border: none !important;
    padding: 8px 24px !important;
    font-size: 15px !important;
    font-weight: 400 !important;
    transition: all 0.2s ease-in-out !important;
}

div.stButton > button:hover {
    background: #665efd !important;
    box-shadow: 0 4px 15px rgba(83, 58, 253, 0.4) !important;
}

div.stButton > button:active {
    background: #2e2b8c !important;
}

h1, h2, h3, h4 {
    font-weight: 300 !important;
    letter-spacing: -0.02em !important;
}
</style>
<div class="gradient-mesh"></div>
<div class="watermark-overlay">⚠️ 본 정보는 참고용이며 투자 권유가 아닙니다</div>""", unsafe_allow_html=True)

# 1. Initialize Session State
if "disclaimer_accepted" not in st.session_state:
    st.session_state.disclaimer_accepted = False
if "filing_data" not in st.session_state:
    st.session_state.filing_data = None
if "summary_result" not in st.session_state:
    st.session_state.summary_result = None
if "quizzes" not in st.session_state:
    st.session_state.quizzes = []
if "quiz_submitted" not in st.session_state:
    st.session_state.quiz_submitted = False

# F03: First-time Visit Disclaimer Modal/Consent Screen
if not st.session_state.disclaimer_accepted:
    st.markdown("<h2 style='text-align: center; margin-top: 30px;'>🚨 서비스 이용 동의 안내</h2>", unsafe_allow_html=True)
    st.markdown("""
    <div style='background-color: rgba(220, 53, 69, 0.1); border-left: 5px solid #dc3545; padding: 22px; border-radius: 10px; margin-top: 20px; margin-bottom: 25px;'>
        <h4 style='color: #ff4d4d; margin-top:0;'>[금융 소비자 안전을 위한 법적 면책 조항]</h4>
        <p style='font-size: 14px; line-height: 1.7; color: #f0f0f0;'>
            본 서비스는 인공지능(AI) 요약 및 감성 분석 기술을 활용하여 미국 SEC 공시 원문을 한글로 번역 및 가공하여 제공합니다.<br><br>
            <strong>제공되는 정보는 단순 참고용일 뿐이며, 특정 주식 종목의 매수, 매도, 강력추천 또는 수익을 보장하는 투자 권유가 아닙니다.</strong><br>
            모든 투자 결과에 대한 법적 책임과 의사 결정은 투자자 본인에게 귀속됩니다.
        </p>
    </div>
    """, unsafe_allow_html=True)
    
    agree = st.checkbox("위 면책조항 내용을 명확히 확인하였으며, 이에 동의합니다.")
    
    if st.button("서비스 활성화 및 시작하기", disabled=not agree):
        st.session_state.disclaimer_accepted = True
        st.rerun()
    st.stop()

# F03: Permanent Disclaimer at the top
st.markdown("""
<div class="disclaimer-top">
    🚨 [면책 조항] 본 서비스는 데이터 기반 요약 및 참고 정보일 뿐, 투자 권유나 추천이 아닙니다. 최종 투자 책임은 투자자 본인에게 있습니다.
</div>
""", unsafe_allow_html=True)

st.title("📈 주린이 미국 공시 요약 & 금융 퀴즈")
st.markdown("미국 기업의 어려운 영문 SEC 공시를 한글 비유 요약으로 이해하고, 미니 퀴즈로 핵심 지식을 마스터해보세요!")

# Sidebar search controls
st.sidebar.header("🔍 검색 및 설정")
openai_api_key = st.sidebar.text_input("OpenAI API Key (선택)", type="password", placeholder="입력하지 않으면 Mock 데이터 작동")
ticker_input = st.sidebar.text_input("티커(Ticker) 입력", value="TSLA", max_chars=10, help="예: TSLA, AAPL, BA, ACORP").strip().upper()
form_type_input = st.sidebar.selectbox("공시 유형", ["8-K (수시 공시/실적)", "10-Q (분기 보고서)", "10-K (연례 보고서)"])

if st.sidebar.button("공시 데이터 가져오기"):
    if not ticker_input:
        st.sidebar.error("티커를 입력해주세요.")
    else:
        with st.spinner("SEC EDGAR 데이터 수집 중..."):
            try:
                # F01: SEC Filing Client Call
                client = SECFilingClient()
                filing = client.fetch_latest_filing(ticker_input)
                
                st.session_state.filing_data = filing
                st.session_state.quiz_submitted = False
                st.session_state.quizzes = []
                
                # F02: AI Summary Generation
                ai_engine = AIGuardrailEngine(api_key=openai_api_key)
                summary = ai_engine.summarize_filing(filing)
                st.session_state.summary_result = summary
                
                # F04: Hybrid Quiz Selection
                quiz_engine = HybridQuizEngine()
                quizzes = quiz_engine.select_quizzes_for_filing(filing)
                st.session_state.quizzes = quizzes

            except Exception as e:
                st.error(f"오류 발생: {str(e)}")
                st.session_state.filing_data = None
                st.session_state.summary_result = None
                st.session_state.quizzes = []

# Main UI rendering if data is loaded
if st.session_state.filing_data and st.session_state.summary_result:
    filing = st.session_state.filing_data
    summary = st.session_state.summary_result
    
    st.header(f"🏢 {filing['company_name']} ({filing['ticker']})")
    
    # Filing Metadata Card
    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown(f"<span class='text-subtle'>공시 구분:</span> **{filing['form_type']}**", unsafe_allow_html=True)
    with col2:
        st.markdown(f"<span class='text-subtle'>공시 발행일:</span> **{filing['filing_date']}**", unsafe_allow_html=True)
    with col3:
        st.markdown(f"<span class='text-subtle'>보고 대상 기간:</span> **{filing['period_of_report']}**", unsafe_allow_html=True)

    st.markdown(f"<span class='text-subtle'>SEC 공식 링크:</span> [EDGAR Filing Link]({filing['url']})", unsafe_allow_html=True)
    
    if filing.get("is_fallback"):
        st.warning(f"⚠️ SEC API 통신 제한으로 로컬 샘플 데이터셋에서 정보를 로드했습니다. ({filing.get('fallback_reason')})")

    # F02: Traffic Light Indicator Badge
    sig = summary["signal"]
    badge_html = ""
    if "🟢" in sig or "긍정" in sig or "호재" in sig:
        badge_html = "<div class='traffic-badge-green'>🟢 긍정적 텍스트 뉘앙스 감지</div>"
    elif "🔴" in sig or "부정" in sig or "악재" in sig:
        badge_html = "<div class='traffic-badge-red'>🔴 부정적 텍스트 뉘앙스 감지</div>"
    else:
        badge_html = "<div class='traffic-badge-yellow'>🟡 중립 / 주의 뉘앙스 감지</div>"
    
    st.markdown("<h3 style='margin-bottom: 5px;'>🚦 공시 감성 신호등</h3>", unsafe_allow_html=True)
    st.markdown(badge_html, unsafe_allow_html=True)
    
    # 3-Line Summary Card
    st.markdown("<h3>📝 주린이 맞춤형 3줄 비유 요약</h3>", unsafe_allow_html=True)
    st.markdown("<div class='glass-card'>", unsafe_allow_html=True)
    for line in summary["summary"]:
        st.write(line)
    st.markdown("</div>", unsafe_allow_html=True)

    # Converted Financial Figures Card (F02 unit conversion KRW)
    st.markdown("<h3>💵 오역 방지 수치 변환 정보 (원화 환산)</h3>", unsafe_allow_html=True)
    st.markdown(f"<div class='glass-card tabular-numbers'>📊 {summary['financial_numbers']}</div>", unsafe_allow_html=True)

    # F04: Interactive Gamified Quiz Section
    if st.session_state.quizzes:
        st.markdown("<hr>", unsafe_allow_html=True)
        st.header("🧠 금융 문해력 미니 퀴즈 챌린지")
        st.markdown("방금 읽은 공시 정보와 용어 비유를 바탕으로 학습 퀴즈를 풀어보세요!")
        
        user_selections = {}
        for idx, q in enumerate(st.session_state.quizzes):
            st.markdown(f"**Q{idx+1}. {q['question']}**")
            # st.radio demands a unique key
            choice = st.radio(
                "보기를 선택하세요:", 
                options=q["options"], 
                key=f"q_{q['id']}_{idx}", 
                index=0
            )
            user_selections[idx] = choice
        
        # Submit button
        if not st.session_state.quiz_submitted:
            if st.button("정답 확인 및 제출"):
                st.session_state.quiz_submitted = True
                st.rerun()
        
        # Display quiz results and feedback explanations
        if st.session_state.quiz_submitted:
            score = 0
            st.markdown("### 📋 퀴즈 채점 결과 및 비유 해설")
            for idx, q in enumerate(st.session_state.quizzes):
                selected = user_selections[idx]
                is_correct = (selected == q["answer"])
                if is_correct:
                    score += 1
                    st.success(f"**Q{idx+1}: 🟢 정답입니다!** (선택: {selected})")
                else:
                    st.error(f"**Q{idx+1}: 🔴 오답입니다!** (선택: {selected} / 정답: {q['answer']})")
                
                # Show super simple analogy explanation (under 150 chars)
                st.markdown(f"<div class='quiz-explanation'>💡 <strong>초등학생 수준 비유 해설:</strong> {q['explanation']}</div>", unsafe_allow_html=True)
            
            st.metric(label="최종 점수", value=f"{score} / {len(st.session_state.quizzes)}")
            
            if st.button("퀴즈 다시 풀기"):
                st.session_state.quiz_submitted = False
                st.rerun()

else:
    # Initial state (empty)
    st.info("👈 왼쪽 사이드바에서 티커를 입력하고 '공시 데이터 가져오기' 버튼을 클릭해주세요.")

# F03: Permanent Disclaimer at the bottom
st.markdown("""
<div class="disclaimer-bottom">
    🚨 [면책 조항] 본 정보는 미국 SEC 공시 원문을 바탕으로 자동화된 요약 엔진이 번역한 자료로, 투자 권유나 추천이 아닙니다. 투자 판단의 최종적인 책임은 투자자 본인에게 있습니다.
</div>
""", unsafe_allow_html=True)
