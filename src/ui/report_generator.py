"""报告生成器 UI — 一键生成周报/月报，支持预览和下载。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import streamlit as st


def render_report_generator(db_path) -> None:
    """渲染报告生成器 Tab。"""
    st.subheader("📄 智能报告生成器")
    st.caption("整合全部分析模块，一键生成市场分析报告")

    # ── 参数设置 ──
    col1, col2, col3 = st.columns(3)

    with col1:
        focus_city = st.selectbox(
            "重点关注城市",
            ["成都", "北京", "上海", "深圳", "杭州", "广州", "武汉", "南京", "西安", "重庆"],
            index=0,
        )

    with col2:
        days = st.selectbox(
            "时间窗口",
            [7, 14, 30, 90],
            index=0,
            format_func=lambda d: f"最近 {d} 天",
        )

    with col3:
        fmt = st.selectbox(
            "输出格式",
            ["markdown", "html"],
            index=0,
            format_func=lambda f: {"markdown": "Markdown (.md)", "html": "HTML (.html)"}[f],
        )

    # ── 生成按钮 ──
    if st.button("🚀 生成报告", type="primary", use_container_width=True):
        with st.spinner("正在整合分析模块，生成报告..."):
            try:
                import sys
                ROOT = Path(__file__).resolve().parents[2]
                if str(ROOT) not in sys.path:
                    sys.path.insert(0, str(ROOT))

                from src.analytics.report_generator import ReportGenerator

                rg = ReportGenerator(db_path)
                content = rg.generate(
                    focus_city=focus_city,
                    output_format=fmt,
                    days=days,
                )

                # 保存文件
                ext = "md" if fmt == "markdown" else "html"
                filename = f"{'weekly' if days <= 14 else 'monthly'}_report_{datetime.now().strftime('%Y%m%d')}.{ext}"
                saved_path = rg.save_report(content, filename)

                st.success(f"✅ 报告已生成并保存: `{saved_path}`")

                # 预览
                if fmt == "markdown":
                    st.markdown("---")
                    st.subheader("📋 报告预览")
                    st.markdown(content)

                    # 下载按钮
                    st.download_button(
                        "⬇️ 下载 Markdown",
                        data=content.encode("utf-8"),
                        file_name=filename,
                        mime="text/markdown",
                        use_container_width=True,
                    )
                else:
                    st.components.v1.html(content, height=800, scrolling=True)
                    st.download_button(
                        "⬇️ 下载 HTML",
                        data=content.encode("utf-8"),
                        file_name=filename,
                        mime="text/html",
                        use_container_width=True,
                    )

            except Exception as e:
                st.error(f"生成失败: {e}")
                import traceback
                st.code(traceback.format_exc())

    # ── 历史报告 ──
    st.markdown("---")
    st.subheader("📁 历史报告")

    reports_dir = Path(db_path).parent.parent / "reports"
    if reports_dir.exists():
        reports = sorted(
            [p for p in reports_dir.glob("*") if p.suffix in (".md", ".html", ".txt", ".json")],
            key=lambda p: p.stat().st_mtime, reverse=True,
        )
        if reports:
            for rp in reports[:10]:
                stat = rp.stat()
                size_kb = stat.st_size / 1024
                mtime = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")
                col_a, col_b, col_c = st.columns([3, 1, 1])
                with col_a:
                    st.text(f"📄 {rp.name}")
                with col_b:
                    st.text(f"{size_kb:.1f} KB")
                with col_c:
                    st.text(mtime)

                # 读取并预览
                content = rp.read_text(encoding="utf-8", errors="replace")
                with st.expander(f"预览 {rp.name}"):
                    if rp.suffix == ".md":
                        st.markdown(content)
                    else:
                        st.code(content, language="html")

                    st.download_button(
                        "⬇️ 下载",
                        data=content.encode("utf-8"),
                        file_name=rp.name,
                        mime="text/markdown" if rp.suffix == ".md" else "text/html",
                        key=f"dl_{rp.name}",
                    )
        else:
            st.info("暂无历史报告，点击上方按钮生成第一份报告。")
    else:
        st.info("暂无历史报告，点击上方按钮生成第一份报告。")

    # ── 功能说明 ──
    st.markdown("---")
    with st.expander("📖 报告包含哪些内容？"):
        st.markdown("""
        | 模块 | 内容 |
        |------|------|
        | 📈 市场概览 | 总岗位/城市/公司/来源/薪资覆盖/新增量 |
        | 🌍 城市对比 | TOP 10 城市岗位量和薪资，焦点城市详情 |
        | 💰 薪资分析 | 薪资区间分布/经验-薪资/学历-薪资 |
        | 🔥 技能需求 | 全国 + 焦点城市 TOP 15 技能，高薪技能 TOP 10 |
        | 🔍 JD 洞察 | 隐藏技能/软技能/工作内容（基于 NLP 分析） |
        | 🏢 公司亮点 | TOP 招聘公司/行业分布 |
        | 📋 数据质量 | 综合评分 + 各字段缺失率 + 异常统计 |
        | 🛤️ 职业路径 | Python/数据/前端 方向推荐学习技能 |

        **技术栈**: JDAnalyzer + CompanyProfiler + 直接 SQL 聚合
        """)
