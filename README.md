# 📰 AI 新闻助手（每日财经科技热点自动发布系统）

> 一站式自动化新闻采集 → AI 筛选 → 知识卡片生成 → 小红书发布 → 飞书通知

## 📋 目录

- [项目简介](#项目简介)
- [核心功能](#核心功能)
- [系统架构](#系统架构)
- [环境要求](#环境要求)
- [快速开始](#快速开始)
- [配置说明](#配置说明)
- [使用指南](#使用指南)
- [定时发布](#定时发布)
- [项目结构](#项目结构)
- [模块详解](#模块详解)
- [部署建议](#部署建议)
- [常见问题](#常见问题)

---

## 项目简介

本项目是一个**全自动化**的新闻内容运营系统，专为**小红书财经/科技博主**设计。

系统每天自动完成以下工作：
1. 从 **15 个新闻源**并行采集实时新闻（财经 + 科技 + 热点）
2. 多层过滤：去重 → 排除关键词 → 敏感话题过滤 → **AI 多维度评分筛选**
3. AI 自动生成精美知识卡片（小红书手帐风格，科技 + 财经各一组）
4. **Playwright 自动化**发布到小红书创作平台（含合集归档）
5. 发布完成后，通过**飞书机器人**推送结果通知 + 多维表格自动记录

### 适用场景

| 场景 | 说明 |
|------|------|
| 小红书财经/科技博主 | 每天自动产出 2 篇高质量图文笔记 |
| 新媒体运营 | 解放人力，每日定时采集+发布 |
| 个人知识管理 | 每天聚合重要财经/科技新闻 |
| 内容素材库 | AI 自动总结新闻要点，积累素材 |

---

## 核心功能

### 🔗 多源新闻采集（15 个源）

| 分类 | 新闻源 | 采集内容 |
|------|--------|----------|
| **主力财经** | 新浪财经 | 全量财经滚动新闻 |
| **A 股数据** | A 股快评 | 上证/深证/创业板行情 + 板块资金流向 |
| | 北向南向资金 | 沪股通/深股通/港股通净流入流出 |
| | 黄金行情 | 现货黄金/COMEX 黄金/大宗商品期货 |
| **科技垂直** | 36Kr | AI/科技快讯 + 热门文章 |
| | IT 之家 | 消费科技/AI/手机/芯片 |
| | 量子位 | AI 前沿/大模型/AGI 专题 |
| **热点源** | 腾讯新闻 | 热搜榜 + 热度评分 |
| | 微博 | 微博热搜 |
| | 抖音 | 抖音热榜 |
| **权威源** | 人民日报 | 国家政策/经济导向 |
| | 新闻联播 (CCTV) | 重大新闻/政策解读 |
| **深度源** | 澎湃新闻 | 调查报道/财经深度 |
| **国际源** | 华尔街日报 (WSJ) | 国际财经/全球市场 |
| **平台源** | 小红书热搜 | 了解目标平台关注点 |

### 🧠 AI 智能处理

- **多维度评分筛选**：科技/财经相关性（40%）+ 影响面（25%）+ 热点度（20%）+ 内容质量（15%）
- **AI 新闻总结**：每条新闻精炼为 emoji + 核心标题 + 深度简述（含经过/原因/影响）
- **钩子标题生成**：小红书爆款风格标题（18 字以内）+ TOP3 精简标题
- **内容质量检查**：本地快速校验 + AI 语义深度校验，自动修复截断/乱码/虚构问题
- **敏感内容过滤**：关键词黑名单 + 正则模式匹配 + 生成后二次审查
- **防虚构机制**：无摘要新闻自动标记，AI 生成内容与原文交叉校验

### 🎨 知识卡片生成

- **双图策略**：钩子封面图（大字标题吸引点击）+ 详情卡片图（完整新闻列表）
- **分类生成**：科技卡片（蓝色主题）+ 财经卡片（红色主题）
- **小红书手帐风格**：暖纸质感 + 色块标题 + 手绘装饰 + 品牌水印
- **三种配色主题**：`light`（蓝色科技）/ `warm`（红色财经）/ `mint`（绿色综合）
- **HTML → 截图**：Playwright 渲染 HTML/CSS 后截图为 1080×1440 高清 PNG

### 📤 小红书自动发布

- **Playwright 浏览器自动化**：自动上传图片 → 填写标题/正文 → 选择合集 → 一键发布
- **登录态持久化**：首次扫码登录后，`xhs_auth/` 保存 Cookie 状态，后续免登录
- **多篇笔记连续发布**：科技 + 财经各一篇，同一浏览器会话中连续发布
- **合集自动归档**：自动加入「每日热点快讯」合集
- **配套文案生成**：每篇笔记自动生成 300 字以内文案 + hashtag + 投票互动引导

### 🔔 飞书通知 & 数据记录

- **Webhook 通知**：发布成功/失败实时推送到飞书群，包含详情 + 暖心祝福语
- **多维表格记录**：每次发布自动写入飞书多维表格（序号/日期/分类/标题/文案/封面图/状态）
- **一键创建表格**：`--init-bitable` 自动创建飞书多维表格并配置所有字段

---

## 系统架构

```
┌─────────────────────────────────────────────────────────────────┐
│                         main.py (入口)                           │
│    命令行参数路由 + 流程编排 + 网络检测 + 定时调度                   │
└──────┬───────────┬──────────────┬──────────────┬────────────────┘
       │           │              │              │
       ▼           ▼              ▼              ▼
┌──────────┐ ┌──────────┐  ┌──────────┐  ┌──────────────┐
│ crawlers │ │processor │  │generator │  │   publisher   │
│ (采集层) │ │ (处理层) │  │ (生成层) │  │  (发布层)     │
│          │ │          │  │          │  │              │
│ 15个源   │ │ 去重     │  │ AI总结   │  │ 小红书       │
│ 并行采集 │ │ 过滤     │  │ 卡片渲染 │  │ Playwright   │
│          │ │ 敏感检测 │  │ 封面生成 │  │ 自动化       │
│          │ │ AI筛选   │  │ 质量检查 │  │              │
│          │ │ 质量检查 │  │ 文案生成 │  │              │
└──────────┘ └──────────┘  └──────────┘  └──────────────┘
                                                │
                                                ▼
                                        ┌──────────────┐
                                        │   notifier    │
                                        │  (通知层)     │
                                        │              │
                                        │ 飞书 Webhook │
                                        │ 多维表格记录 │
                                        └──────────────┘
```

---

## 环境要求

### 系统要求

| 项目 | 要求 |
|------|------|
| **操作系统** | macOS 12+（推荐）/ Linux / Windows（部分功能受限） |
| **Python** | 3.9 及以上 |
| **Node.js** | Playwright 需要（安装浏览器时用到） |
| **内存** | 建议 4GB+（Playwright 浏览器占用约 500MB） |
| **磁盘** | 建议 2GB+（Playwright 浏览器 + 图片缓存） |
| **网络** | 需要公网访问（采集新闻 + 调用 AI API） |

### API 服务依赖

| 服务 | 用途 | 是否必需 |
|------|------|----------|
| **DeepSeek API** | AI 筛选/总结/标题生成/文案生成/质量检查 | ✅ 必需 |
| **火山引擎文生图** | AI 封面背景图生成（豆包高美感模型） | ⚡ 可选（仅 `--pick` 流程） |
| **智谱 GLM-4V** | 图片文字质量检查（视觉模型 OCR） | ⚡ 可选（仅 `--pick` 流程） |
| **飞书开放平台** | Webhook 通知 + 多维表格记录 | ⚡ 可选 |

> 💡 核心卡片流程（`--card`）仅依赖 DeepSeek API，其他均可按需开启。

### Python 依赖

```
httpx==0.28.1          # HTTP 客户端（异步采集）
parsel==1.10.0         # HTML/XML 解析
feedparser==6.0.11     # RSS 解析
openai==1.68.0         # LLM API（兼容 DeepSeek）
Pillow==11.1.0         # 图片处理（封面图排版）
playwright==1.50.0     # 浏览器自动化（卡片截图 + 小红书发布）
APScheduler==3.11.0    # 定时任务调度
PyYAML==6.0.2          # 配置文件解析
python-dotenv==1.0.1   # 环境变量管理
volcengine-python-sdk  # 火山引擎文生图（可选）
```

---

## 快速开始

### 1. 克隆项目

```bash
git clone <repo_url>
cd 2026-ainews
```

### 2. 安装依赖

```bash
pip3 install -r requirements.txt
```

### 3. 安装 Playwright 浏览器

```bash
playwright install chromium
```

### 4. 配置环境变量

复制 `.env.example` 并填写 API 密钥：

```bash
cp .env.example .env
```

编辑 `.env` 文件（详见[配置说明](#配置说明)）。

### 5. 测试运行

```bash
# 查看采集效果（不发布）
python3 main.py --card

# 生成卡片并发布到小红书（首次需扫码登录）
python3 main.py --card --publish
```

---

## 配置说明

### `.env` 环境变量

```bash
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 【必填】大模型 API 配置（DeepSeek）
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
OPENAI_API_KEY=sk-your-deepseek-api-key
OPENAI_BASE_URL=https://api.deepseek.com
OPENAI_MODEL=deepseek-chat

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 【可选】智谱视觉模型（图片文字质量检查用）
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
ZHIPU_API_KEY=your-zhipu-api-key
ZHIPU_BASE_URL=https://open.bigmodel.cn/api/paas/v4
VISION_MODEL=glm-4v-plus

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 【可选】火山引擎文生图 API（豆包高美感模型）
# 用于 --pick 流程生成 AI 封面背景图
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
VOLC_ACCESS_KEY=your-volc-access-key
VOLC_SECRET_KEY=your-volc-secret-key

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 【可选】飞书通知配置
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 飞书群机器人 Webhook 地址
FEISHU_WEBHOOK_URL=https://open.feishu.cn/open-apis/bot/v2/hook/xxx

# 飞书开放平台应用凭证（可选，用于多维表格记录）
FEISHU_APP_ID=cli_xxx
FEISHU_APP_SECRET=xxx

# 飞书多维表格配置（运行 --init-bitable 自动创建并填入）
FEISHU_BITABLE_APP_TOKEN=
FEISHU_BITABLE_TABLE_ID=
```

### `config/config.yaml` 配置

配置文件控制所有采集源开关、筛选规则和卡片参数：

```yaml
# ── 采集源开关与条数（15 个源） ──
crawlers:
  sina_finance:
    enabled: true       # 启用/关闭该源
    max_items: 20       # 最大采集条数
  wsj:
    enabled: true
    max_items: 10
  a_stock:
    enabled: true
    max_items: 10       # A 股大盘快评 + 板块资金流向
  north_south_fund:
    enabled: true
    max_items: 5        # 北向/南向资金动态
  gold_price:
    enabled: true
    max_items: 5        # 黄金价格 + 大宗商品
  tech_36kr:
    enabled: true
    max_items: 15
  ithome:
    enabled: true
    max_items: 10
  quantumbit:
    enabled: true
    max_items: 10
  tencent:
    enabled: true
    max_items: 15
  weibo:
    enabled: true
    max_items: 15
  douyin:
    enabled: true
    max_items: 10
  peoples_daily:
    enabled: true
    max_items: 10
  cctv:
    enabled: true
    max_items: 10
  pengpai:
    enabled: true
    max_items: 15
  xiaohongshu_hot:
    enabled: true
    max_items: 10

# ── 内容筛选 ──
filter:
  keywords: []           # 感兴趣的关键词（为空则不过滤）
  exclude_keywords:      # 排除关键词
    - "广告"
    - "推广"
    - "综艺"
    - "八卦"
    - "娱乐圈"
  ai_filter:
    enabled: true
    min_score: 6.0       # AI 评分最低阈值（0~10，越高越严格）

# ── 卡片配置 ──
card:
  max_items_per_card: 6  # 每张卡片最多新闻条数

# ── AI 改写配置 ──
ai:
  model: "deepseek-chat"
  temperature: 0.7
  max_tokens: 1000

# ── 发布配置 ──
publisher:
  platform: "xiaohongshu"
  daily_limit: 2
  interval: 7200         # 两次发布最小间隔（秒）

# ── 封面图配置 ──
cover:
  width: 1080
  height: 1440
  font_size: 60
  bg_color: "#FF4040"
  text_color: "#FFFFFF"

# ── 定时调度 ──
scheduler:
  schedule_times:
    - { hour: 8,  minute: 0,  label: "早8点" }
    - { hour: 11, minute: 30, label: "午间11:30" }
    - { hour: 18, minute: 0,  label: "晚6点" }

# ── 飞书通知 ──
feishu:
  enabled: true
  collection_name: "每日热点快讯"
  bitable:
    enabled: true
    title: "小红书发布记录"

# ── 数据库 ──
database:
  path: "data/ainews.db"
```

---

## 使用指南

### 命令行参数一览

| 命令 | 功能 | 说明 |
|------|------|------|
| `python3 main.py` | 查看热点新闻列表 | 采集腾讯新闻热榜，展示 TOP N |
| `python3 main.py --list` | 同上 | 等同于无参数 |
| `python3 main.py --pick N` | 选择第 N 条 → AI 改写 → 生成封面图 | 单条新闻流程，需人工选择 |
| `python3 main.py --preview` | 预览发布（不自动点发布） | 填写内容到浏览器，手动确认 |
| `python3 main.py --go` | 正式发布到小红书 | 发布 `--pick` 准备的内容 |
| `python3 main.py --card` | 🌟 **生成每日知识卡片** | 多源采集 → AI 筛选 → 分类生成卡片 |
| `python3 main.py --card --theme warm` | 指定卡片配色 | `light`/`warm`/`mint` |
| `python3 main.py --card-publish` | 发布最新卡片 | 发布 `data/covers/` 中最新卡片 |
| `python3 main.py --card --publish` | 🌟 **生成卡片 + 自动发布** | 一键完成全流程 |
| `python3 main.py --schedule` | 启动定时调度器 | APScheduler 常驻，8:00/11:30/18:00 |
| `python3 main.py --run-now` | 立即执行完整任务 | 采集 + 生成 + 发布 + 飞书通知 |
| `python3 main.py --notify-test` | 测试飞书通知 | 发送测试消息到飞书群 |
| `python3 main.py --init-bitable` | 创建飞书多维表格 | 自动创建并配置字段，回填 .env |

### 场景一：每日自动发布（推荐）

```bash
# 方式一：macOS launchd 定时（推荐，无需常驻进程）
# 配置 plist 后 launchd 自动在 8:00/11:30/18:00 执行
python3 main.py --card --publish

# 方式二：APScheduler 常驻定时
python3 main.py --schedule

# 方式三：手动立即执行一次完整任务
python3 main.py --run-now
```

### 场景二：仅生成卡片（不发布）

```bash
# 生成默认主题（科技=蓝色, 财经=红色）
python3 main.py --card

# 指定主题
python3 main.py --card --theme mint

# 卡片保存在 data/covers/ 目录
# - cover_*.png  钩子封面图
# - card_*.png   详情卡片图
# - card_*.txt   配套文案
# - hook_*.txt   发布标题
```

### 场景三：手动选择新闻发布

```bash
# 1. 查看热点列表
python3 main.py --list

# 2. 选择第3条 → AI 改写 → 生成封面图
python3 main.py --pick 3

# 3. 预览（在浏览器中检查，不自动发布）
python3 main.py --preview

# 4. 正式发布
python3 main.py --go
```

### 场景四：飞书通知配置

```bash
# 1. 测试 Webhook 是否正常
python3 main.py --notify-test

# 2. 自动创建飞书多维表格
python3 main.py --init-bitable
# 会自动创建表格并将 app_token / table_id 写入 .env

# 3. 之后每次 --run-now 或定时任务都会自动记录到表格
```

### 场景五：小红书首次登录

```bash
# 首次运行发布命令时会弹出浏览器，提示扫码登录
python3 main.py --card --publish

# 登录成功后，Cookie 自动保存到 xhs_auth/xhs_state.json
# 后续运行无需再次登录（Cookie 有效期内）
# 如果 Cookie 过期，删除 xhs_auth/ 目录重新登录即可
```

---

## 定时发布

### 方式一：macOS launchd（推荐）

适合 Mac 本地运行，即使终端关闭也能执行。

**1. 创建 plist 文件**

```bash
vi ~/Library/LaunchAgents/com.ainews.autopublish.plist
```

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.ainews.autopublish</string>

    <key>ProgramArguments</key>
    <array>
        <string>/bin/bash</string>
        <string>-c</string>
        <string>
cd /path/to/2026-ainews &amp;&amp;
mkdir -p logs &amp;&amp;
DATE=$(date +"%Y-%m-%d") &amp;&amp;
LOG="logs/publish_${DATE}.log" &amp;&amp;
echo "" >> "$LOG" &amp;&amp;
echo "======================================" >> "$LOG" &amp;&amp;
echo "🚀 定时发布开始: $(date '+%Y-%m-%d %H:%M:%S')" >> "$LOG" &amp;&amp;
echo "======================================" >> "$LOG" &amp;&amp;
export PATH="/usr/local/bin:/usr/bin:/bin:$PATH" &amp;&amp;
/usr/bin/python3 -u main.py --card --publish >> "$LOG" 2>&amp;1 ;
EC=$? ;
if [ $EC -eq 0 ]; then echo "✅ 完成" >> "$LOG"; else echo "❌ 失败 (exit: $EC)" >> "$LOG"; fi ;
find logs -name "publish_*.log" -mtime +30 -delete 2>/dev/null ;
exit $EC
        </string>
    </array>

    <!-- 每天 8:00 / 11:30 / 18:00 触发 -->
    <key>StartCalendarInterval</key>
    <array>
        <dict><key>Hour</key><integer>8</integer><key>Minute</key><integer>0</integer></dict>
        <dict><key>Hour</key><integer>11</integer><key>Minute</key><integer>30</integer></dict>
        <dict><key>Hour</key><integer>18</integer><key>Minute</key><integer>0</integer></dict>
    </array>

    <key>WorkingDirectory</key>
    <string>/path/to/2026-ainews</string>

    <key>StandardOutPath</key>
    <string>/path/to/2026-ainews/logs/launchd_stdout.log</string>
    <key>StandardErrorPath</key>
    <string>/path/to/2026-ainews/logs/launchd_stderr.log</string>
</dict>
</plist>
```

> ⚠️ 将 `/path/to/2026-ainews` 替换为实际项目路径。

**2. 加载 plist**

```bash
launchctl load ~/Library/LaunchAgents/com.ainews.autopublish.plist
```

**3. 管理命令**

```bash
# 查看状态
launchctl list | grep ainews

# 卸载（暂停）
launchctl unload ~/Library/LaunchAgents/com.ainews.autopublish.plist

# 重新加载（修改 plist 后）
launchctl unload ~/Library/LaunchAgents/com.ainews.autopublish.plist
launchctl load ~/Library/LaunchAgents/com.ainews.autopublish.plist
```

### 方式二：APScheduler 常驻进程

```bash
# 前台运行（终端关闭即停止）
python3 main.py --schedule

# 后台运行（推荐配合 nohup 或 screen）
nohup python3 main.py --schedule > logs/scheduler.log 2>&1 &
```

### 方式三：Linux crontab

```bash
crontab -e

# 添加以下行（每天 8:00 / 11:30 / 18:00）
0 8 * * *   cd /path/to/2026-ainews && /usr/bin/python3 main.py --card --publish >> logs/publish_$(date +\%Y-\%m-\%d).log 2>&1
30 11 * * * cd /path/to/2026-ainews && /usr/bin/python3 main.py --card --publish >> logs/publish_$(date +\%Y-\%m-\%d).log 2>&1
0 18 * * *  cd /path/to/2026-ainews && /usr/bin/python3 main.py --card --publish >> logs/publish_$(date +\%Y-\%m-\%d).log 2>&1
```

### 方式四：Shell 脚本

项目提供了 `auto_publish.sh` 便捷脚本：

```bash
# 单次执行（完整任务：采集+发布+飞书通知）
./auto_publish.sh

# 常驻模式（APScheduler 定时调度）
./auto_publish.sh --schedule
```

---

## 项目结构

```
2026-ainews/
├── main.py                     # 🎯 主入口（流程编排 + 命令行路由）
├── config/
│   └── config.yaml             # 配置文件（采集源/筛选规则/卡片参数）
├── .env                        # 环境变量（API 密钥，不要提交到 Git）
├── requirements.txt            # Python 依赖
├── auto_publish.sh             # 便捷发布脚本
│
├── src/                        # 源码
│   ├── crawlers/               # 📡 采集层（15 个新闻源爬虫）
│   │   ├── base.py             #    基类 + NewsItem 数据结构
│   │   ├── sina_finance.py     #    新浪财经
│   │   ├── stock_finance.py    #    A股快评 + 资金流向 + 黄金行情
│   │   ├── tech36kr.py         #    36Kr + IT之家 + 量子位
│   │   ├── tencent.py          #    腾讯新闻热搜
│   │   ├── weibo.py            #    微博热搜
│   │   ├── douyin.py           #    抖音热榜
│   │   ├── peoples_daily.py    #    人民日报
│   │   ├── cctv.py             #    新闻联播
│   │   ├── pengpai.py          #    澎湃新闻
│   │   ├── wsj.py              #    华尔街日报
│   │   ├── xiaohongshu_hot.py  #    小红书热搜
│   │   └── baidu.py            #    百度热搜（已停用）
│   │
│   ├── processor/              # 🧹 处理层（筛选/过滤/去重）
│   │   ├── dedup.py            #    多维度去重（标题相似度 + 关键词重叠）
│   │   ├── filter.py           #    关键词过滤（包含/排除）
│   │   ├── sensitive_filter.py #    敏感话题过滤（关键词 + 正则 + 发布前审查）
│   │   ├── ai_filter.py        #    AI 多维度评分筛选
│   │   └── quality_checker.py  #    AI 生成内容质量检查器
│   │
│   ├── generator/              # 🎨 生成层（卡片/封面/改写）
│   │   ├── card.py             #    知识卡片生成器（HTML→截图，双图策略）
│   │   ├── cover.py            #    AI 封面图生成（火山引擎 + Pillow 排版）
│   │   ├── rewriter.py         #    AI 内容改写（小红书风格）
│   │   └── image_checker.py    #    图片文字质量检查（视觉模型 OCR）
│   │
│   ├── publisher/              # 📤 发布层
│   │   └── xiaohongshu.py      #    小红书自动发布（Playwright）
│   │
│   ├── notifier/               # 🔔 通知层
│   │   └── feishu.py           #    飞书 Webhook + 多维表格记录
│   │
│   ├── storage/                # 💾 存储层
│   │   └── database.py         #    SQLite 数据库（新闻入库/去重/状态管理）
│   │
│   └── scheduler.py            # ⏰ 旧版调度器（已迁移到 main.py）
│
├── data/                       # 运行时数据（自动创建）
│   ├── ainews.db               #    SQLite 数据库
│   ├── covers/                 #    生成的卡片图片 + 文案
│   └── debug_*.png             #    调试截图
│
├── xhs_auth/                   # 小红书登录态（自动创建）
│   └── xhs_state.json          #    浏览器 Cookie
│
├── logs/                       # 运行日志（自动创建）
│   ├── publish_YYYY-MM-DD.log  #    每日发布日志
│   ├── launchd_stdout.log      #    launchd 标准输出
│   └── launchd_stderr.log      #    launchd 标准错误
│
└── templates/                  # 模板目录（预留）
```

---

## 模块详解

### 采集层 (`src/crawlers/`)

所有爬虫继承 `BaseCrawler` 基类，实现统一的 `crawl()` 接口：

```python
class BaseCrawler:
    async def fetch(url) -> str         # GET 请求返回文本
    async def fetch_json(url) -> dict   # GET 请求返回 JSON
    async def crawl() -> list[NewsItem] # 子类实现：采集逻辑

@dataclass
class NewsItem:
    title: str          # 新闻标题
    summary: str        # 新闻摘要
    url: str            # 原文链接
    source: str         # 来源标识
    hot_score: int      # 热度分
    category: str       # 分类（tech/finance/...）
    crawled_at: str     # 采集时间
    image_url: str      # 配图 URL
```

**特色设计**：
- **A 股数据源**（`stock_finance.py`）：直接调用东方财富 API 获取实时行情数据，自动计算涨跌幅、资金流向
- **科技垂直源**（`tech36kr.py`）：内置 AI 关键词优先采集机制，OpenAI/大模型/芯片等 AI 相关新闻自动排前
- 所有源支持 `enabled: true/false` 和 `max_items` 配置

### 处理层 (`src/processor/`)

| 模块 | 功能 | 核心逻辑 |
|------|------|----------|
| `dedup.py` | 多维去重 | 标题相似度（SequenceMatcher ≥0.65）+ 关键词重叠度，按热度保留最高版本 |
| `filter.py` | 关键词过滤 | 包含/排除关键词匹配 |
| `sensitive_filter.py` | 敏感内容过滤 | 关键词黑名单（30+）+ 正则模式（10+）+ 发布前最终审查 |
| `ai_filter.py` | AI 评分筛选 | 4 维度加权评分（相关性 40% + 影响面 25% + 热点度 20% + 质量 15%） |
| `quality_checker.py` | 质量检查 | 本地快速校验（截断/标点/格式）+ AI 深度语义校验 + 钩子标题专项检查 |

### 生成层 (`src/generator/`)

| 模块 | 功能 | 技术方案 |
|------|------|----------|
| `card.py` | 知识卡片生成 | AI 总结 → HTML/CSS 渲染 → Playwright 截图 1080×1440 PNG |
| `cover.py` | AI 封面图生成 | LLM 生成提示词 → 火山引擎文生图 → Pillow 排版叠加 |
| `rewriter.py` | 内容改写 | DeepSeek 改写为小红书口语化风格 |
| `image_checker.py` | 图片质量检查 | 智谱 GLM-4V 提取文字 → DeepSeek 判断正确性（两步检测） |

### 核心流程图

```
--card --publish 完整流程：

  网络检测 (wait_for_network)
      ↓
  多源并行采集 (15 个源, asyncio.gather)
      ↓
  去重 (标题相似度 + 关键词重叠)
      ↓
  排除关键词过滤
      ↓
  敏感话题过滤 (关键词 + 正则)
      ↓
  保底内容提取 (财经数据/AI 关键词 → 必入选)
      ↓
  AI 多维度评分筛选 (剩余送评, top_n=12)
      ↓
  分类 (科技 / 财经 / 科技财经 / 其他)
      ↓
  ┌──────────────────────────┐
  │ 科技卡片 (≥3 条)         │
  │  AI 总结 → 质量检查      │
  │  → 敏感二次审查           │
  │  → 钩子封面 HTML 截图     │
  │  → 详情卡片 HTML 截图     │
  │  → 文案生成               │
  └──────────────────────────┘
  ┌──────────────────────────┐
  │ 财经卡片 (≥3 条)         │
  │  （同上流程）             │
  └──────────────────────────┘
      ↓
  Playwright 自动发布
  (上传图片 → 填标题/正文 → 选合集 → 点发布)
  科技笔记 → 财经笔记 → 各一篇
      ↓
  飞书通知 (Webhook + 多维表格)
```

---

## 部署建议

### 方案一：Mac 本地运行（个人使用推荐）

**适合**：个人博主、日常使用。

```
优点：Playwright GUI 可观察发布过程，登录简单（扫码）
缺点：需要电脑保持开机/不合盖
```

**注意事项**：
- 使用 `launchd` 定时触发而非 `--schedule` 常驻
- Mac 睡眠唤醒后 Wi-Fi 需要时间重连，程序内置了网络检测（最多等 3 分钟）
- 如果定时触发时 Mac 在合盖休眠，`launchd` 的 `MisfireGracePeriod` 会在开机后补执行
- **能耗设置**：建议关闭「合上盖子时睡眠」，或设置定时唤醒

### 方案二：Linux 服务器

**适合**：稳定长期运行、多人共用。

```bash
# 1. 服务器需要 X 虚拟显示（Playwright headless=False 需要）
# 如果能改为 headless=True，则不需要
apt install xvfb
Xvfb :99 -screen 0 1280x900x24 &
export DISPLAY=:99

# 2. 使用 systemd 管理
sudo cat > /etc/systemd/system/ainews.service << 'EOF'
[Unit]
Description=AI News Auto Publisher
After=network.target

[Service]
User=youruser
WorkingDirectory=/path/to/2026-ainews
ExecStart=/usr/bin/python3 main.py --schedule
Restart=always
RestartSec=60
Environment=DISPLAY=:99

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl enable ainews
sudo systemctl start ainews
```

**注意**：
- 小红书发布使用 `headless=False`（非无头模式），因为小红书对无头浏览器有检测
- 如需改为 `headless=True`，修改 `src/publisher/xiaohongshu.py` 中 `launch(headless=False)`
- 首次登录需要在有 GUI 的环境中扫码，获取 `xhs_auth/xhs_state.json` 后可迁移到服务器

### 方案三：Docker

```dockerfile
FROM python:3.11-slim

RUN apt-get update && apt-get install -y \
    wget xvfb fonts-noto-cjk fonts-noto-cjk-extra \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
RUN playwright install chromium --with-deps

COPY . .

# 使用 xvfb 运行（Playwright 需要虚拟显示）
CMD ["xvfb-run", "--auto-servernum", "python3", "main.py", "--schedule"]
```

```bash
# 构建镜像
docker build -t ainews .

# 运行（需要挂载 .env 和持久化数据目录）
docker run -d \
  --name ainews \
  --env-file .env \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/xhs_auth:/app/xhs_auth \
  -v $(pwd)/logs:/app/logs \
  ainews
```

> ⚠️ Docker 中首次运行仍需在 Mac/Linux GUI 环境中先扫码登录获取 `xhs_auth/xhs_state.json`，然后再迁移到 Docker。

### 安全建议

1. **`.env` 文件**不要提交到 Git，添加到 `.gitignore`
2. **`xhs_auth/`** 目录包含登录态 Cookie，不要公开分享
3. **API Key** 定期轮转，关注额度使用情况
4. **日志文件**可能包含敏感信息，定期清理（脚本内置 30 天自动清理）

---

## 常见问题

### Q: 小红书 Cookie 过期怎么办？

删除 `xhs_auth/` 目录后重新运行发布命令，系统会弹出浏览器要求扫码登录：

```bash
rm -rf xhs_auth/
python3 main.py --card --publish
```

### Q: AI 评分筛选门槛太高/太低？

修改 `config/config.yaml` 中的 `min_score`：

```yaml
filter:
  ai_filter:
    min_score: 5.0    # 降低门槛，保留更多新闻
    # min_score: 7.0  # 提高门槛，更严格筛选
```

### Q: 如何添加/禁用某个新闻源？

```yaml
crawlers:
  weibo:
    enabled: false    # 关闭微博采集
  tencent:
    enabled: true
    max_items: 20     # 增加采集数量
```

### Q: 定时发布时网络断开怎么办？

程序内置 Python 层面的网络检测机制：
- 启动后自动检测 3 个站点（百度/QQ/新浪财经）
- 每 5 秒重试一次，最多等 3 分钟
- 如果超时仍无网络，自动取消本次任务，并通过飞书通知告知失败
- **不会发布旧日期的卡片**

### Q: 采集失败但旧卡片被发布了？

这个问题已在代码中修复：`step_card()` 返回布尔值，失败时跳过发布，输出提示：

```
⚠️ 卡片生成失败或无新闻，跳过发布（不会发布旧卡片）
```

### Q: DeepSeek API 调用失败？

检查 `.env` 中的配置：
```bash
# 确认 API Key 是否正确
curl https://api.deepseek.com/v1/models \
  -H "Authorization: Bearer sk-your-key"
```

### Q: 卡片生成的图片在哪里？

所有生成的图片和文案都保存在 `data/covers/` 目录：

```
data/covers/
├── cover_20260310120000_科技.png   # 科技钩子封面
├── card_20260310120000_科技.png    # 科技详情卡片
├── card_20260310120000_科技.txt    # 科技配套文案
├── hook_20260310120000_科技.txt    # 科技发布标题
├── cover_20260310120000_财经.png   # 财经钩子封面
├── card_20260310120000_财经.png    # 财经详情卡片
├── card_20260310120000_财经.txt    # 财经配套文案
└── hook_20260310120000_财经.txt    # 财经发布标题
```

### Q: 如何切换卡片主题色？

```bash
python3 main.py --card --theme light   # 蓝色（科技感）
python3 main.py --card --theme warm    # 红色（财经感）
python3 main.py --card --theme mint    # 绿色（综合感）
```

自动模式下科技卡片默认 `light`，财经卡片默认 `warm`。

---

## 开源协议

本项目仅供学习交流使用。请遵守各数据源和平台的使用条款。
