"""猎聘 JD 二次采集 — 通过 xbrowser 批量采集详情页 JD。

使用文件方式注入 JS 避免 shell 引号问题。
"""
import json
import os
import sqlite3
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "processed" / "jobs.db"
XB = Path.home() / ".qclaw/skills/xbrowser/scripts/xb.cjs"
TMP_DIR = Path("/tmp/liepin_collect")
TMP_DIR.mkdir(exist_ok=True)


def xb(args: list[str], timeout: int = 30) -> dict:
    cmd = ["node", str(XB), "run", "--browser", "cft"] + args
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    try:
        return json.loads(r.stdout)
    except:
        return {"ok": False, "error": r.stderr or r.stdout}


def xb_open(url: str):
    return xb(["open", url])


def xb_wait():
    return xb(["wait", "--load", "networkidle"])


def xb_eval_file(js_path: str) -> str:
    """从文件读取 JS 并执行。"""
    with open(js_path) as f:
        js = f.read().strip()
    d = xb(["eval", js])
    if d.get("ok") and d["data"]["result"]["success"]:
        return d["data"]["result"]["data"]["result"]
    return ""


def collect_all_job_ids(max_pages: int = 5) -> list[str]:
    """翻页采集所有 job IDs。"""
    all_ids: list[str] = []
    extract_js = TMP_DIR / "extract_ids.js"
    
    for page in range(max_pages):
        url = f"https://www.liepin.com/zhaopin/?city=280020&dq=280020&key=前端&currentPage={page}&pageSize=40"
        print(f"  第 {page+1} 页: {url}")
        xb_open(url)
        time.sleep(1.5)
        xb_wait()
        time.sleep(0.5)
        
        raw = xb_eval_file(str(extract_js))
        if not raw or raw == "null":
            print(f"    无数据，停止")
            break
        
        try:
            page_ids = json.loads(raw)
        except json.JSONDecodeError:
            print(f"    JSON 解析失败，停止")
            break
        
        new_ids = [x for x in page_ids if x not in all_ids]
        if not new_ids:
            print(f"    无新 ID，停止")
            break
        
        all_ids.extend(new_ids)
        print(f"    新增 {len(new_ids)}，累计 {len(all_ids)}")
    
    return all_ids


def extract_jd_from_detail(job_id: str) -> dict:
    """打开详情页，提取标题+JD+公司+薪资等。"""
    url = f"https://www.liepin.com/job/{job_id}.shtml"
    xb_open(url)
    time.sleep(1)
    xb_wait()
    time.sleep(0.3)
    
    extract_js = TMP_DIR / "extract_detail.js"
    raw = xb_eval_file(str(extract_js))
    if not raw:
        return {}
    
    try:
        info = json.loads(raw)
    except:
        return {}
    
    jd = info.get("jd", "")
    if jd:
        jd = jd.replace("职位介绍\n", "").strip()
        idx = jd.find("其他信息")
        if idx > 0:
            jd = jd[:idx].strip()
        idx2 = jd.find("猜你喜欢")
        if idx2 > 0:
            jd = jd[:idx2].strip()
    
    info["jd"] = jd
    info["jd_len"] = len(jd)
    return info


def match_and_update(results: list[dict]) -> int:
    """与数据库匹配并更新 description。"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    db_rows = c.execute("""
        SELECT id, title, company_name FROM jobs 
        WHERE is_active=1 AND city='成都' AND source='liepin'
        AND (title LIKE '%前端%' OR title LIKE '%web%' OR title LIKE '%Web%' OR title LIKE '%WEB%')
    """).fetchall()
    
    updated = 0
    for db_id, db_title, db_company in db_rows:
        for r in results:
            if r.get("jd_len", 0) < 50:
                continue
            # 标题模糊匹配：数据库标题前6字在搜索结果标题中出现
            r_title = r.get("title", "")
            if db_title[:6] in r_title or r_title.startswith(db_title[:6]):
                c.execute(
                    "UPDATE jobs SET description = ?, updated_at = datetime('now') WHERE id = ?",
                    (r["jd"], db_id)
                )
                updated += 1
                print(f"  ✅ ID:{db_id} {db_title[:30]} → {r['jd_len']}字")
                break
    
    conn.commit()
    conn.close()
    return updated


def main():
    print("=== 猎聘 JD 二次采集 ===\n")
    
    # 写入 JS 提取脚本
    (TMP_DIR / "extract_ids.js").write_text("""JSON.stringify(
    Array.from(document.querySelectorAll('a[href*="liepin.com/job/"]'))
        .map(a => {
            const m = a.href.match(/\\/job\\/(\\w+)\\.shtml/);
            return m ? m[1] : null;
        })
        .filter(Boolean)
)""")
    
    (TMP_DIR / "extract_detail.js").write_text("""JSON.stringify({
    title: document.title || "",
    jd: document.querySelector('.job-intro-container')?.innerText?.substring(0, 5000) || ""
})""")
    
    # Step 1: 采集 job IDs
    print("Step 1: 采集搜索页 job IDs...")
    job_ids = collect_all_job_ids(max_pages=5)
    print(f"  共 {len(job_ids)} 个 job IDs\n")
    
    if not job_ids:
        print("无 job IDs，退出")
        return
    
    # Step 2: 逐个采集 JD
    print("Step 2: 逐个打开详情页提取 JD...")
    results = []
    for i, jid in enumerate(job_ids):
        info = extract_jd_from_detail(jid)
        info["job_id"] = jid
        results.append(info)
        status = f"✅ {info.get('jd_len', 0)}字" if info.get("jd_len", 0) > 50 else "❌"
        title_short = info.get("title", "")[:50]
        print(f"  [{i+1}/{len(job_ids)}] {jid} → {status} | {title_short}")
        time.sleep(0.5)
    
    # 保存中间结果
    with open(TMP_DIR / "results.json", "w") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    
    # Step 3: 匹配并更新数据库
    print(f"\nStep 3: 匹配并更新数据库...")
    updated = match_and_update(results)
    print(f"\n=== 完成: {updated}/{len([r for r in db_rows] if 'db_rows' in dir() else 41)} 条已更新 ===")


if __name__ == "__main__":
    main()
