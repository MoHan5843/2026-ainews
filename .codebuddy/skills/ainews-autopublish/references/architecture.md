# 项目架构参考

## 目录结构

```
2026-ainews/
├── main.py                          # 主入口（流程编排+命令行路由，~1670行）
├── gen_openclaw_topics.py           # 独立脚本：围绕特定主题生成小红书选题
├── config/
│   └── config.yaml                  # 全局配置（采集源开关、筛选规则、卡片参数等）
├── .env                             # 环境变量（API密钥，不提交到Git）
├── .env.example                     # 环境变量模板
├── requirements.txt                 # Python依赖（10个包）
├── auto_publish.sh                  # 便捷发布shell脚本
├── README.md                        # 项目文档（928行）
│
├── src/                             # 源码目录
│   ├── __init__.py
│   ├── scheduler.py                 # 旧版调度器（已弃用）
│   │
│   ├── crawlers/                    # 采集层（13个文件，15个新闻源）
│   │   ├── __init__.py
│   │   ├── base.py                  # 基类 BaseCrawler + NewsItem 数据结构
│   │   ├── tencent.py               # 腾讯新闻热搜
│   │   ├── sina_finance.py          # 新浪财经滚动新闻
│   │   ├── peoples_daily.py         # 人民日报（API + RSS 双通道）
│   │   ├── pengpai.py               # 澎湃新闻（热门 + 财经频道）
│   │   ├── wsj.py                   # 华尔街日报/国际财经（RSS + 新浪环球兜底）
│   │   ├── weibo.py                 # 微博热搜
│   │   ├── douyin.py                # 抖音热榜
│   │   ├── xiaohongshu_hot.py       # 小红书热搜
│   │   ├── cctv.py                  # 新闻联播/央视新闻（RSS + 新浪时政兜底）
│   │   ├── tech36kr.py              # 36Kr + IT之家 + 量子位（3个类）
│   │   ├── stock_finance.py         # A股快评 + 北向南向资金 + 黄金行情（3个类）
│   │   └── baidu.py                 # 百度热搜（已停用）
│   │
│   ├── processor/                   # 处理层（5个模块）
│   │   ├── __init__.py
│   │   ├── dedup.py                 # 多维度去重（标题相似度 + 关键词重叠）
│   │   ├── filter.py                # 关键词过滤（包含/排除）
│   │   ├── sensitive_filter.py      # 敏感话题过滤（30+关键词黑名单 + 10+正则模式）
│   │   ├── ai_filter.py             # AI多维度评分筛选（分批评分，每批20条）
│   │   └── quality_checker.py       # AI内容质量检查器（截断/乱码/语义/格式）
│   │
│   ├── generator/                   # 生成层（4个模块）
│   │   ├── __init__.py
│   │   ├── card.py                  # 知识卡片生成器（AI总结→HTML/CSS→Playwright截图）
│   │   ├── cover.py                 # AI封面图生成（火山引擎文生图 + Pillow排版）
│   │   ├── rewriter.py              # AI内容改写（小红书口语化风格）
│   │   └── image_checker.py         # 图片文字质量检查（智谱GLM-4V OCR + DeepSeek校验）
│   │
│   ├── publisher/                   # 发布层
│   │   ├── __init__.py
│   │   └── xiaohongshu.py           # 小红书自动发布（Playwright浏览器自动化）
│   │
│   ├── notifier/                    # 通知层
│   │   ├── __init__.py
│   │   └── feishu.py                # 飞书通知（Webhook推送 + 多维表格记录）
│   │
│   ├── storage/                     # 存储层
│   │   ├── __init__.py
│   │   └── database.py              # SQLite数据库操作
│   │
│   └── memory/                      # 记忆系统
│       ├── __init__.py
│       ├── memory_store.py          # 核心存储（会话/内容/偏好/AI建议）
│       ├── analyzer.py              # AI分析器（日报/周报/趋势/异常预警）
│       └── trend_radar.py           # 热点雷达（话题发现 + AI选题生成）
│
├── data/                            # 运行时数据（.gitignore）
│   ├── ainews.db                    # SQLite数据库
│   ├── covers/                      # 生成的卡片图片 + 文案
│   ├── trend_cache/                 # 热点雷达缓存
│   └── debug_*.png                  # 调试截图
│
├── templates/                       # 模板目录（预留）
├── xhs_auth/                        # 小红书登录态（Cookie持久化）
└── logs/                            # 运行日志

```

## 模块调用关系

```
main.py (入口+编排层)
  │
  ├── src/crawlers/ (采集层)
  │   ├── base.py           ← 所有爬虫的基类，定义 NewsItem、fetch()、fetch_json()
  │   ├── tencent.py        ← 继承 BaseCrawler
  │   ├── sina_finance.py   ← 继承 BaseCrawler
  │   ├── peoples_daily.py  ← 继承 BaseCrawler (API + feedparser RSS)
  │   ├── pengpai.py        ← 继承 BaseCrawler
  │   ├── wsj.py            ← 继承 BaseCrawler (feedparser RSS + 兜底)
  │   ├── weibo.py          ← 继承 BaseCrawler
  │   ├── douyin.py         ← 继承 BaseCrawler
  │   ├── xiaohongshu_hot.py← 继承 BaseCrawler
  │   ├── cctv.py           ← 继承 BaseCrawler (feedparser RSS + 兜底)
  │   ├── tech36kr.py       ← 继承 BaseCrawler (含3个类)
  │   └── stock_finance.py  ← 继承 BaseCrawler (含3个类)
  │
  ├── src/processor/ (处理层) ← main.py 按顺序调用
  │   ├── dedup.py           ← 纯函数 dedup_news()
  │   ├── filter.py          ← 纯函数 filter_news()
  │   ├── sensitive_filter.py← 纯函数 filter_sensitive_news()
  │   ├── ai_filter.py       ← 异步函数 ai_filter_news()，调用 DeepSeek API
  │   └── quality_checker.py ← 被 card.py 调用
  │
  ├── src/generator/ (生成层) ← main.py 调用
  │   ├── card.py            ← CardGenerator 类，调用 DeepSeek + Playwright
  │   │                         内部调用 quality_checker 和 sensitive_filter
  │   ├── cover.py           ← CoverGenerator 类，火山引擎 + Pillow
  │   │                         内部调用 image_checker
  │   ├── rewriter.py        ← Rewriter 类，DeepSeek API
  │   └── image_checker.py   ← ImageChecker 类，智谱 GLM-4V + DeepSeek
  │
  ├── src/publisher/ (发布层) ← main.py 调用
  │   └── xiaohongshu.py     ← XiaohongshuPublisher 类，Playwright 自动化
  │
  ├── src/notifier/ (通知层) ← main.py 调用
  │   └── feishu.py          ← FeishuNotifier 类，httpx 调飞书 API
  │
  ├── src/storage/ (存储层)
  │   └── database.py        ← Database 类，SQLite 操作
  │
  └── src/memory/ (记忆系统) ← main.py 的 scheduled_task() 调用
      ├── memory_store.py    ← MemoryStore 类
      ├── analyzer.py        ← MemoryAnalyzer 类，依赖 memory_store
      └── trend_radar.py     ← TrendRadar 类，依赖 memory_store
```

## 核心数据结构

### NewsItem（新闻条目）

定义在 `src/crawlers/base.py`：

```python
class NewsItem:
    title: str       # 新闻标题
    url: str         # 原文链接
    summary: str     # 摘要（部分源可能为空）
    source: str      # 来源名称（如 "新浪财经"）
    category: str    # 分类（AI筛选后赋值："科技"/"财经"/"科技财经"/"其他"）
    pub_time: str    # 发布时间
```

### 完整流程数据流

```
NewsItem[] ──采集──→ NewsItem[] ──去重──→ NewsItem[] ──过滤──→ NewsItem[]
                                                                  │
    ┌─────────────────────────────────────────────────────────────┘
    ▼
NewsItem[] ──敏感词──→ NewsItem[] ──AI评分──→ NewsItem[] ──分类──→
    │                                                              │
    │  科技类 NewsItem[]                                           │
    │  财经类 NewsItem[]                                           │
    ▼                                                              ▼
AI总结 → HTML/CSS → Playwright截图 → PNG(1080x1440) + 文案TXT
    │
    ▼
小红书发布（上传图片→填标题正文→选合集→发布）
    │
    ▼
飞书通知（Webhook + 多维表格记录）
```

## 15个新闻源

| 分类 | 源名称 | 爬虫类 | 默认条数 | 数据来源 |
|------|--------|--------|----------|----------|
| 主力财经 | 新浪财经 | SinaFinanceCrawler | 20 | 新浪财经滚动API |
| 主力财经 | 华尔街日报 | WSJCrawler | 10 | WSJ RSS + 新浪环球兜底 |
| A股数据 | A股快评 | AStockCrawler | 10 | 东方财富API |
| A股数据 | 北向南向资金 | NorthSouthFundCrawler | 5 | 东方财富API |
| A股数据 | 黄金行情 | GoldPriceCrawler | 5 | 东方财富API |
| 科技垂直 | 36Kr | Tech36KrCrawler | 15 | 36Kr API |
| 科技垂直 | IT之家 | ITHomeCrawler | 10 | IT之家 API |
| 科技垂直 | 量子位 | QuantumbitCrawler | 10 | 量子位 API |
| 热点 | 腾讯新闻 | TencentCrawler | 15 | 腾讯热点API |
| 热点 | 微博热搜 | WeiboCrawler | 15 | 微博热搜API |
| 热点 | 抖音热榜 | DouyinCrawler | 10 | 抖音API |
| 权威 | 人民日报 | PeoplesDailyCrawler | 10 | 人民日报客户端 + RSS |
| 权威 | 新闻联播 | CCTVCrawler | 10 | 央视RSS + 新浪兜底 |
| 深度 | 澎湃新闻 | PengpaiCrawler | 15 | 澎湃客户端API |
| 平台 | 小红书热搜 | XiaohongshuHotCrawler | 10 | 小红书API |

## AI筛选评分维度

4维加权评分（总分10分制）：
- **科技/财经相关性** (40%) — 与科技、财经领域的关联度
- **影响面** (25%) — 事件影响的广度和深度
- **热点度** (20%) — 当前社会关注度
- **内容质量** (15%) — 信息完整性和表述质量

分批评分机制：每批20条 → `max_tokens=8000` → 三级JSON容错解析
