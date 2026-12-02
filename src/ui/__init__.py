"""UI 组件模块 — Streamlit 仪表盘各标签页渲染函数。"""

from src.ui.overview import load_data, apply_filters, render_sidebar, render_overview
from src.ui.insights import render_insights
from src.ui.trends import render_trends
from src.ui.salary import render_salary_analysis
from src.ui.cities import render_city_compare
from src.ui.table import render_job_table
from src.ui.skill_guide import render_skill_guide
from src.ui.skill_network import render_skill_network
from src.ui.salary_trend import render_salary_trend

from src.ui.employers import render_employers
from src.ui.recommender import render_recommender
from src.ui.competitiveness import render_competitiveness
from src.ui.llm_prompts import render_llm_prompts
from src.ui.llm_analysis import render_llm_analysis
from src.ui.salary_predictor import render_salary_predictor
from src.ui.chengdu_vs_national import render_chengdu_vs_national
from src.ui.job_recommender import render_chengdu_recommender
from src.ui.chengdu_special import render_chengdu_special
from src.ui.rag_chat import render_rag_chat
from src.ui.agent_chat import render_agent_chat
from src.ui.collection_monitor import render_collection_monitor
from src.ui.resume_matcher import render_resume_matcher
from src.ui.salary_matrix import render_salary_matrix
from src.ui.job_pusher import render_job_pusher
from src.ui.jd_analyzer import render_jd_analyzer
from src.ui.company_profiler import render_company_profiler
from src.ui.report_generator import render_report_generator
from src.ui.salary_advisor import render_salary_advisor
from src.ui.career_copilot import render_career_copilot
from src.ui.snapshot_engine import render_snapshot_engine
from src.ui.weekly_report import render_weekly_report
from src.ui.market_intelligence import render_market_intelligence
from src.ui.skill_roi import render_skill_roi
from src.ui.interview_simulator import render_interview_simulator
from src.ui.application_tracker import render_application_tracker
from src.ui.job_compare import render_job_compare
from src.ui.interview_prep import render_interview_prep
from src.ui.offer_comparator import render_offer_comparator
from src.ui.city_comparison import render_city_comparison
from src.ui.job_pipeline import render_job_pipeline

__all__ = [
    "load_data",
    "apply_filters",
    "render_sidebar",
    "render_overview",
    "render_insights",
    "render_trends",
    "render_salary_analysis",
    "render_city_compare",
    "render_job_table",
    "render_skill_guide",
    "render_skill_network",
    "render_salary_trend",
    "render_employers",
    "render_recommender",
    "render_competitiveness",
    "render_llm_prompts",
    "render_llm_analysis",
    "render_salary_predictor",
    "render_chengdu_vs_national",
    "render_chengdu_recommender",
    "render_chengdu_special",
    "render_rag_chat",
    "render_agent_chat",
    "render_collection_monitor",
    "render_resume_matcher",
    "render_salary_matrix",
    "render_job_pusher",
    "render_jd_analyzer",
    "render_company_profiler",
    "render_report_generator",
    "render_salary_advisor",
    "render_career_copilot",
    "render_snapshot_engine",
    "render_weekly_report",
    "render_market_intelligence",
    "render_skill_roi",
    "render_interview_simulator",
    "render_application_tracker",
    "render_job_compare",
    "render_interview_prep",
    "render_offer_comparator",
    "render_city_comparison",
    "render_job_pipeline",
]
