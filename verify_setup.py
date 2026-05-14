"""Run this to verify Phase 1 + 2 are set up correctly"""

import sys
import subprocess
from pathlib import Path

def check(label, fn):
    try:
        result = fn()
        print(f"  [OK] {label}: {result}")
        return True
    except Exception as e:
        print(f"  [FAIL] {label}: {e}")
        return False

print("\n=== Decision Support Framework — Setup Verification ===\n")

checks = [
    ("Python version", lambda: sys.version.split()[0]),
    ("src/config.py exists", lambda: str(Path("src/config.py").exists())),
    ("config/agents.yaml exists", lambda: str(Path("config/agents.yaml").exists())),
    ("config/graph.yaml exists", lambda: str(Path("config/graph.yaml").exists())),
    ("langgraph importable", lambda: __import__("langgraph") and "ok"),
    ("langchain_ollama importable", lambda: __import__("langchain_ollama") and "ok"),
    ("chromadb importable", lambda: __import__("chromadb") and "ok"),
    ("fastapi importable", lambda: __import__("fastapi") and "ok"),
    ("pyyaml importable", lambda: __import__("yaml") and "ok"),
    ("rich importable", lambda: __import__("rich") and "ok"),
]

results = [check(label, fn) for label, fn in checks]

print(f"\n{'All checks passed!' if all(results) else 'Some checks failed — check output above.'}")
print(f"Score: {sum(results)}/{len(results)}\n")
