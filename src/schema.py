"""Pandera Schema — 数据质量验证。

确保 jobs 表数据符合约束：
  - salary_avg: 1000~100000 或 NULL
  - salary_min <= salary_max
  - experience: 14 种枚举
  - education: 7 种枚举
  - industry: 19 种枚举
  - company_size: 7 种枚举
  - financing_stage: 6 种枚举
  - is_active: 0 或 1
  - city: 非空
  - source: 非空

用法:
  python3 -m pytest tests/test_schema.py -v
  # 或直接运行
  python3 src/schema.py
"""

from __future__ import annotations

import pandera as pa
from pandera import Column, Check, DataFrameSchema

# 枚举定义
EXPERIENCE_VALUES = [
    "无需经验", "应届毕业生", "1年及以上", "1-3年", "2年及以上",
    "3年及以上", "3-5年", "3-10年", "5年及以上", "5-10年",
    "8年及以上", "10年及以上", "经验不限",
]

EDUCATION_VALUES = ["高中", "中专", "大专", "本科", "硕士", "博士", "学历不限"]

INDUSTRY_VALUES = [
    "互联网", "软件", "其他", "制造", "半导体", "咨询", "通信",
    "教育", "贸易", "金融", "医疗", "传媒", "消费", "物流",
    "职能", "地产", "智能制造", "汽车", "能源",
]

COMPANY_SIZE_VALUES = [
    "少于15人", "50-150人", "150-500人", "500-1000人",
    "1000-5000人", "5000-10000人", "10000人以上",
]

FINANCING_STAGE_VALUES = [
    "未融资", "天使轮", "A轮", "B轮", "C轮及以上", "已上市",
]

# Schema 定义
jobs_schema = DataFrameSchema(
    {
        "id": Column(int, Check.gt(0)),
        "source": Column(str, Check.str_length(min_value=1)),
        "title": Column(str, Check.str_length(min_value=1), nullable=True),
        "company_name": Column(str, nullable=True),
        "city": Column(str, Check.str_length(min_value=1)),
        "salary_avg": Column(
            float,
            [Check.ge(1000), Check.le(100000)],
            nullable=True,
        ),
        "salary_min": Column(float, Check.ge(0), nullable=True),
        "salary_max": Column(float, Check.ge(0), nullable=True),
        "experience": Column(str, Check.isin(EXPERIENCE_VALUES), nullable=True),
        "education": Column(str, Check.isin(EDUCATION_VALUES), nullable=True),
        "industry": Column(str, Check.isin(INDUSTRY_VALUES), nullable=True),
        "company_size": Column(str, Check.isin(COMPANY_SIZE_VALUES), nullable=True),
        "financing_stage": Column(str, Check.isin(FINANCING_STAGE_VALUES), nullable=True),
        "is_active": Column(int, Check.isin([0, 1])),
    },
    strict=False,
    coerce=True,
)


def validate_jobs_df(df) -> bool:
    """验证 DataFrame 是否符合 schema。返回 True 或抛出异常。"""
    jobs_schema.validate(df)
    return True


if __name__ == "__main__":
    import sqlite3
    import pandas as pd

    conn = sqlite3.connect("data/processed/jobs.db")
    df = pd.read_sql("SELECT * FROM jobs WHERE is_active=1", conn)
    conn.close()

    print(f"验证 {len(df)} 条活跃岗位...")
    try:
        validate_jobs_df(df)
        print("✅ 全部通过!")
    except pa.errors.SchemaError as e:
        print(f"❌ 验证失败:")
        print(e)

    # 额外检查
    bad_range = df[
        (df["salary_min"].notna())
        & (df["salary_max"].notna())
        & (df["salary_min"] > df["salary_max"])
    ]
    print(f"\n.salary_min > salary_max: {len(bad_range)} 条")

    empty_city = df[df["city"].isna() | (df["city"] == "")]
    print(f"city 为空: {len(empty_city)} 条")
