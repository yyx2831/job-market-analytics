#!/usr/bin/env python3
"""
猎聘采集器 v2 — xbrowser 方式。

采集流程（每关键词）：
  1. open 搜索页
  2. click "成都" 筛选
  3. wait 等 XHR
  4. get text body → 解析
  5. click "下一页" → wait → get text → 重复

用法：
  python3 scripts/collect_liepin_xb.py --keyword Python --pages 5
  python3 scripts/collect_liepin_xb.py --keywords Python,Java,数据分析 --pages 3
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

NODE = "node"
XB_SCRIPT = Path.home() / ".qclaw/skills/xbrowser/scripts/xb.cjs"
BROWSER = "cft"

DEFAULT_KEYWORDS = [
    "Python", "Java", "数据分析", "前端", "Go", "测试",
    "运维", "产品经理", "算法", "C++"
]


def xb(cmd: str, timeout: int = 20) -> dict:
    full = f'{NODE} "{XB_SCRIPT}" run --browser {BROWSER} {cmd}'
    r = subprocess.run(full, shell=True, capture_output=True, text=True, timeout=timeout)
    return json.loads(r.stdout)


def init_xb():
    print("🚀 初始化 xbrowser...")
    r = subprocess.run(f'{NODE} "{XB_SCRIPT}" init', shell=True, capture_output=True, text=True, timeout=30)
    d = json.loads(r.stdout)
    if not d.get("ok"):
        raise RuntimeError(f"xb init fail: {d.get('error')}")
    print(f"✅ {d['data']['env']['browser']} 就绪")


def open_and_filter(keyword: str) -> str:
    """打开搜索页，点成都筛选，返回第1页 body text。"""
    url = f"https://www.liepin.com/zhaopin/?key={keyword}"

    # 1. 打开
    r = xb(f'open "{url}"')
    if not r.get("ok"):
        raise RuntimeError(f"open fail: {r.get('error')}")

    # 2. 点成都（全国默认，点成都筛选）
    # 成都 listitem 通常在第1页snapshot的靠前位置
    time.sleep(2)

    # 取 snapshot 找成都 ref
    snap_r = xb("snapshot -i")
    if snap_r.get("ok"):
        snap = snap_r["data"]["result"]["data"]["snapshot"]
        # 找成都 listitem
        m = re.search(r'listitem "成都".*?ref=(e\d+)', snap)
        if m:
            ref = m.group(1)
            print(f"  📍 点击成都筛选 (ref={ref})")
            xb(f"click @{ref}")
            time.sleep(4)  # 等 XHR
        else:
            print("  ⚠️ 未找到成都筛选按钮，直接爬取")
    else:
        print("  ⚠️ 无法获取 snapshot，直接爬取")

    # 3. 取文本
    time.sleep(1)
    text_r = xb("get text body")
    return text_r["data"]["result"]["data"]["text"]


def next_page() -> str | None:
    """点击下一页，返回新页面 body text。无下一页返回 None。"""
    try:
        r = xb('click text "下一页"')
        if r.get("ok") and r["data"]["result"]["success"]:
            time.sleep(4)  # 等 XHR
            text_r = xb("get text body")
            return text_r["data"]["result"]["data"]["text"]
    except Exception:
        pass
    return None


# ─── 解析 ─────────────────────────────────────────────────


def parse_jobs(text: str) -> list[dict]:
    lines = text.split("\n")
    jobs = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if i + 1 < len(lines) and lines[i + 1].strip() == "【":
            title = line
            if len(title) < 3:
                i += 1; continue
            i += 2
            city = lines[i].strip() if i < len(lines) else ""; i += 1
            if i < len(lines) and lines[i].strip() == "】": i += 1
            if i < len(lines) and lines[i].strip() in ("急聘", "广告", "NEW"): i += 1
            salary = lines[i].strip() if i < len(lines) else ""; i += 1
            exp = lines[i].strip() if i < len(lines) else ""; i += 1
            edu = lines[i].strip() if i < len(lines) else ""; i += 1
            company = lines[i].strip() if i < len(lines) else ""; i += 1
            ind_line = lines[i].strip() if i < len(lines) else ""; i += 1
            if i < len(lines) and "·" in lines[i]: i += 1
            if i < len(lines) and "在线" in lines[i]: i += 1
            if i < len(lines) and lines[i].strip() == "广告": i += 1

            if not re.search(r"\d", salary):
                continue
            if title in ("首页", "职位", "校园", "海归", "猎聘APP", "热门城市",
                          "登录/注册", "新职位", "订阅"):
                continue

            smin, smax, months = _parse_salary(salary)
            ind, fin, size = _parse_ind_line(ind_line)

            jobs.append({
                "title": title, "city": city,
                "salary_text": salary, "salary_min": smin, "salary_max": smax,
                "salary_months": months,
                "experience": exp, "education": edu,
                "company_name": company,
                "industry": ind, "financing_stage": fin, "company_size": size,
            })
        else:
            i += 1
    return jobs


def _parse_salary(s: str):
    months = 12
    m = re.search(r"·(\d+)薪", s)
    if m:
        months = int(m.group(1))
        s = s[:m.start()]
    m = re.search(r"([\d.]+)\s*-\s*([\d.]+)\s*[kK]?", s)
    if m:
        lo, hi = float(m.group(1)), float(m.group(2))
        if lo > 100:
            lo /= 12; hi /= 12
        return int(lo * 1000), int(hi * 1000), months
    return 0, 0, months


def _parse_ind_line(s: str):
    size = ""
    m = re.search(r"(\d+-\d+人|\d+人以上|\d+人)$", s)
    if m:
        size = m.group(1)
        s = s[:m.start()]
    fin_kw = ["不需要融资", "未融资", "天使轮", "A轮", "B轮", "C轮", "D轮",
              "战略融资", "已上市", "港股上市", "美股上市", "A股上市",
              "融资未公开", "Pre-A轮", "B+轮", "C+轮"]
    fin = ""
    for kw in sorted(fin_kw, key=len, reverse=True):
        if s.endswith(kw):
            fin = kw; s = s[:len(s) - len(kw)]; break
    return s.strip(), fin, size


# ─── Main ─────────────────────────────────────────────────


def collect_keyword(keyword: str, pages: int) -> list[dict]:
    print(f"\n{'='*60}")
    print(f"🔍 {keyword}")
    all_jobs = []

    text = open_and_filter(keyword)
    jobs = parse_jobs(text)
    all_jobs.extend(jobs)
    print(f"  第 1 页: {len(jobs)} 条")

    for p in range(2, pages + 1):
        text = next_page()
        if text is None:
            print(f"  无下一页，结束")
            break
        jobs = parse_jobs(text)
        all_jobs.extend(jobs)
        print(f"  第 {p} 页: {len(jobs)} 条")
        if not jobs:
            break

    print(f"  ✅ 共 {len(all_jobs)} 条")
    return all_jobs


def main():
    p = argparse.ArgumentParser(description="猎聘采集器 v2")
    p.add_argument("--keyword", type=str)
    p.add_argument("--keywords", type=str)
    p.add_argument("--pages", type=int, default=5)
    p.add_argument("--output", type=str)
    args = p.parse_args()

    keywords = []
    if args.keyword:
        keywords = [args.keyword]
    elif args.keywords:
        keywords = [k.strip() for k in args.keywords.split(",")]
    else:
        keywords = DEFAULT_KEYWORDS

    init_xb()

    all_jobs = []
    for kw in keywords:
        try:
            all_jobs.extend(collect_keyword(kw, args.pages))
        except Exception as e:
            print(f"  ❌ {kw}: {e}")

    # 去重
    seen = set()
    unique = []
    for j in all_jobs:
        k = (j["title"], j.get("company_name", ""))
        if k not in seen:
            seen.add(k)
            unique.append(j)

    print(f"\n📊 总计: {len(unique)} 条（去重）")

    out = args.output or str(ROOT / f"data/raw/liepin_{time.strftime('%Y%m%d_%H%M')}.json")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(unique, f, ensure_ascii=False, indent=2)
    print(f"💾 {out}")

    # 城市/薪资统计
    cities = {}
    for j in unique:
        c = j.get("city", "未知")
        cities[c] = cities.get(c, 0) + 1
    print(f"🏙 城市 TOP10: {dict(sorted(cities.items(), key=lambda x: -x[1])[:10])}")

    salaries = [j for j in unique if j.get("salary_min", 0) > 0]
    if salaries:
        avg = sum((j["salary_min"] + j["salary_max"]) / 2 for j in salaries) / len(salaries)
        print(f"💰 有薪资 {len(salaries)} 条，均薪 ¥{avg:,.0f}/月")


if __name__ == "__main__":
    main()
