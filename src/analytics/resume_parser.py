"""简历文件解析器 — 支持 .docx / .pdf / .txt 简历上传解析。"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any


class ResumeFileParser:
    """简历文件解析器"""

    SUPPORTED_EXTENSIONS = {".docx", ".pdf", ".txt", ".md"}

    @classmethod
    def parse(cls, file_bytes: bytes, filename: str) -> dict[str, Any]:
        """解析简历文件，返回 {"text": str, "filename": str, "extension": str, "error": str|None}"""
        ext = Path(filename).suffix.lower()

        if ext not in cls.SUPPORTED_EXTENSIONS:
            return {"text": "", "filename": filename, "extension": ext,
                    "error": f"不支持的文件格式: {ext}，仅支持 {', '.join(cls.SUPPORTED_EXTENSIONS)}"}

        try:
            if ext == ".docx":
                text = cls._parse_docx(file_bytes)
            elif ext == ".pdf":
                text = cls._parse_pdf(file_bytes)
            else:
                text = file_bytes.decode("utf-8", errors="ignore")

            # 简单清洗
            text = cls._clean_text(text)

            return {
                "text": text,
                "filename": filename,
                "extension": ext,
                "error": None,
                "chars": len(text),
                "lines": text.count("\n") + 1,
            }
        except Exception as e:
            return {"text": "", "filename": filename, "extension": ext,
                    "error": f"解析失败: {type(e).__name__}: {e}"}

    @staticmethod
    def _parse_docx(file_bytes: bytes) -> str:
        """解析 Word 文档"""
        from docx import Document

        doc = Document(io.BytesIO(file_bytes))
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]

        # 提取表格文本
        tables = []
        for table in doc.tables:
            for row in table.rows:
                row_text = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if row_text:
                    tables.append(" ".join(row_text))

        return "\n".join(paragraphs + tables)

    @staticmethod
    def _parse_pdf(file_bytes: bytes) -> str:
        """解析 PDF 文档"""
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(file_bytes))
        pages = []
        for page in reader.pages:
            text = page.extract_text()
            if text:
                pages.append(text)

        return "\n".join(pages)

    @staticmethod
    def _clean_text(text: str) -> str:
        """简单清洗文本"""
        # 合并多个空格
        text = " ".join(text.split())
        # 保留换行但移除多余空行
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        return "\n".join(lines)


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python resume_parser.py <resume_file>")
        sys.exit(1)

    path = Path(sys.argv[1])
    result = ResumeFileParser.parse(path.read_bytes(), path.name)
    if result["error"]:
        print(f"Error: {result['error']}")
    else:
        print(f"File: {result['filename']}")
        print(f"Chars: {result['chars']}, Lines: {result['lines']}")
        print("---")
        print(result["text"][:1000])
