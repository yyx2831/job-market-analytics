#!/usr/bin/env python3
"""生成项目 README 和模块索引文档。

用法:
  source .venv/bin/activate
  python3 scripts/generate_project_docs.py
"""
from __future__ import annotations

import ast
from pathlib import Path


def extract_docstring(filepath: Path) -> str:
    try:
        tree = ast.parse(filepath.read_text(encoding="utf-8"))
    except SyntaxError:
        return ""
    if tree.body and isinstance(tree.body[0], ast.Expr) and isinstance(tree.body[0].value, ast.Constant):
        return str(tree.body[0].value.value).strip()
    return ""


def generate_module_index() -> str:
    root = Path("src")
    sections = []
    for subdir in sorted(root.iterdir()):
        if subdir.is_file() and subdir.suffix == ".py":
            sections.append(("src", [subdir]))
        elif subdir.is_dir():
            files = sorted(p for p in subdir.rglob("*.py") if not p.name.startswith("__"))
            if files:
                sections.append((str(subdir), files))

    lines = ["# 模块索引", ""]
    for section, files in sections:
        lines.append(f"## `{section}`")
        lines.append("")
        for f in files:
            rel = f.relative_to(root.parent)
            doc = extract_docstring(f).split("\n")[0]
            lines.append(f"- `{rel}` — {doc}")
        lines.append("")

    return "\n".join(lines)


def generate_script_index() -> str:
    scripts = sorted(Path("scripts").glob("*.py"))
    lines = ["# 脚本索引", ""]
    for s in scripts:
        doc = extract_docstring(s).split("\n")[0]
        lines.append(f"- `{s}` — {doc}")
    lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    module_index = generate_module_index()
    script_index = generate_script_index()

    Path("docs/MODULE_INDEX.md").write_text(module_index, encoding="utf-8")
    Path("docs/SCRIPT_INDEX.md").write_text(script_index, encoding="utf-8")
    print("✅ docs/MODULE_INDEX.md")
    print("✅ docs/SCRIPT_INDEX.md")
