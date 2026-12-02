import pytest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def test_page_modules_import():
    """所有多页模块能正常导入。"""
    from src.ui.pages import ai_qa, data_tools, job_tools, market_analysis, skills_insight, system
    for mod in [ai_qa, data_tools, job_tools, market_analysis, skills_insight, system]:
        assert hasattr(mod, "render")


def test_shared_sidebar_import():
    """共享侧边栏模块能导入。"""
    from src.ui.shared_sidebar import render_shared_sidebar, apply_shared_filters
    assert callable(render_shared_sidebar)
    assert callable(apply_shared_filters)


def test_page_files_exist():
    """所有页面文件存在。"""
    pages_dir = ROOT / "pages"
    expected = [
        "1_首页.py",
        "2_市场分析.py",
        "3_技能洞察.py",
        "4_求职工具.py",
        "5_智能问答.py",
        "6_数据工具.py",
        "7_系统监控.py",
    ]
    for name in expected:
        assert (pages_dir / name).exists()


def test_home_page_syntax():
    """首页文件能编译。"""
    import py_compile
    py_compile.compile(ROOT / "pages" / "1_首页.py", doraise=True)
