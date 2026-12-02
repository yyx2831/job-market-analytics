"""岗位推送标签页 — 订阅管理 + 新岗位推送预览。"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

from src.analytics.job_pusher import JobPusher, Subscription, PRESET_SUBSCRIPTIONS


def render_job_pusher(db_path: str | Path) -> None:
    """渲染岗位推送标签页。"""
    st.subheader("📡 岗位推送")
    st.caption("订阅条件 → 自动扫描新岗位 → 推送匹配结果")

    # ── 初始化 session_state ──
    if "push_subscriptions" not in st.session_state:
        st.session_state.push_subscriptions = [
            Subscription(
                name=sub.name,
                cities=sub.cities.copy(),
                keywords=sub.keywords.copy(),
                skills=sub.skills.copy(),
                min_salary=sub.min_salary,
                max_salary=sub.max_salary,
                experience=sub.experience.copy(),
                education=sub.education.copy(),
                exclude_keywords=sub.exclude_keywords.copy(),
                top_n=sub.top_n,
            )
            for sub in PRESET_SUBSCRIPTIONS
        ]

    pusher = JobPusher(db_path)

    # ── 左右布局：左侧订阅管理，右侧推送结果 ──
    col_left, col_right = st.columns([1, 2])

    # ═══════════════════════════════════════
    # 左侧：订阅管理
    # ═══════════════════════════════════════
    with col_left:
        st.markdown("### 📋 我的订阅")

        # 已有订阅列表
        for i, sub in enumerate(st.session_state.push_subscriptions):
            with st.expander(f"🔔 {sub.name}", expanded=(i == 0)):
                sub.name = st.text_input("订阅名称", value=sub.name, key=f"sub_name_{i}")

                # 城市
                conn = sqlite3.connect(str(db_path))
                city_options = [r[0] for r in conn.execute(
                    "SELECT DISTINCT city FROM jobs WHERE is_active=1 AND city IS NOT NULL AND city != '' ORDER BY city"
                ).fetchall()]
                conn.close()

                default_cities_idx = [city_options.index(c) for c in sub.cities if c in city_options]
                selected = st.multiselect(
                    "城市", city_options,
                    default=[city_options[idx] for idx in default_cities_idx] if default_cities_idx else ["成都"] if "成都" in city_options else [],
                    key=f"sub_cities_{i}",
                )
                sub.cities = selected

                sub.keywords_str = st.text_input(
                    "关键词（逗号分隔）",
                    value=",".join(sub.keywords),
                    placeholder="Python, 数据, 后端...",
                    key=f"sub_kw_{i}",
                )
                sub.keywords = [k.strip() for k in sub.keywords_str.split(",") if k.strip()]

                sub.skills_str = st.text_input(
                    "技能要求（逗号分隔）",
                    value=",".join(sub.skills),
                    placeholder="Docker, Kubernetes...",
                    key=f"sub_skills_{i}",
                )
                sub.skills = [s.strip() for s in sub.skills_str.split(",") if s.strip()]

                col_s1, col_s2 = st.columns(2)
                with col_s1:
                    sub.min_salary = st.number_input(
                        "最低月薪 (K)", min_value=0, max_value=100, value=sub.min_salary // 1000,
                        key=f"sub_min_{i}", help="0 = 不限",
                    ) * 1000
                with col_s2:
                    sub.max_salary = st.number_input(
                        "最高月薪 (K)", min_value=0, max_value=200, value=sub.max_salary // 1000,
                        key=f"sub_max_{i}", help="0 = 不限",
                    ) * 1000

                sub.top_n = st.slider("推送上限", 5, 50, sub.top_n, key=f"sub_topn_{i}")

                # 删除按钮
                if len(st.session_state.push_subscriptions) > 1:
                    if st.button("🗑️ 删除此订阅", key=f"sub_del_{i}"):
                        st.session_state.push_subscriptions.pop(i)
                        st.rerun()

        # 新增订阅按钮
        if st.button("➕ 新增订阅", use_container_width=True):
            st.session_state.push_subscriptions.append(
                Subscription(name=f"订阅 {len(st.session_state.push_subscriptions) + 1}", cities=["成都"])
            )
            st.rerun()

    # ═══════════════════════════════════════
    # 右侧：推送结果
    # ═══════════════════════════════════════
    with col_right:
        st.markdown("### 🔍 推送预览")

        # 扫描窗口
        hours = st.slider("回溯时间（小时）", 6, 168, 24, help="扫描最近 N 小时内的新岗位")

        # 手动重置去重状态
        with st.expander("⚙️ 高级选项"):
            col_a, col_b = st.columns(2)
            with col_a:
                if st.button("🔄 重置推送状态", help="清除已推送记录，重新扫描所有历史岗位"):
                    if pusher.state_file.exists():
                        pusher.state_file.unlink()
                        pusher._load_state()
                    st.success("✅ 已重置推送状态")
            with col_b:
                show_detail = st.toggle("显示岗位详情", value=True)

        # 扫描按钮
        if st.button("🚀 立即扫描", type="primary", use_container_width=True):
            with st.spinner(f"扫描最近 {hours} 小时的新岗位..."):
                subs = st.session_state.push_subscriptions
                result = pusher.scan_and_push(subs, hours=hours)

            # 汇总
            total = result["total_new"]
            pushed = len(result["pushed_ids"])

            st.markdown("---")
            col_m1, col_m2, col_m3 = st.columns(3)
            col_m1.metric("匹配新岗位", f"{total} 条")
            col_m2.metric("已推送", f"{pushed} 条")
            col_m3.metric("订阅数", f"{len(result['subscriptions'])}")

            if total == 0:
                st.info("✅ 最近没有匹配的新岗位，下次采集后会有更新~")
            else:
                for sub_result in result["subscriptions"]:
                    if sub_result["new_count"] == 0:
                        continue

                    st.markdown(f"#### 🔔 {sub_result['name']} ({sub_result['new_count']} 条)")

                    if show_detail:
                        # 解析推送内容中的岗位信息
                        # 直接展示岗位卡片
                        jobs = pusher.scan_new_jobs(
                            next(s for s in subs if s.name == sub_result["name"]),
                            hours=hours,
                        )
                        # 注意：scan_and_push 已更新去重状态，这里 jobs 可能为空
                        # 所以从推送内容中解析

                        for jid in sub_result["job_ids"]:
                            conn = sqlite3.connect(str(db_path))
                            conn.row_factory = sqlite3.Row
                            row = conn.execute(
                                "SELECT * FROM jobs WHERE is_active=1 AND id = ?", (jid,)
                            ).fetchone()
                            conn.close()

                            if row:
                                _render_job_card(dict(row))
                    else:
                        st.text(sub_result["content"][:1000])

                    st.markdown("---")

            # 保存最后扫描时间
            st.session_state.last_push_scan = datetime.now()

        # 上次扫描时间
        if "last_push_scan" in st.session_state:
            st.caption(f"🕐 上次扫描: {st.session_state.last_push_scan.strftime('%H:%M:%S')}")

        # ── 推送状态信息 ──
        st.markdown("---")
        st.markdown("### 📊 推送状态")
        pushed_count = len(pusher._pushed)
        st.info(f"已推送岗位 ID 数: {pushed_count}（去重池大小）")

        # 最近推送报告
        report_dir = Path(db_path).parent / "reports"
        if report_dir.exists():
            reports = sorted(report_dir.glob("daily_push_*.json"), reverse=True)[:3]
            if reports:
                st.markdown("#### 📄 最近推送报告")
                for rp in reports:
                    data = json.loads(rp.read_text(encoding="utf-8", errors="replace"))
                    with st.expander(f"{data.get('timestamp', '')[:16]} — {data.get('total_new', 0)} 条新岗位"):
                        st.json(data)


def _render_job_card(job: dict) -> None:
    """渲染单个岗位卡片。"""
    salary = job.get("salary_text") or ""
    if not salary and job.get("salary_avg"):
        salary = f"¥{job['salary_avg']/1000:.0f}K/月"

    # 解析技能
    try:
        skills = json.loads(job.get("skills") or "[]")
    except (json.JSONDecodeError, TypeError):
        skills = [s.strip() for s in (job.get("skills") or "").split(",") if s.strip()]

    with st.container(border=True):
        col1, col2 = st.columns([3, 1])
        with col1:
            st.markdown(f"**{job.get('title', '未知岗位')}**")
            st.caption(f"{job.get('company_name', '')} · {job.get('company_size', '')} · {job.get('industry', '')}")
        with col2:
            st.markdown(f"💰 **{salary or '未公开'}**")

        col3, col4, col5 = st.columns(3)
        col3.write(f"📍 {job.get('city', '')} {job.get('district', '')}")
        col4.write(f"📋 {job.get('experience', '不限')} · {job.get('education', '不限')}")
        col5.write(f"🏷️ {job.get('source', '')}")

        if skills:
            st.write("🛠️ " + " · ".join(f"`{s}`" for s in skills[:8]))

        if job.get("source_url"):
            st.markdown(f"[🔗 查看原链接]({job['source_url']})")
