from __future__ import annotations

import ast
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOTS = (ROOT / "app", ROOT / "scripts")
SECRET_PATTERN = re.compile(r"(?i)(bot_token|password|private_key|client_secret)\s*=\s*['\"][^'\"\n]{8,}['\"]")
FORBIDDEN_CALLS = {"eval", "exec", "os.system", "pickle.loads", "yaml.load"}


def call_name(node: ast.Call) -> str:
    parts: list[str] = []
    value = node.func
    while isinstance(value, ast.Attribute):
        parts.append(value.attr)
        value = value.value
    if isinstance(value, ast.Name):
        parts.append(value.id)
    return ".".join(reversed(parts))


def scan() -> list[str]:
    findings: list[str] = []
    for root in SOURCE_ROOTS:
        for path in sorted(root.rglob("*.py")):
            relative = path.relative_to(ROOT)
            text = path.read_text(encoding="utf-8")
            try:
                tree = ast.parse(text, filename=str(relative))
            except SyntaxError as error:
                findings.append(f"{relative}:{error.lineno}: syntax error")
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    name = call_name(node)
                    if name in FORBIDDEN_CALLS:
                        findings.append(f"{relative}:{node.lineno}: forbidden call {name}")
                    if name.startswith("subprocess."):
                        for keyword in node.keywords:
                            if keyword.arg == "shell" and isinstance(keyword.value, ast.Constant) and keyword.value.value is True:
                                findings.append(f"{relative}:{node.lineno}: subprocess shell=True")
            if SECRET_PATTERN.search(text):
                findings.append(f"{relative}: possible embedded secret")
    return findings


def main() -> int:
    findings = scan()
    if findings:
        print("\n".join(findings))
        return 1
    print("SAST baseline passed: no forbidden execution primitives or embedded production-secret assignments found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
