#!/usr/bin/env python3
"""Test runner for `extract_transfer_entities` without importing heavy libs.

Extracts the full NER helper block from intent.py (everything from the
Indian number system constants through `extract_transfer_entities`) and
executes it in an isolated namespace — no numpy/sklearn needed.
"""
import os
import re
from typing import Optional

HERE = os.path.dirname(__file__)
INTENT_PATH = os.path.join(HERE, "..", "VBank-V2", "services", "banking", "app", "core", "intent.py")


def load_extract_function(path: str):
    src = open(path, "r", encoding="utf-8").read()

    # Extract from the "Indian number system helpers" section through the end of
    # `extract_transfer_entities`, stopping before `classify_and_extract`.
    m = re.search(
        r"(# -{5,}\n# Indian number system helpers.*?def extract_transfer_entities\(.*?\n(?:[ \t]+.*\n)*)",
        src,
        re.DOTALL,
    )
    if not m:
        raise RuntimeError(
            "Could not locate the NER helper block in intent.py. "
            "Check that the '# Indian number system helpers' comment is present."
        )

    block = m.group(1)
    module_src = "import re\nfrom typing import Optional\n\n" + block

    ns: dict = {}
    exec(compile(module_src, path, "exec"), ns)

    if "extract_transfer_entities" not in ns:
        raise RuntimeError("extract_transfer_entities not found after exec.")
    return ns["extract_transfer_entities"]


CASES = [
    # English (existing)
    ("Transfer 100 to John",                    {"name": "John",   "amount": 100.0}),
    ("send $250 to alice",                      {"name": "Alice",  "amount": 250.0}),
    ("Bob needs 75",                            {"name": "Bob",    "amount": 75.0}),
    ("I want to transfer 12.50 to mike",        {"name": "Mike",   "amount": 12.5}),
    ("please send 100",                         {"amount": 100.0,  "name": None}),
    # Indian number system (post-translation English)
    ("transfer 2 lakh rupees to Rahul",         {"name": "Rahul",  "amount": 200_000.0}),
    ("send 1.5 crore to Priya",                 {"name": "Priya",  "amount": 15_000_000.0}),
    ("pay 10 thousand to David",                {"name": "David",  "amount": 10_000.0}),
    ("send 5 lakh to sarah",                    {"name": "Sarah",  "amount": 500_000.0}),
    ("transfer 2 crore INR to alice",           {"name": "Alice",  "amount": 20_000_000.0}),
    ("deposit 50000 rupees to john",            {"name": "John",   "amount": 50_000.0}),
]


def run():
    extract_transfer_entities = load_extract_function(INTENT_PATH)
    print("Running extract_transfer_entities tests:\n")
    failures = 0
    for text, expected in CASES:
        result = extract_transfer_entities(text)
        status = "PASS" if result == expected else "FAIL"
        if status == "FAIL":
            failures += 1
        print(f"[{status}] Input: {text}")
        if status == "FAIL":
            print(f"       Expected: {expected}")
            print(f"       Got:      {result}")
        else:
            print(f"       → {result}")
        print()

    if failures:
        print(f"{failures}/{len(CASES)} tests FAILED")
        raise SystemExit(1)
    print(f"All {len(CASES)} tests passed.")


if __name__ == '__main__':
    run()
