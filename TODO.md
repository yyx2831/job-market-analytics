# TODO — Job Market Analytics

## ✅ 已完成

### Phase 1: 数据基础设施
- [x] 51job 采集器 (web + mobile)
- [x] 大厂采集器 (阿里/小米/美团/网易/字节/腾讯/百度)
- [x] 数据清洗 (薪资/城市/日期/去重)
- [x] SQLite 存储 11,600+ 岗位
- [x] 每日自动采集 + 告警 (Cron 09:00)
- [x] 每周数据健康检查 (Cron 周一 10:00)
- [x] 采集监控 Tab

### Phase 2: 分析与可视化
- [x] 19 Tab Streamlit 仪表盘 (多页重构)
- [x] 8 张图表 (来源/城市/技能/薪资/经验/学历)
- [x] Excel 导出 (6 Sheet)
- [x] PDF 报告导出
- [x] 技能词典 (80.6% 覆盖率)
- [x] 语义搜索 (S-BERT + TF-IDF)
- [x] 职位分类引擎

### Phase 3: ML 与 AI
- [x] 薪资预测 v2 (多模型 + 分位数回归 + SHAP)
- [x] 简历匹配 MVP (技能 + 语义)
- [x] RAG 问答系统 (ChromaDB + Ollama + qwen2.5:7b)
- [x] 岗位推荐引擎 (4 维度评分)
- [x] 技能网络图 (NetworkX + Louvain 社区)

### Phase 4: 工程化
- [x] FastAPI REST API (10 端点)
- [x] Docker + docker-compose
- [x] GitHub Actions CI (Python 3.9 + 3.11)
- [x] 测试覆盖 102 个 (API + ML + 数据库 + 采集 + 多页 + JD分析 + 公司画像 + 报告)
- [x] requirements.txt 补全
- [x] Streamlit @st.cache_data 缓存优化
- [x] API 请求日志 (控制台 + 文件)
- [x] Ollama 环境变量兼容 (OLLAMA_BASE_URL + OLLAMA_HOST)

## 🔲 待做

### 短期 (1-2 周)
- [x] 简历匹配 UI 优化 (上传 PDF/Word 解析)
- [x] 薪资预测模型持久化 (训练 → save → API 启动加载)
- [x] API 限流 (slowapi: 搜索60/min, 预测30/min, 简历10/min)
- [x] 模型自动重训练脚本 (weekly_retrain.py + cron 每周一 04:00)
- [x] 数据质量报告 (健康分 + JSON摘要)
- [x] 智能报告生成器 (Markdown + HTML, 整合 JD分析/公司画像/技能趋势/数据质量, CLI + Streamlit UI)
- [x] API 增强 (overview/skills 端点 + Swagger 文档 + 技能解析修复)
- [x] 测试修复 (job_pusher fixture 时间过期 → 全量 98 passed)
- [x] **Phase 1: 大厂薪资预测补全** (5776条, 覆盖率42.9%→100%)
- [x] **Phase 2: 模型特征增强** (R² 0.24→0.74, +is_big_tech/jd_length/skill_density)
- [x] **Phase 2: 跨来源去重** (31条标记 is_active=0, 活跃9930条)
- [x] **Phase 3: Streamlit缓存优化** (classify_dataframe 纳入 load_data 缓存)
- [x] **百度招聘采集器** (HTML __INITIAL_DATA__ 解析, 213条, 10关键词×5城市)
- [x] **Streamlit 多页应用重构** (pages/ 7页面 + shared_sidebar + 6模块页面)
- [x] **Phase 1: 数据清洗增强** (industry 166→15种, experience 34→7档, company_size 14→6档)
- [x] **Phase 1: 缺失字段补全** (education 41.1%→27.6%, industry 43.0%→21.2%)
- [x] **Phase 1: 垃圾描述清洗** (1329条 mobile_51job 空描述清理, 覆盖率72.9%→73.7%)
- [x] **Phase 2: 薪资模型 v2 重训** (清洗后全量重训, R²=0.454, MAE=¥3,562)
- [x] **Phase 2: 模型持久化修复** (feature_selector save/load 补全, /api/predict 500 修复)
- [x] **Agent 模块** (7工具 + Ollama tool calling + 多轮对话 + 多工具并行调用)
- [x] **推荐增强** (最佳推荐岗位详细卡片: 匹配度/技能/链接/简介)
- [ ] Boss/拉勾/猎聘反 WAF 采集 (已验证三平台均触发验证码, 当前不可行)
- [ ] 51job/job51_mobile 无描述岗位补全 (已验证假URL/滑块验证, 当前不可行)

### 中期 (1-2 月)
- [x] 岗位推送引擎 (订阅管理 + 去重 + 每日22:00自动推送)
- [x] JD深度分析引擎 (隐藏技能提取 + 软技能 + 工作内容 + 职业路径规划)
- [x] 公司画像引擎 (排行榜/画像/对比/行业洞察 + 质量标记)
- [ ] 实时岗位推送 (WebSocket / 飞书 Bot)
- [ ] 公司画像增强 (天眼查 API)
- [ ] 多语言支持 (i18n)
- [ ] 用户系统 + 收藏夹

### 长期
- [ ] Elasticsearch 全文搜索引擎
- [ ] Kubernetes 部署
- [ ] 模型 A/B 测试框架
- [ ] 数据仓库 (Snowflake/BigQuery)
