import os
import re
import csv
import json
import requests

SEC_TICKERS_URL = "https://data.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
SEC_ARCHIVE_URL = "https://data.sec.gov/Archives/edgar/data/{cik}/{accession_no_dashes}/{primary_doc}"

# SEC requires a user-agent containing company and email
HEADERS = {
    "User-Agent": "SEC_Research_Bot/1.0 (contact@sec_research.com)"
}

def clean_html(html_content):
    """Strip HTML tags and clean whitespace for text extraction."""
    # Remove script and style sections
    clean_text = re.sub(r'<(script|style).*?>.*?</\1>', '', html_content, flags=re.DOTALL | re.IGNORECASE)
    # Remove html tags
    clean_text = re.sub(r'<.*?>', ' ', clean_text)
    # Replace HTML entities
    clean_text = html_content_entities_replace(clean_text)
    # Collapse multiple whitespaces/newlines
    clean_text = re.sub(r'\s+', ' ', clean_text)
    return clean_text.strip()

def html_content_entities_replace(text):
    entities = {
        "&nbsp;": " ", "&amp;": "&", "&lt;": "<", "&gt;": ">",
        "&quot;": "\"", "&apos;": "'", "&#160;": " ", "&#8212;": "—"
    }
    for entity, replacement in entities.items():
        text = text.replace(entity, replacement)
    return text

class SECFilingClient:
    def __init__(self, fallback_csv_path="data/sample_filings.csv"):
        self.fallback_csv_path = fallback_csv_path
        self._ticker_map = {}

    def fetch_ticker_map(self):
        """Fetch ticker-to-CIK mapping from SEC."""
        if self._ticker_map:
            return self._ticker_map
        
        try:
            response = requests.get(SEC_TICKERS_URL, headers=HEADERS, timeout=5)
            if response.status_code == 200:
                data = response.json()
                for key, item in data.items():
                    ticker = item["ticker"].upper()
                    self._ticker_map[ticker] = {
                        "cik": int(item["cik_str"]),
                        "company_name": item["title"]
                    }
                return self._ticker_map
        except Exception as e:
            print(f"[Warning] Failed to fetch ticker map from SEC: {e}")
        
        # Fallback local tiny map for common tickers if SEC is down
        self._ticker_map = {
            "AAPL": {"cik": 320193, "company_name": "Apple Inc."},
            "TSLA": {"cik": 1318605, "company_name": "Tesla Inc."},
            "BA": {"cik": 12927, "company_name": "The Boeing Company"},
            "ACORP": {"cik": 999999, "company_name": "Acorp"}
        }
        return self._ticker_map

    def get_cik_for_ticker(self, ticker):
        ticker = ticker.strip().upper()
        ticker_map = self.fetch_ticker_map()
        if ticker in ticker_map:
            return ticker_map[ticker]["cik"]
        return None

    def fetch_latest_filing(self, ticker):
        """F01 Pipeline: Fetch the latest 8-K, 10-Q, or 10-K for a ticker."""
        ticker = ticker.strip().upper()
        
        # Step 1: Resolve CIK
        cik = self.get_cik_for_ticker(ticker)
        if not cik:
            # Try fallback directly
            return self.load_fallback_filing(ticker, f"Ticker {ticker} not found in CIK map.")

        # Step 2: Fetch recent submissions from SEC
        try:
            submissions_url = SEC_SUBMISSIONS_URL.format(cik=cik)
            response = requests.get(submissions_url, headers=HEADERS, timeout=8)
            if response.status_code != 200:
                return self.load_fallback_filing(ticker, f"SEC Submissions API returned status {response.status_code}")
            
            sub_data = response.json()
            recent_filings = sub_data.get("filings", {}).get("recent", {})
            
            if not recent_filings:
                return self.load_fallback_filing(ticker, "No recent filings structure found in SEC response.")
            
            # Step 3: Find the latest 8-K, 10-Q, or 10-K
            forms = recent_filings.get("form", [])
            accession_numbers = recent_filings.get("accessionNumber", [])
            filing_dates = recent_filings.get("filingDate", [])
            report_dates = recent_filings.get("reportDate", [])
            primary_documents = recent_filings.get("primaryDocument", [])
            
            target_index = -1
            for i, form in enumerate(forms):
                if form in ["8-K", "10-Q", "10-K"]:
                    target_index = i
                    break
            
            if target_index == -1:
                return self.load_fallback_filing(ticker, "No 8-K, 10-Q, or 10-K filings found for this company.")

            # Step 4: Extract info and fetch filing text
            form_type = forms[target_index]
            accession_no = accession_numbers[target_index]
            accession_no_dashes = accession_no.replace("-", "")
            primary_doc = primary_documents[target_index]
            filing_date = filing_dates[target_index]
            period_of_report = report_dates[target_index]
            
            doc_url = SEC_ARCHIVE_URL.format(
                cik=cik, accession_no_dashes=accession_no_dashes, primary_doc=primary_doc
            )
            
            doc_response = requests.get(doc_url, headers=HEADERS, timeout=10)
            if doc_response.status_code != 200:
                return self.load_fallback_filing(ticker, f"Failed to download filing document from SEC (status {doc_response.status_code}).")

            # Parse and clean the document body
            raw_content = doc_response.text
            cleaned_body = clean_html(raw_content)
            
            # Truncate to first 12,000 characters to protect token count
            truncated_body = cleaned_body[:12000]
            
            filing_data = {
                "ticker": ticker,
                "company_name": sub_data.get("name", ticker),
                "form_type": form_type,
                "filing_date": filing_date,
                "period_of_report": period_of_report,
                "body": truncated_body,
                "url": doc_url,
                "is_fallback": False
            }
            
            # Validate output
            self.validate_filing(filing_data)
            return filing_data

        except Exception as e:
            return self.load_fallback_filing(ticker, f"Exception during SEC fetch: {str(e)}")

    def validate_filing(self, filing):
        """Ensure all required fields are present."""
        required = ["ticker", "company_name", "form_type", "filing_date", "period_of_report", "body"]
        for r in required:
            if not filing.get(r):
                raise ValueError(f"Filing validation error: Missing field '{r}'")
        return True

    def load_fallback_filing(self, ticker, reason):
        """F01 Fallback: Load pre-stored filing data if SEC API fails."""
        print(f"[Fallback Active] Loading local CSV for {ticker}. Reason: {reason}")
        if not os.path.exists(self.fallback_csv_path):
            raise FileNotFoundError(f"Fallback CSV file not found at {self.fallback_csv_path}")
        
        with open(self.fallback_csv_path, mode='r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row["ticker"].upper() == ticker.upper():
                    filing_data = {
                        "ticker": row["ticker"].upper(),
                        "company_name": row["company_name"],
                        "form_type": row["form_type"],
                        "filing_date": row["filing_date"],
                        "period_of_report": row["period_of_report"],
                        "body": row["body"][:12000],
                        "url": f"https://www.sec.gov/edgar/searchedgar/companysearch?ticker={ticker}",
                        "is_fallback": True,
                        "fallback_reason": reason
                    }
                    self.validate_filing(filing_data)
                    return filing_data
        
        # If no match for ticker, raise exception (handled by caller as "존재하지 않는 티커입니다")
        raise ValueError(f"존재하지 않는 티커입니다. (입력: {ticker})")
