"""薪资预测仪表盘标签页 v2 — 交互式预测 + 模型对比 + SHAP 解释 + 批量矩阵"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.analytics.salary_predictor import SalaryPredictor, TOP_SKILLS


# 城市选择列表（硬编码，避免依赖 v1 的 CITY_BASELINE）
CITY_OPTIONS = [
    "北京", "上海", "深圳", "广州", "杭州", "成都", "南京",
    "武汉", "西安", "重庆", "长沙", "苏州", "天津", "合肥",
]

EXP_OPTIONS = [
    "不限", "应届", "1年以下", "1-3年",
    "3-5年", "5-10年", "10年+",
]

EDU_OPTIONS = ["不限", "高中", "中专", "大专", "本科", "硕士", "博士"]

SIZE_OPTIONS = [
    "<50人", "50-150人", "150-500人",
    "500-1000人", "1000-5000人", "5000+人",
]

INDUSTRY_OPTIONS = [
    "软件", "互联网", "游戏", "半导体", "通信",
    "金融", "制造", "咨询", "教育", "医疗",
    "贸易", "传媒", "物流", "房产", "其他",
]


@st.cache_data(ttl=3600, show_spinner=False)
def _train_model(db_path: str) -> tuple[bytes, dict]:
    """训练并序列化模型（cached 1h）"""
    import io
    import pickle

    conn = sqlite3.connect(db_path)
    df = pd.read_sql("SELECT * FROM jobs WHERE is_active=1", conn)
    conn.close()

    pred = SalaryPredictor()
    metrics = pred.train(df)

    buf = io.BytesIO()
    pickle.dump({
        "model": pred.model,
        "scaler": pred.scaler,
        "city_encoder": pred.city_encoder,
        "feature_names": pred.feature_names,
        "rf_importance": pred.rf_importance,
        "metrics": pred.metrics,
        "all_cities": pred._all_cities,
        "skill_cols": pred._skill_cols,
    }, buf)
    return buf.getvalue(), metrics


def _load_or_train(db_path: str) -> SalaryPredictor:
    """加载或训练模型"""
    model_path = Path(db_path).parent / "salary_model_v2.pkl"

    if model_path.exists():
        try:
            return SalaryPredictor.load(str(model_path))
        except Exception:
            pass  # 文件损坏，重新训练

    # 训练
    conn = sqlite3.connect(db_path)
    df = pd.read_sql("SELECT * FROM jobs WHERE is_active=1", conn)
    conn.close()

    pred = SalaryPredictor()
    pred.train(df)
    pred.save(str(model_path))
    return pred


def render_salary_predictor(db_path: str | Path) -> None:
    """渲染薪资预测标签页 v2"""
    st.subheader("🔮 薪资预测模型 v2")

    # ── 模型状态 ──
    model_path = Path(db_path).parent / "salary_model_v2.pkl"

    if not model_path.exists():
        st.warning("模型尚未训练")
        if st.button("🚀 训练 v2 模型", type="primary"):
            with st.spinner("训练中... 可能需要 30 秒"):
                pred = _load_or_train(str(db_path))
            st.success(f"训练完成！最佳模型: {pred.metrics.get('best_model', '?')}")
            st.rerun()
        return

    pred = SalaryPredictor.load(str(model_path))
    metrics = pred.metrics

    # ── 模型概览 ──
    st.markdown(f"**最佳模型**: `{metrics.get('best_model', '?')}` · "
                f"交叉验证 R² = `{metrics.get('cv_r2_mean', '?')} ± {metrics.get('cv_r2_std', '?')}` · "
                f"训练样本 `{metrics.get('samples', '?')}` 条 · "
                f"特征维度 `{metrics.get('features', '?')}`")

    # 模型对比表
    model_names = ["Linear", "RandomForest", "GradientBoost", "XGBoost", "LightGBM"]
    model_results = []
    for name in model_names:
        r2_key = f"{name}_r2"
        mae_key = f"{name}_mae"
        if r2_key in metrics:
            model_results.append({
                "模型": name,
                "R²": metrics[r2_key],
                "MAE (月薪)": f"¥{metrics[mae_key]:.0f}",
            })

    if len(model_results) > 1:
        comp_df = pd.DataFrame(model_results)
        best_r2 = max(r["R²"] for r in model_results)
        st.dataframe(
            comp_df.style.apply(
                lambda row: ["background: #d4edda" if row["R²"] == best_r2 else "" for _ in row],
                axis=1,
            ),
            use_container_width=True,
            hide_index=True,
        )

    st.markdown("---")

    # ── 交互预测 ──
    col_left, col_right = st.columns([1, 1])

    with col_left:
        st.markdown("### 🎯 输入你的条件")

        col_a, col_b = st.columns(2)
        with col_a:
            city = st.selectbox("城市", CITY_OPTIONS, index=5)
            experience = st.selectbox("经验", EXP_OPTIONS, index=4)
        with col_b:
            education = st.selectbox("学历", EDU_OPTIONS, index=4)
            company_size = st.selectbox("公司规模", SIZE_OPTIONS, index=3)

        industry = st.selectbox("行业", INDUSTRY_OPTIONS)
        title = st.text_input("岗位标题关键词", "Python工程师", help="如：架构师、高级、主管等")

        # 技能选择器
        selected_skills = st.multiselect(
            "技能（选择你掌握的）",
            [s.upper() for s in TOP_SKILLS[:30]],
            default=["PYTHON", "SQL", "DOCKER"],
        )
        skills = [s.lower() for s in selected_skills]

        if st.button("💰 预测薪资", type="primary", use_container_width=True):
            result = pred.predict(
                city=city, experience=experience, education=education,
                skills=skills, company_size=company_size,
                industry=industry, title=title,
            )
            if result.get("error"):
                st.error(result["error"])
            else:
                # 主预测值
                col_r1, col_r2, col_r3 = st.columns(3)
                col_r1.metric("预测月薪", result["monthly"])
                col_r2.metric("年薪(12薪)", result["annual"])
                col_r3.metric("年薪(15薪)", result["annual_15"])

                st.info(f"模型: {result.get('model', '?')} · R²: {result.get('r2', '?')}")

                # 分位数区间展示
                if "quantiles" in result:
                    q = result["quantiles"]
                    st.markdown("#### 📊 薪资区间预测")

                    # 区间卡片
                    qcol1, qcol2, qcol3, qcol4, qcol5 = st.columns(5)
                    qcol1.metric("P10", f"¥{q['P10']/1000:.1f}K")
                    qcol2.metric("P25", f"¥{q['P25']/1000:.1f}K")
                    qcol3.metric("P50", f"¥{q['P50']/1000:.1f}K")
                    qcol4.metric("P75", f"¥{q['P75']/1000:.1f}K")
                    qcol5.metric("P90", f"¥{q['P90']/1000:.1f}K")

                    st.success(
                        f"🎯 合理薪资区间: **{result['salary_range']}** "
                        f"(90%置信: {result['salary_range_90']})"
                    )

                    # 区间条形图
                    q_fig = go.Figure()
                    q_labels = ["P10", "P25", "P50 (中位数)", "P75", "P90"]
                    q_values = [q["P10"], q["P25"], q["P50"], q["P75"], q["P90"]]
                    q_colors = ["#ff6b6b", "#ffa94d", "#69db7c", "#ffa94d", "#ff6b6b"]

                    q_fig.add_trace(go.Bar(
                        x=q_labels,
                        y=[v / 1000 for v in q_values],
                        text=[f"¥{v/1000:.1f}K" for v in q_values],
                        textposition="outside",
                        marker_color=q_colors,
                        name="分位数薪资",
                    ))
                    # 预测值参考线
                    q_fig.add_hline(
                        y=result["salary_k"],
                        line_dash="dash", line_color="blue",
                        annotation_text=f"模型预测: ¥{result['salary_k']}K",
                    )
                    q_fig.update_layout(
                        yaxis_title="月薪 (K)",
                        height=300,
                        margin=dict(l=10, r=10, t=10, b=10),
                        showlegend=False,
                    )
                    st.plotly_chart(q_fig, use_container_width=True)

                # SHAP 解释
                with st.expander("🔍 查看预测解释 (SHAP)"):
                    try:
                        explanation = pred.explain_prediction(
                            city=city, experience=experience, education=education,
                            skills=skills, company_size=company_size,
                            industry=industry, title=title,
                        )
                        if "error" not in explanation:
                            st.markdown("**TOP 10 影响因素:**")
                            for item in explanation.get("top_contributors", []):
                                direction = "🔴" if item["direction"] == "↓" else "🟢"
                                st.write(f"{direction} **{item['feature']}**: {item['shap_value']:+.0f}")
                        else:
                            st.warning(explanation.get("error", "SHAP 解释不可用"))
                    except Exception as e:
                        st.warning(f"SHAP 解释失败: {e}")

    # ── 右侧: 特征重要性 ──
    with col_right:
        st.markdown("### 📊 特征重要性 (TOP 15)")

        if pred.rf_importance:
            imp_df = pd.DataFrame(
                list(pred.rf_importance.items())[:15],
                columns=["特征", "重要性"],
            ).sort_values("重要性", ascending=True)

            fig = go.Figure(go.Bar(
                x=imp_df["重要性"],
                y=imp_df["特征"],
                orientation="h",
                marker_color="steelblue",
            ))
            fig.update_layout(height=400, margin=dict(l=10, r=10, t=10, b=10))
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("特征重要性不可用")

    # ── 城市 × 经验 薪资矩阵 ──
    st.markdown("---")
    st.markdown("### 📋 城市 × 经验 薪资矩阵")
    st.caption("按城市和经验级别预测的薪资热力图（本科，Python+SQL+Docker）")

    exps_short = ["无需经验", "1-3年", "3年及以上", "5年及以上", "8年及以上"]
    matrix = []
    for c in CITY_OPTIONS[:10]:
        row = []
        for exp in exps_short:
            r = pred.predict(
                city=c, experience=exp, education="本科",
                skills=["python", "sql", "docker"],
            )
            row.append(r.get("salary_k", 0))
        matrix.append(row)

    fig2 = go.Figure(data=go.Heatmap(
        z=matrix,
        x=exps_short,
        y=CITY_OPTIONS[:10],
        text=[[f"¥{v:.1f}K" for v in row] for row in matrix],
        texttemplate="%{text}",
        colorscale="RdYlGn",
    ))
    fig2.update_layout(height=400)
    st.plotly_chart(fig2, use_container_width=True)

    # ── 重新训练按钮 ──
    st.markdown("---")
    col_re1, col_re2 = st.columns([1, 3])
    with col_re1:
        if st.button("🔄 重新训练模型"):
            model_path.unlink(missing_ok=True)
            st.rerun()
    with col_re2:
        st.caption("重新训练会使用最新数据库数据，约需 30 秒")
