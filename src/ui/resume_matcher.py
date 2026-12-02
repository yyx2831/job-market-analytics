"""简历匹配标签页 — 上传简历文件/粘贴文本，获取岗位推荐与技能分析。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st

from src.analytics.resume_matcher import ResumeMatcher, extract_skills_from_text
from src.analytics.resume_parser import ResumeFileParser


def render_resume_matcher(db_path: str | Path) -> None:
    """渲染简历匹配标签页"""
    st.subheader("📄 简历匹配")
    st.caption("上传简历文件或粘贴文本，系统会提取技能并推荐最匹配的岗位")

    # ── 加载岗位数据 ──
    @st.cache_data(ttl=3600, show_spinner=False)
    def load_jobs_for_matcher() -> pd.DataFrame:
        conn = sqlite3.connect(str(db_path))
        cols = [
            "id", "source", "title", "company_name", "city", "district",
            "salary_text", "salary_min", "salary_max", "salary_avg",
            "experience", "education", "industry", "company_size",
            "source_url", "skills", "is_active",
        ]
        df = pd.read_sql(f"SELECT {','.join(cols)} FROM jobs WHERE is_active=1", conn)
        conn.close()
        return df

    jobs_df = load_jobs_for_matcher()

    if jobs_df.empty:
        st.error("岗位数据为空")
        return

    # ── 输入区 ──
    st.markdown("### 📝 上传简历或粘贴文本")

    input_method = st.radio(
        "输入方式",
        ["上传简历文件", "粘贴文本", "输入示例简历"],
        horizontal=True,
    )

    resume_text = ""
    uploaded_file = None

    if input_method == "上传简历文件":
        uploaded_file = st.file_uploader(
            "上传简历（支持 .docx / .pdf / .txt）",
            type=["docx", "pdf", "txt"],
            help="简历文件仅用于本地解析，不会上传至服务器",
        )
        if uploaded_file is not None:
            with st.spinner("解析简历中..."):
                file_bytes = uploaded_file.getvalue()
                result = ResumeFileParser.parse(file_bytes, uploaded_file.name)
                if result["error"]:
                    st.error(result["error"])
                    return
                resume_text = result["text"]
                st.success(
                    f"已解析 `{uploaded_file.name}`："
                    f"{result['chars']} 字符，{result['lines']} 行"
                )
                with st.expander("🔍 预览解析内容"):
                    st.text(resume_text[:2000])

    elif input_method == "输入示例简历":
        resume_text = st.text_area(
            "简历文本",
            value="""3 年 Python 后端开发经验，熟练使用 Django、Flask、FastAPI 框架
精通 MySQL、PostgreSQL、Redis 缓存设计
熟悉 Docker、Kubernetes 容器化部署
了解机器学习、深度学习、NLP 基础
使用 Git 进行团队协作，熟悉 Linux 运维
有 AWS、阿里云使用经验""",
            height=220,
        )
    else:
        resume_text = st.text_area(
            "粘贴简历文本或技能列表",
            placeholder="例如：\nPython、SQL、Docker、Kubernetes、React、Vue、机器学习...",
            height=220,
        )

    col_filter1, col_filter2 = st.columns(2)
    with col_filter1:
        city_options = sorted(["全部"] + jobs_df["city"].dropna().unique().tolist())
        target_city = st.selectbox(
            "目标城市",
            city_options,
            index=city_options.index("成都") if "成都" in city_options else 0,
        )
    with col_filter2:
        top_k = st.slider("推荐数量", 5, 50, 15)

    use_semantic = st.toggle("启用语义匹配", value=True)

    if st.button("🔍 开始匹配", type="primary", use_container_width=True) and resume_text.strip():
        with st.spinner("正在解析简历并匹配岗位..."):
            matcher = ResumeMatcher()
            matcher.load_jobs(jobs_df)

            city = target_city if target_city != "全部" else None
            result = matcher.match_resume(
                resume_text=resume_text,
                city=city,
                top_k=top_k,
                use_semantic=use_semantic,
            )

        # 展示简历技能
        st.markdown("---")
        st.markdown(f"### 🛠️ 识别到 {len(result['resume_skills'])} 个技能")
        st.write(", ".join([f"`{s}`" for s in result["resume_skills"]]))

        # 技能匹配度总结
        st.markdown("### 📊 匹配结果")
        col_r1, col_r2, col_r3 = st.columns(3)
        col_r1.metric("匹配岗位数", result["matched_count"])
        col_r2.metric("技能覆盖率", f"{result['skill_coverage']*100:.1f}%")
        col_r3.metric("目标城市", target_city)

        # 缺失技能建议
        if result["top_missing_skills"]:
            st.markdown("### 🔧 提升建议：目标市场高频但缺失的技能")
            missing_df = pd.DataFrame(result["top_missing_skills"])
            missing_df.columns = ["技能", "岗位数"]
            st.dataframe(missing_df, use_container_width=True, hide_index=True)

        # 推荐列表
        st.markdown("### 🎯 推荐岗位")
        if not result["recommendations"]:
            st.warning("未找到匹配岗位，尝试增加技能或减少城市限制")
        else:
            rec_df = pd.DataFrame(result["recommendations"])
            rec_df["匹配分"] = (rec_df["match_score"] * 100).round(1).astype(str) + "%"
            rec_df["技能匹配"] = (rec_df["skill_match_score"] * 100).round(1).astype(str) + "%"
            rec_df["语义匹配"] = (rec_df["semantic_score"] * 100).round(1).astype(str) + "%"
            rec_df["薪资"] = rec_df["salary_avg"].apply(
                lambda x: f"¥{x/1000:.1f}K" if pd.notna(x) and x > 0 else "未公开"
            )
            rec_df["已匹配技能"] = rec_df["matched_skills"].apply(lambda s: ", ".join(s[:5]))
            rec_df["缺失技能"] = rec_df["missing_skills"].apply(lambda s: ", ".join(s[:5]) or "-")

            display = rec_df[[
                "title", "company_name", "city", "薪资",
                "匹配分", "技能匹配", "语义匹配", "已匹配技能", "缺失技能"
            ]].rename(columns={
                "title": "岗位",
                "company_name": "公司",
                "city": "城市",
            })

            st.dataframe(display, use_container_width=True, hide_index=True)

            # 推荐岗位详情（可展开）
            for i, rec in enumerate(result["recommendations"][:5], 1):
                with st.expander(
                    f"#{i} {rec['title']} @ {rec['company_name']} — {rec['match_score']*100:.0f}%"
                ):
                    col1, col2 = st.columns(2)
                    with col1:
                        st.write(f"**城市**: {rec['city']} {rec.get('district', '')}")
                        st.write(f"**薪资**: {rec['salary_text'] or '未公开'}")
                        st.write(f"**经验要求**: {rec['experience'] or '不限'}")
                        st.write(f"**学历要求**: {rec['education'] or '不限'}")
                        st.write(f"**来源**: {rec['source']}")
                    with col2:
                        st.write(f"**已匹配技能**: {', '.join(rec['matched_skills']) or '-'}")
                        st.write(f"**缺失技能**: {', '.join(rec['missing_skills']) or '-'}")
                        if rec.get("source_url"):
                            st.markdown(f"[查看原链接]({rec['source_url']})")

    # ── 技能差距分析 ──
    st.markdown("---")
    st.markdown("### 🎯 技能差距分析（目标城市）")
    if st.button("分析我在目标城市的技能缺口"):
        with st.spinner("分析中..."):
            matcher = ResumeMatcher()
            matcher.load_jobs(jobs_df)
            gap = matcher.analyze_skill_gap(
                resume_text,
                target_city=target_city if target_city != "全部" else "成都",
            )

        st.markdown(f"**目标城市**: {gap['target_city']}")

        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**已掌握的热门技能**")
            if gap["my_top_skills"]:
                st.dataframe(
                    pd.DataFrame(gap["my_top_skills"]),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.write("暂无")
        with col2:
            st.markdown("**市场需求高但缺失的技能**")
            if gap["missing_top_skills"]:
                st.dataframe(
                    pd.DataFrame(gap["missing_top_skills"]),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.write("你已掌握目标城市的热门技能")
