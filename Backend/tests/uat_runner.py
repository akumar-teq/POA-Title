"""
UAT Runner — submits N test cases to the live API and tracks results.
Designed for 100-case UAT as specified in Week 8.

Usage:
    cd Backend
    source venv/bin/activate
    python tests/uat_runner.py --count 10 --api-url http://localhost:8000 --api-key test-api-key-12345
    python tests/uat_runner.py --count 100 --delay 2.0   # full UAT run
"""
import argparse
import json
import time
import random
from datetime import datetime

import httpx

# ── Sample data pool ──────────────────────────────────────────────────────────

COUNTIES = [
    "Travis", "Bexar", "Harris", "Dallas", "Collin",
    "Tarrant", "Williamson", "Hays", "Comal", "Nueces",
    "Webb", "Kendall", "Guadalupe", "Ellis", "Medina",
]

FIRST_NAMES = ["James", "Maria", "Robert", "Jennifer", "Michael", "Patricia",
               "Carlos", "Linda", "David", "Barbara", "Ana", "William"]
LAST_NAMES  = ["Smith", "Garcia", "Johnson", "Martinez", "Brown", "Davis",
               "Rodriguez", "Wilson", "Anderson", "Taylor", "Hernandez", "Moore"]
STREETS     = ["Main St", "Oak Ave", "Elm Blvd", "Cedar Rd", "Maple Dr",
               "Pecan St", "Brazos Blvd", "River Rd", "Hill Country Dr"]


def _random_case(index: int) -> dict:
    first  = random.choice(FIRST_NAMES)
    last   = random.choice(LAST_NAMES)
    county = random.choice(COUNTIES)
    street = random.choice(STREETS)
    num    = random.randint(100, 9999)
    zip_   = random.randint(70000, 79999)
    return {
        "matter_id":        f"UAT-{index:04d}-{datetime.now().strftime('%m%d')}",
        "account_id":       f"ACC-UAT-{index:04d}",
        "file_number":      f"FN-UAT-{index:04d}",
        "homeowner_name":   f"{first} {last}",
        "property_address": f"{num} {street}, {county} TX {zip_}",
        "county":           county,
        "firm_id":          "FIRM-001",
        "responsible_user_email": "",  # leave blank to skip email
    }


def run_uat(count: int, api_url: str, api_key: str, delay: float) -> None:
    headers = {"x-api-key": api_key, "Content-Type": "application/json"}
    base    = api_url.rstrip("/")

    results = {"submitted": 0, "accepted": 0, "rejected": 0, "errors": []}
    start   = time.time()

    print(f"\n{'='*60}")
    print(f"  POA Title UAT Runner — {count} cases")
    print(f"  API: {base}")
    print(f"{'='*60}\n")

    for i in range(1, count + 1):
        payload = _random_case(i)
        try:
            res = httpx.post(
                f"{base}/api/v1/webhook/search",
                json=payload,
                headers=headers,
                timeout=15,
            )
            results["submitted"] += 1
            if res.status_code == 202:
                results["accepted"] += 1
                ref = res.json().get("data", {}).get("reference_id", "?")
                print(f"  [{i:03d}/{count}] ✓  {payload['matter_id']} → {ref} ({payload['county']})")
            else:
                results["rejected"] += 1
                results["errors"].append({"index": i, "status": res.status_code, "body": res.text[:120]})
                print(f"  [{i:03d}/{count}] ✗  {payload['matter_id']} → HTTP {res.status_code}")
        except Exception as e:
            results["errors"].append({"index": i, "error": str(e)})
            print(f"  [{i:03d}/{count}] ✗  {payload['matter_id']} → {e}")

        if i < count and delay > 0:
            time.sleep(delay)

    elapsed = time.time() - start

    print(f"\n{'='*60}")
    print(f"  Results")
    print(f"{'='*60}")
    print(f"  Submitted : {results['submitted']}")
    print(f"  Accepted  : {results['accepted']}")
    print(f"  Rejected  : {results['rejected']}")
    print(f"  Errors    : {len(results['errors'])}")
    print(f"  Duration  : {elapsed:.1f}s  ({elapsed/count:.2f}s per case)")
    if results["errors"]:
        print(f"\n  First 3 errors:")
        for e in results["errors"][:3]:
            print(f"    {json.dumps(e)}")
    print()

    # Write results to file
    out = f"uat_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(out, "w") as f:
        json.dump({"summary": results, "elapsed_s": elapsed}, f, indent=2)
    print(f"  Results saved → {out}\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="POA Title UAT Runner")
    parser.add_argument("--count",   type=int,   default=10,                        help="Number of test cases (default 10)")
    parser.add_argument("--api-url", type=str,   default="http://localhost:8000",   help="Backend API URL")
    parser.add_argument("--api-key", type=str,   default="test-api-key-12345",      help="Tenant API key")
    parser.add_argument("--delay",   type=float, default=0.5,                       help="Seconds between submissions (default 0.5)")
    args = parser.parse_args()
    run_uat(args.count, args.api_url, args.api_key, args.delay)
