#!/usr/bin/env python3
"""根据 title 和 description 推断并补全缺失字段：education、industry、company_size。

用法:
  source .venv/bin/activate
  python3 scripts/impute_missing_fields.py --dry-run     # 预览
  python3 scripts/impute_missing_fields.py --write      # 写入
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

import pandas as pd

# 学历关键词推断规则
EDU_PATTERNS = {
    "博士": ["博士"],
    "硕士": ["硕士", "研究生", "硕士及以上"],
    "本科": ["本科", "学士", "本科及以上", "统招本科", "全日制本科"],
    "大专": ["大专", "专科", "大专及以上", "高职"],
    "高中": ["高中", "中专", "中技", "技校"],
}

# 行业关键词推断规则
INDUSTRY_PATTERNS = {
    "互联网": ["互联网", "互联网+", "电商", "平台", "app", "小程序", "短视频", "直播"],
    "软件": ["软件", "saas", "paas", "系统开发", "erp", "crm", "软件开发"],
    "游戏": ["游戏", "手游", "网游", "游戏策划", "原画", "ue4", "ue5", "unity"],
    "金融": ["金融", "银行", "证券", "保险", "基金", "支付", "风控", "信贷", "投资"],
    "半导体": ["半导体", "芯片", "集成电路", "fpga", "asic", "晶圆", "ic设计"],
    "通信": ["通信", "5g", "基站", "运营商", "网络设备", "光通信"],
    "制造": ["制造", "智能制造", "工业", "机械", "自动化", "电气", "机器人"],
    "医疗": ["医疗", "医药", "医院", "临床", "医疗器械", "生物", "制药"],
    "教育": ["教育", "培训", "k12", "在线教育", "教学", "教研", "教师"],
    "能源": ["能源", "电力", "新能源", "光伏", "风电", "储能", "石油", "化工"],
    "汽车": ["汽车", "造车", "车联网", "自动驾驶", "新能源整车", "零部件"],
    "咨询": ["咨询", "顾问", "管理咨询", "战略咨询", "数据分析咨询"],
    "消费": ["零售", "消费品", "快消", "食品", "饮料", "服饰", "供应链"],
    "物流": ["物流", "供应链", "仓储", "快递", "运输"],
    "地产": ["地产", "房地产", "物业", "建筑", "建材", "施工"],
    "传媒": ["传媒", "广告", "公关", "内容", "新媒体", "编导", "记者", "媒体"],
    "职能": ["职能", "人力资源", "hr", "行政", "财务", "法务", "审计", "行政"],
}

# 公司规模推断规则（从 title 中的关键词）
SIZE_PATTERNS = {
    "<50人": ["初创", "创业", "小团队", "工作室"],
    "50-150人": ["50-", "中小"],
    "150-500人": ["中型", "快速发展"],
    "500-1000人": ["500-", "规模化"],
    "1000-5000人": ["1000-", "大型", "集团"],
    "5000+人": ["5000+", "大厂", "巨头", "上市公司", "世界500强"],
}


def infer_education(text: str) -> str | None:
    text = text.lower()
    for edu, patterns in EDU_PATTERNS.items():
        for p in patterns:
            if p in text:
                return edu
    return None


def infer_industry(text: str) -> str | None:
    text = text.lower()
    scores = {}
    for ind, patterns in INDUSTRY_PATTERNS.items():
        scores[ind] = sum(1 for p in patterns if p in text)
    best = max(scores, key=scores.get) if scores else None
    if best and scores[best] > 0:
        return best
    return None


def infer_company_size(text: str) -> str | None:
    text = text.lower()
    for size, patterns in SIZE_PATTERNS.items():
        for p in patterns:
            if p in text:
                return size
    return None


def impute_db(db_path: Path, dry_run: bool = True) -> dict:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute("SELECT id, title, description, education, industry, company_size FROM jobs WHERE is_active=1")
    rows = cur.fetchall()

    updates = {"education": 0, "industry": 0, "company_size": 0}
    actual = []
    for row in rows:
        jid, title, desc, edu, ind, size = row
        text = f"{title or ''} {desc or ''}"
        new_edu, new_ind, new_size = edu, ind, size

        if not edu or edu == "":
            new_edu = infer_education(text)
            if new_edu:
                updates["education"] += 1

        if not ind or ind == "":
            new_ind = infer_industry(text)
            if new_ind:
                updates["industry"] += 1

        if not size or size == "":
            new_size = infer_company_size(text)
            if new_size:
                updates["company_size"] += 1

        if not dry_run and (new_edu != edu or new_ind != ind or new_size != size):
            actual.append((new_edu, new_ind, new_size, jid))

    if not dry_run and actual:
        cur.executemany(
            "UPDATE jobs SET education=?, industry=?, company_size=? WHERE id=?",
            actual,
        )
        conn.commit()

    conn.close()
    return updates


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true", help="写入数据库")
    parser.add_argument("--db", default="data/processed/jobs.db", help="数据库路径")
    args = parser.parse_args()

    db_path = Path(args.db)
    updates = impute_db(db_path, dry_run=not args.write)
    mode = "写入" if args.write else "DRY RUN"
    print(f"{mode} 完成:")
    print(f"  education 补全: {updates['education']} 条")
    print(f"  industry  补全: {updates['industry']} 条")
    print(f"  company_size 补全: {updates['company_size']} 条")
