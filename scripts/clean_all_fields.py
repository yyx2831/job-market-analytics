"""全量数据清洗脚本 — industry/experience/education/company_size/financing_stage/publish_time。

清洗规则：
1. industry: 166种 → 15种标准行业
2. experience: 34种 → 7档
3. company_size: 14种 → 6档
4. education: 统一空值，英文转中文
5. financing_stage: 统一为8档
6. publish_time: 统一为 YYYY-MM-DD

Usage:
    python scripts/clean_all_fields.py            # DRY RUN
    python scripts/clean_all_fields.py --write     # 写入数据库
"""

import argparse
import sqlite3
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# ── 行业映射 ────────────────────────────────────────────

INDUSTRY_MAP = {
    # 互联网
    "互联网/电子商务": "互联网", "互联网": "互联网", "电子商务": "互联网",
    "移动互联网": "互联网", "在线教育": "教育", "企业服务": "互联网",
    "互联网广告": "传媒",
    # 游戏
    "游戏艺术": "游戏", "游戏策划": "游戏", "游戏程序": "游戏", "游戏测试": "游戏",
    "游戏": "游戏", "游戏研发": "游戏",
    # 软件
    "计算机软件": "软件", "软件": "软件", "计算机服务(系统、数据服务、维修)": "软件",
    "软件服务": "软件",
    # 半导体
    "电子技术/半导体/集成电路": "半导体", "技术-芯片": "半导体", "半导体": "半导体",
    "集成电路": "半导体", "硬件": "半导体",
    # 通信
    "通信/电信/网络设备": "通信", "通信": "通信", "电信": "通信",
    "通信/电信运营": "通信",
    # 金融
    "金融": "金融", "银行": "金融", "保险": "金融", "投资": "金融",
    "金融/投资": "金融",
    # 教育
    "教育": "教育", "培训": "教育", "教育/培训": "教育",
    # 制造
    "制造": "制造", "机械/设备/重工": "制造", "汽车": "制造",
    "仪器仪表/工业自动化": "制造", "新能源": "制造",
    # 咨询
    "专业服务(咨询、人力资源、财会)": "咨询", "咨询": "咨询",
    "人力资源": "咨询", "会计/审计": "咨询",
    # 贸易
    "贸易/进出口": "贸易", "贸易": "贸易", "批发/零售": "贸易",
    "零售": "贸易",
    # 医疗
    "医疗/护理": "医疗", "医药": "医疗", "医疗器械": "医疗",
    "制药": "医疗",
    # 房产
    "房地产": "房产", "建筑": "房产", "房产/建筑": "房产",
    "家居/室内设计/装潢": "房产",
    # 传媒
    "传媒": "传媒", "广告": "传媒", "媒体": "传媒",
    "内容": "传媒", "影视": "传媒",
    # 物流
    "物流": "物流", "快递": "物流", "运输": "物流",
    "物流/运输": "物流",
    # 其他
    "技术类": "软件", "技术": "软件", "技术类-开发": "软件",
    "运营": "互联网", "运营类": "互联网", "运营|社招": "互联网",
    "产品": "互联网", "产品类": "互联网", "产品类-用户型": "互联网",
    "职能支持": "咨询", "用户体验及设计": "互联网",
    "市场渠道": "互联网", "销售": "贸易",
    "技术-芯片": "半导体",
}

# 公司类型映射到 financing_stage
COMPANY_TYPE_MAP = {
    "民营": "", "国企": "", "外资（欧美）": "", "外资（非欧美）": "",
    "合资": "", "股份制企业": "", "代表处": "",
}

# ── 经验映射 ────────────────────────────────────────────

EXPERIENCE_MAP = {
    "不限": "不限", "无需经验": "应届", "无经验": "应届",
    "应届": "应届", "应届生": "应届", "应届毕业生": "应届",
    "1年": "1年以下", "1年以下": "1年以下", "1年及以上": "1年以下",
    "1-2年": "1-3年", "1-3年": "1-3年", "1-5年": "1-3年",
    "2年": "1-3年", "2年及以上": "1-3年", "2-3年": "1-3年",
    "2-4年": "1-3年", "2-5年": "1-3年", "2-6年": "3-5年",
    "3年": "3-5年", "3年及以上": "3-5年", "3-4年": "3-5年",
    "3-5年": "3-5年", "3-6年": "3-5年", "3-8年": "3-5年",
    "3-10年": "5-10年", "4年及以上": "3-5年", "4-5年": "3-5年",
    "4-7年": "5-10年", "5年": "5-10年", "5年及以上": "5-10年",
    "5-7年": "5-10年", "5-10年": "5-10年",
    "6年及以上": "5-10年", "7年及以上": "5-10年",
    "8年及以上": "10年+", "10年+": "10年+", "10年及以上": "10年+",
}

# ── 公司规模映射 ────────────────────────────────────────

COMPANY_SIZE_MAP = {
    "少于50人": "<50人", "20-99人": "<50人", "20人以下": "<50人",
    "50-150人": "50-150人", "50-99人": "50-150人",
    "100-499人": "150-500人", "150-500人": "150-500人",
    "500-999人": "500-1000人", "500-1000人": "500-1000人",
    "1000-9999人": "1000-5000人", "1000-5000人": "1000-5000人",
    "5000-10000人": "5000+人", "10000人以上": "5000+人",
    "未知": "", "无": "",
}

# ── 学历映射 ────────────────────────────────────────────

EDUCATION_MAP = {
    "doctorate": "博士",
    "博士": "博士",
    "硕士": "硕士", "master": "硕士",
    "本科": "本科", "bachelor": "本科",
    "大专": "大专", "associate": "大专",
    "中技/中专": "中专", "中专": "中专",
    "高中": "高中",
    "不限": "不限", "不限学历": "不限",
    "其他": "", "未知": "",
    "None": "", "无": "",
}


# ── 融资阶段映射 ────────────────────────────────────────

FINANCING_MAP = {
    "未融资": "未融资", "不需要融资": "不需要融资",
    "天使轮": "天使轮", "种子轮": "天使轮",
    "A轮": "A轮", "A+轮": "A轮", "Pre-A轮": "A轮",
    "B轮": "B轮", "B+轮": "B轮",
    "C轮及以上": "C轮及以上", "C轮": "C轮及以上", "D轮及以上": "C轮及以上",
    "已上市": "已上市", "上市公司": "已上市",
    "未知": "", "None": "", "无": "",
}


def clean_industry(raw: str) -> str:
    """清洗行业字段。"""
    if not raw or raw in ("None", "", "无", "未知"):
        return ""
    # 直接查表
    if raw in INDUSTRY_MAP:
        return INDUSTRY_MAP[raw]
    # 模糊匹配
    for key, val in INDUSTRY_MAP.items():
        if key in raw or raw in key:
            return val
    # 公司类型 → 空（不是行业）
    if raw in COMPANY_TYPE_MAP:
        return ""
    return "其他"


def clean_experience(raw: str) -> str:
    """清洗经验字段。"""
    if not raw or raw in ("None", "", "无"):
        return "不限"
    if raw in EXPERIENCE_MAP:
        return EXPERIENCE_MAP[raw]
    # 尝试从字符串提取年数
    nums = re.findall(r"(\d+)", raw)
    if nums:
        n = int(nums[0])
        if n == 0:
            return "应届"
        elif n <= 1:
            return "1年以下"
        elif n <= 3:
            return "1-3年"
        elif n <= 5:
            return "3-5年"
        elif n <= 10:
            return "5-10年"
        else:
            return "10年+"
    return "不限"


def clean_company_size(raw: str) -> str:
    """清洗公司规模字段。"""
    if not raw or raw in ("None", "", "无", "未知"):
        return ""
    if raw in COMPANY_SIZE_MAP:
        return COMPANY_SIZE_MAP[raw]
    # 尝试从字符串提取数字范围
    nums = re.findall(r"(\d+)", raw)
    if len(nums) >= 2:
        n = int(nums[1])  # 取较大值
        if n < 50:
            return "<50人"
        elif n < 150:
            return "50-150人"
        elif n < 500:
            return "150-500人"
        elif n < 1000:
            return "500-1000人"
        elif n < 5000:
            return "1000-5000人"
        else:
            return "5000+人"
    elif len(nums) == 1:
        n = int(nums[0])
        if "万" in raw:
            n *= 10000
        if n < 50:
            return "<50人"
        elif n < 150:
            return "50-150人"
        elif n < 500:
            return "150-500人"
        elif n < 1000:
            return "500-1000人"
        elif n < 5000:
            return "1000-5000人"
        else:
            return "5000+人"
    return ""


def clean_education(raw: str) -> str:
    """清洗学历字段。"""
    if not raw or raw in ("None", ""):
        return ""
    if raw in EDUCATION_MAP:
        return EDUCATION_MAP[raw]
    return raw


def clean_financing(raw: str) -> str:
    """清洗融资阶段字段。"""
    if not raw or raw in ("None", ""):
        return ""
    if raw in FINANCING_MAP:
        return FINANCING_MAP[raw]
    return raw


def clean_publish_time(raw: str) -> str:
    """清洗发布时间字段，统一为 YYYY-MM-DD。"""
    if not raw or raw in ("None", ""):
        return ""
    # 已经是 YYYY-MM-DD
    if re.match(r"^\d{4}-\d{2}-\d{2}$", raw):
        return raw
    # YYYY-MM-DD HH:MM:SS → 取日期部分
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", raw)
    if m:
        return m.group(1)
    # 其他格式尝试解析
    try:
        from datetime import datetime
        dt = datetime.strptime(raw, "%Y-%m-%d %H:%M:%S")
        return dt.strftime("%Y-%m-%d")
    except (ValueError, TypeError):
        return raw


def main():
    parser = argparse.ArgumentParser(description="全量数据清洗")
    parser.add_argument("--write", action="store_true", help="写入数据库（默认 DRY RUN）")
    parser.add_argument("--db", default=str(ROOT / "data" / "processed" / "jobs.db"))
    args = parser.parse_args()

    conn = sqlite3.connect(args.db)
    c = conn.cursor()

    # 读取全量数据
    c.execute("""
        SELECT id, industry, experience, education, company_size,
               financing_stage, publish_time, salary_unit
        FROM jobs
    """)
    rows = c.fetchall()
    total = len(rows)

    print(f"读取 {total} 条记录")
    print(f"模式: {'写入' if args.write else 'DRY RUN'}")

    # 统计
    stats = {
        "industry_changed": 0,
        "experience_changed": 0,
        "education_changed": 0,
        "company_size_changed": 0,
        "financing_changed": 0,
        "publish_time_changed": 0,
        "salary_unit_changed": 0,
    }

    updates = []
    for row in rows:
        row_id, industry, experience, education, company_size, financing, publish_time, salary_unit = row

        new_industry = clean_industry(industry or "")
        new_experience = clean_experience(experience or "")
        new_education = clean_education(education or "")
        new_company_size = clean_company_size(company_size or "")
        new_financing = clean_financing(financing or "")
        new_publish_time = clean_publish_time(publish_time or "")
        new_salary_unit = (salary_unit or "").strip()
        if new_salary_unit == "None":
            new_salary_unit = ""

        changed = False
        if new_industry != (industry or ""):
            stats["industry_changed"] += 1
            changed = True
        if new_experience != (experience or ""):
            stats["experience_changed"] += 1
            changed = True
        if new_education != (education or ""):
            stats["education_changed"] += 1
            changed = True
        if new_company_size != (company_size or ""):
            stats["company_size_changed"] += 1
            changed = True
        if new_financing != (financing or ""):
            stats["financing_changed"] += 1
            changed = True
        if new_publish_time != (publish_time or ""):
            stats["publish_time_changed"] += 1
            changed = True
        if new_salary_unit != (salary_unit or ""):
            stats["salary_unit_changed"] += 1
            changed = True

        if changed:
            updates.append((
                new_industry, new_experience, new_education,
                new_company_size, new_financing, new_publish_time,
                new_salary_unit, row_id
            ))

    print(f"\n变更统计:")
    for field, count in stats.items():
        print(f"  {field:25s}: {count:5d} ({count/total*100:.1f}%)")
    print(f"  总变更行数: {len(updates)} ({len(updates)/total*100:.1f}%)")

    if args.write and updates:
        c.executemany("""
            UPDATE jobs SET
                industry=?, experience=?, education=?,
                company_size=?, financing_stage=?, publish_time=?,
                salary_unit=?
            WHERE id=?
        """, updates)
        conn.commit()
        print(f"\n✅ 已写入 {len(updates)} 条更新")

        # 验证结果
        c.execute("SELECT COUNT(DISTINCT industry) FROM jobs WHERE industry IS NOT NULL AND industry!=''")
        ind_count = c.fetchone()[0]
        c.execute("SELECT COUNT(DISTINCT experience) FROM jobs")
        exp_count = c.fetchone()[0]
        c.execute("SELECT COUNT(DISTINCT company_size) FROM jobs WHERE company_size IS NOT NULL AND company_size!=''")
        cs_count = c.fetchone()[0]
        c.execute("SELECT COUNT(DISTINCT education) FROM jobs")
        edu_count = c.fetchone()[0]
        c.execute("SELECT COUNT(DISTINCT financing_stage) FROM jobs WHERE financing_stage IS NOT NULL AND financing_stage!=''")
        fin_count = c.fetchone()[0]

        print(f"\n清洗后枚举值数量:")
        print(f"  industry: {ind_count} 种")
        print(f"  experience: {exp_count} 种")
        print(f"  company_size: {cs_count} 种")
        print(f"  education: {edu_count} 种")
        print(f"  financing_stage: {fin_count} 种")

        # 打印分布
        for field in ["industry", "experience", "company_size", "education", "financing_stage"]:
            c.execute(f"SELECT {field}, COUNT(*) FROM jobs GROUP BY {field} ORDER BY COUNT(*) DESC")
            print(f"\n{field} 分布:")
            for val, n in c.fetchall():
                print(f"  '{val}': {n}")
    else:
        print(f"\n（DRY RUN，未写入。加 --write 执行）")

    conn.close()


if __name__ == "__main__":
    main()
