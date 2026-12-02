#!/usr/bin/env python3
"""二次清洗：将非标枚举值映射到标准枚举。

用法:
  python3 scripts/normalize_enums.py --dry-run   # 预览
  python3 scripts/normalize_enums.py --write     # 写入
"""
from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

# ── 映射规则 ──────────────────────────────────────────────

EXPERIENCE_MAP = {
    # 标准值保持不变
    "不限": "不限", "应届": "应届", "1年以下": "1年以下",
    "1-3年": "1-3年", "3-5年": "3-5年", "5-10年": "5-10年",
    "10年+": "10年+",
    # 非标 → 标准
    "无需经验": "不限", "1年": "1年以下", "1年及以上": "1-3年",
    "1-2年": "1-3年", "2年": "1-3年", "2年及以上": "1-3年",
    "2-3年": "1-3年", "2-4年": "1-3年", "2-5年": "3-5年",
    "2-6年": "3-5年", "2-10年": "5-10年",
    "3年": "3-5年", "3年及以上": "3-5年", "3-4年": "3-5年",
    "3-6年": "3-5年", "3-8年": "5-10年", "3-10年": "5-10年",
    "4年及以上": "3-5年", "1-4年": "3-5年", "1-5年": "3-5年",
    "1-7年": "5-10年",
    "5年": "5-10年", "5年及以上": "5-10年", "5-7年": "5-10年",
    "5-8年": "5-10年",
    "6年及以上": "5-10年",
    "7年及以上": "10年+",
    "8年及以上": "10年+",
    "10年及以上": "10年+",
}

EDUCATION_MAP = {
    "不限": "不限", "大专": "大专", "本科": "本科",
    "硕士": "硕士", "博士": "博士", "高中": "高中",
    "中专": "中专", "中技/中专": "中专",
    "未知": "不限", "": "不限",
}

COMPANY_SIZE_MAP = {
    "<50人": "<50人", "50-150人": "50-150人", "150-500人": "150-500人",
    "500-1000人": "500-1000人", "1000-5000人": "1000-5000人",
    "5000+人": "5000+人", "": "",
    "少于50人": "<50人", "5000-10000人": "5000+人", "10000人以上": "5000+人",
    "未知": "",
}

INDUSTRY_MAP = {
    # 标准 17 类
    "互联网": "互联网", "游戏": "游戏", "软件": "软件",
    "半导体": "半导体", "通信": "通信", "金融": "金融",
    "教育": "教育", "制造": "制造", "咨询": "咨询",
    "贸易": "贸易", "医疗": "医疗", "地产": "地产",
    "传媒": "传媒", "物流": "物流", "其他": "其他",
    "消费": "消费", "职能": "职能",
    # 非标长名 → 标准
    "计算机软件": "软件", "计算机服务(系统、数据服务、维修)": "软件",
    "计算机硬件": "制造", "互联网/电子商务": "互联网",
    "电子技术/半导体/集成电路": "半导体",
    "通信/电信/网络设备": "通信", "通信/电信运营、增值服务": "通信",
    "机械/设备/重工": "制造", "仪器仪表/工业自动化": "制造",
    "金融/投资/证券": "金融", "银行": "金融", "保险": "金融",
    "教育/培训/院校": "教育", "医疗设备/器械": "医疗",
    "制药/生物工程": "医疗", "医疗/护理/卫生": "医疗",
    "新能源": "其他", "能源": "其他", "电气/电力/水利": "其他",
    "石油/化工/矿产/地质": "其他", "原材料和加工": "制造",
    "环保": "其他", "航天/航空": "其他",
    "服装/纺织/皮革": "消费", "建筑/建材/工程": "地产",
    "房地产": "地产", "房产": "地产", "物业管理/商业中心": "地产",
    "家居/室内设计/装潢": "消费", "家具/家电/玩具/礼品": "消费",
    "批发/零售": "贸易", "贸易/进出口": "贸易",
    "娱乐/休闲/体育": "传媒", "影视/媒体/艺术/文化传播": "传媒",
    "广告": "传媒", "检测，认证": "其他",
    "汽车": "其他", "汽车零配件": "制造",
    "交通/运输/物流": "物流",
    "专业服务(咨询、人力资源、财会)": "咨询",
    "外包服务": "咨询", "多元化业务集团公司": "其他",
    "快速消费品(食品、饮料、化妆品)": "消费",
    "学术/科研": "其他", "餐饮业": "消费",
    "美容/保健": "消费", "酒店/旅游": "消费",
    "政府/公共事业": "其他", "农/林/牧/渔": "其他",
    "印刷/包装/造纸": "制造", "租赁服务": "其他",
}

FINANCING_STAGE_MAP = {
    "未融资": "未融资", "天使轮": "天使轮", "A轮": "A轮",
    "B轮": "B轮", "C轮及以上": "C轮及以上", "已上市": "已上市",
    "不需要融资": "不需要融资", "": "", "未知": "",
}


def normalize_db(db_path: Path, write: bool = False) -> dict:
    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    cur.execute("SELECT id, experience, education, company_size, industry, financing_stage FROM jobs WHERE is_active=1")
    rows = cur.fetchall()

    counts = {"experience": 0, "education": 0, "company_size": 0, "industry": 0, "financing_stage": 0}
    updates = []

    for jid, exp, edu, size, ind, fin in rows:
        new_exp = EXPERIENCE_MAP.get(exp, exp)
        new_edu = EDUCATION_MAP.get(edu, edu)
        new_size = COMPANY_SIZE_MAP.get(size, size)
        new_ind = INDUSTRY_MAP.get(ind, ind)
        new_fin = FINANCING_STAGE_MAP.get(fin, fin)

        changed = False
        if new_exp != exp:
            counts["experience"] += 1
            changed = True
        if new_edu != edu:
            counts["education"] += 1
            changed = True
        if new_size != size:
            counts["company_size"] += 1
            changed = True
        if new_ind != ind:
            counts["industry"] += 1
            changed = True
        if new_fin != fin:
            counts["financing_stage"] += 1
            changed = True

        if changed:
            updates.append((new_exp, new_edu, new_size, new_ind, new_fin, jid))

    if write and updates:
        cur.executemany(
            "UPDATE jobs SET experience=?, education=?, company_size=?, industry=?, financing_stage=? WHERE id=?",
            updates,
        )
        conn.commit()

    conn.close()
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--db", default="data/processed/jobs.db")
    args = parser.parse_args()

    db = Path(args.db)
    counts = normalize_db(db, write=args.write)
    mode = "写入" if args.write else "DRY RUN"
    print(f"{mode} 完成:")
    for k, v in counts.items():
        print(f"  {k:20s}: {v} 条修正")
