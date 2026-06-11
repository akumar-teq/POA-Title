"""
Quick test for Week 5 Claude AI integration.
Usage:
    cd Backend
    python test_claude.py
"""
import sys
import os
import json

# Load .env before importing app modules
from dotenv import load_dotenv
load_dotenv()

from app.services.claude_analyzer import analyze_lien_document

# Sample OCR text — simulates PyMuPDF output from a real deed of trust
SAMPLE_OCR = """
DEED OF TRUST

Date: March 15, 2024
County: Travis County, State of Texas
Instrument No: 2024-0045231

GRANTOR: MICHAEL JAMES HENDERSON AND SARAH ANN HENDERSON,
husband and wife, 4821 Sunset Ridge Drive, Austin, Texas 78745

TRUSTEE: FIRST AMERICAN TITLE COMPANY OF TEXAS, a Texas corporation

BENEFICIARY/LENDER: WELLS FARGO BANK, N.A., a national banking association,
P.O. Box 10335, Des Moines, Iowa 50306

LOAN AMOUNT: THREE HUNDRED TWENTY FIVE THOUSAND AND NO/100 DOLLARS ($325,000.00)

NOTE DATE: March 15, 2024
MATURITY DATE: April 1, 2054

LEGAL DESCRIPTION:
Lot 12, Block 4, of SUNSET HILLS, SECTION THREE, a subdivision in Travis County,
Texas, according to the map or plat thereof recorded in Volume 98, Pages 14-15,
of the Plat Records of Travis County, Texas.

PURPOSE: The proceeds of this loan are being used to purchase the above-described
property. This instrument secures a purchase money lien.

THIS DEED OF TRUST is given to secure repayment of the Note and is a
PURCHASE MONEY MORTGAGE pursuant to Section 50(a)(1) of Article XVI,
Texas Constitution.
"""


def main():
    print("─" * 60)
    print("POA Title — Claude AI Lien Analyzer Test")
    print("─" * 60)

    api_key = os.getenv("ANTHROPIC_API_KEY", "")
    if not api_key or api_key == "sk-ant-api03-your-key-here":
        print("\n[ERROR] Set a real ANTHROPIC_API_KEY in Backend/.env before running this test.")
        sys.exit(1)

    print(f"Model : {os.getenv('CLAUDE_MODEL', 'claude-opus-4-8')}")
    print(f"Text  : {len(SAMPLE_OCR):,} chars\n")

    try:
        result = analyze_lien_document(
            ocr_text=SAMPLE_OCR,
            county="Travis",
            document_type="Deed of Trust",
        )
    except Exception as e:
        print(f"[ERROR] {e}")
        sys.exit(1)

    usage = result.pop("_usage", {})
    print("Extracted Fields:")
    print(json.dumps(result, indent=2))
    print()
    print(f"Tokens used — input: {usage.get('input_tokens')} | output: {usage.get('output_tokens')}")
    cost_usd = (usage.get('input_tokens', 0) / 1_000_000 * 5) + (usage.get('output_tokens', 0) / 1_000_000 * 25)
    print(f"Estimated cost: ${cost_usd:.4f}")


if __name__ == "__main__":
    main()
