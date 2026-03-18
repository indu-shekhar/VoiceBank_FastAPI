#!/usr/bin/env python3
"""Test runner for `extract_transfer_entities` without importing heavy libs.

This script extracts the `extract_transfer_entities` function source from
`intent.py` and executes it in an isolated namespace so we can test the
regex/parsing logic without requiring numpy/sklearn.
"""
import io
import os
import re
from typing import Optional

HERE = os.path.dirname(__file__)
INTENT_PATH = os.path.join(HERE, "intent.py")


def load_extract_function(path: str):
    src = open(path, "r", encoding="utf-8").read()
    # Find the def extract_transfer_entities block
    m = re.search(r"def extract_transfer_entities\(.*?:\n(\s+[\s\S]*?)(?:\ndef |\nif __name__ == )", src)
    if not m:
        raise RuntimeError("Couldn't locate extract_transfer_entities in intent.py")
    func_body = m.group(1)
    # Build a small module text with required imports and the function
    module_src = "import re\nfrom typing import Optional\n\n" + "def extract_transfer_entities(text: str) -> Optional[dict]:\n"
    # Ensure indentation is correct (make body start with 4 spaces)
    for line in func_body.splitlines():
        module_src += line + "\n"

    ns = {}
    exec(module_src, ns)
    return ns["extract_transfer_entities"]


CASES = [
    "Transfer 100 to John",
    "send $250 to alice",
    "Bob needs 75",
    "I want to transfer 12.50 to mike",
    "please send 100",
    "alice requested $45",
    "could use 9.99 for groceries",
    "Transfer 200 rupees to sarah",
    "pay Rs 150 to david",
]


def run():
    extract_transfer_entities = load_extract_function(INTENT_PATH)
    print("Running extract_transfer_entities tests:\n")
    for text in CASES:
        entities = extract_transfer_entities(text)
        print(f"Input: {text}")
        print(f"  extract_transfer_entities -> {entities}\n")


if __name__ == '__main__':
    run()
