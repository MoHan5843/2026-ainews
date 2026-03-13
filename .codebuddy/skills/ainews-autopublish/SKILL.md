---
name: ainews-autopublish
description: "AI新闻助手自动发布系统 Skill。用于新闻采集、AI筛选评分、知识卡片生成、小红书自动发布、飞书通知、热点雷达选题、记忆系统分析、定时任务管理、爬虫开发与调试。涵盖从多源新闻采集到自动发布的全链路自动化流程。触发关键词：新闻、采集、爬虫、卡片、小红书、发布、飞书、热点、选题、定时任务、AI筛选、龙虾、趋势分析、记忆系统。"
---

# AI新闻助手自动发布系统（ainews-autopublish）

## 概述

本 Skill 封装了「AI新闻助手」项目的完整知识体系和操作流程，用于自动化运营小红书科技/财经博主账号。
系统实现从新闻采集→AI筛选→卡片生成→自动发布→飞书通知的全链路闭环。

**项目根目录**: 工作区根目录（包含 `main.py`、`src/`、`config/` 等）

## 项目架构

完整的模块架构、文件说明和调用关系，参考 `references/architecture.md`。

## 核心工作流

### 流程一：每日定时自动发布（主流程）

```
网络检测 → 多源并行采集(15源) → 去重 → 关键词过滤 → 敏感词过滤
→ 保底内容提取 → AI多维度评分筛选 → 分类(科技/财经)
→ AI总结+卡片生成(HTML→截图) → 小红书自动发布 → 飞书通知 → 记忆记录
```

执行命令：
```bash
# 一键全流程（定时任务调用）
python3 main.py --card --publish

# 手动立即执行
python3 main.py --run-now

# 只生成不发布（预览）
python3 main.py --card
```

### 流程二：热点雷达选题

```
复用缓存/重新采集 → AI分析热点趋势 → 生成8个选题候选
→ 用户选择 → 生成专题卡片 → 发布
```

执行命令：
```bash
# 生成选题
python3 main.py --trend-radar

# 聚焦特定主题
python3 main.py --trend-radar --focus '龙虾能做什么'

# 选择第N个选题生成并发布
python3 main.py --trend-publish N

# 只预览不发布
python3 main.py --trend-publish N --preview
```

### 流程三：单条新闻处理

```bash
# 查看新闻列表
python3 main.py --list

# 选择第N条 → AI改写 → 生成封面图
python3 main.py --pick N

# 预览（填入浏览器但不发布）
python3 main.py --pick N --preview

# 正式发布
python3 main.py --pick N --go
```

## 命令行参数速查

| 命令 | 功能 |
|------|------|
| `--list` | 展示腾讯新闻热点列表 |
| `--pick N` | 选择第N条新闻处理 |
| `--preview` | 填入浏览器但不发布 |
| `--go` | 正式发布 |
| `--card` | 生成每日知识卡片 |
| `--card --publish` | 生成+发布+飞书通知 |
| `--card --theme warm` | 指定卡片配色(light/warm/mint) |
| `--card-publish` | 发布最新已生成的卡片 |
| `--run-now` | 立即执行完整定时任务 |
| `--schedule` | 启动 APScheduler 定时调度 |
| `--trend-radar` | 热点雷达生成选题 |
| `--trend-radar --focus 'X'` | 聚焦主题生成选题 |
| `--trend-radar --refresh` | 强制重新采集 |
| `--trend-publish N` | 选择选题生成卡片发布 |
| `--notify-test` | 测试飞书通知 |
| `--init-bitable` | 创建飞书多维表格 |
| `--memory-status [N]` | 查看记忆系统状态(近N天) |
| `--memory-report [日期]` | 生成AI运行报告 |
| `--memory-analyze [N]` | 长期偏好分析(近N天) |

## 开发操作指南

### 新增爬虫

参考 `references/crawler_dev_guide.md`，所有爬虫继承 `BaseCrawler`：

1. 在 `src/crawlers/` 创建新文件
2. 继承 `BaseCrawler`，实现 `crawl()` 方法
3. 在 `config/config.yaml` 的 `crawlers` 段添加开关
4. 在 `main.py` 的 `multi_source_crawl()` 中注册
5. 运行 `scripts/health_check.py` 验证

### AI筛选调优

AI筛选模块 `src/processor/ai_filter.py` 支持分批评分（每批20条），防止JSON截断。
调优参数：
- `min_score`: 最低通过分（默认6.0）
- `BATCH_SIZE`: 每批评分条数（默认20）
- `max_tokens`: AI返回上限（默认8000）
- 评分维度权重在 `FILTER_SYSTEM` prompt 中定义

### 卡片样式修改

卡片生成器 `src/generator/card.py` 使用 HTML/CSS 模板 + Playwright 截图。
修改样式时：
1. 找到 `CardGenerator` 类中的 HTML 模板字符串
2. 修改 CSS 样式或布局结构
3. 运行 `python3 main.py --card` 测试效果
4. 确认分辨率为 1080x1440

### 配置文件修改

参考 `references/config_reference.md` 了解所有配置项含义。
配置文件路径：`config/config.yaml`

### 定时任务管理

参考 `references/deployment_guide.md` 了解 launchd/crontab/Docker 部署方式。

运行状态检查脚本：`scripts/health_check.py`
快速诊断脚本：`scripts/quick_diagnose.sh`

## 常见问题排查

| 问题 | 排查方向 |
|------|----------|
| AI筛选JSON截断 | 检查 `BATCH_SIZE` 和 `max_tokens`，查看 `_extract_json_array` 修复日志 |
| 爬虫返回空数据 | 运行 `scripts/health_check.py` 检查各源状态 |
| 小红书发布失败 | 检查 `xhs_auth/xhs_state.json` Cookie是否过期 |
| 飞书通知失败 | 检查 `.env` 中 `FEISHU_WEBHOOK_URL` 配置 |
| 卡片生成空白 | 检查 Playwright 是否安装：`playwright install chromium` |
| 定时任务不执行 | 运行 `launchctl list \| grep ainews` 检查 |
| 网络检测超时 | 检查代理设置，`wait_for_network()` 最多等3分钟 |

## 版本信息

| 版本 | 特性 |
|------|------|
| v1 | 基础版本：2个crawler + AI筛选 + 卡片生成 + 小红书发布 |
| v2 | 稳定版：9个crawler + AI筛选分批修复 + 飞书通知 + 趋势雷达 + 敏感词过滤 + 质量检查 + 定时任务 |

## 依赖环境

- Python 3.9+
- Playwright + Chromium（卡片截图和小红书发布）
- DeepSeek API（AI筛选/总结/改写）
- 可选：智谱 GLM-4V（图片质量检查）、火山引擎（文生图）、飞书 API
