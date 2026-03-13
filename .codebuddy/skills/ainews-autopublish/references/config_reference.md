# 配置参考文档

## config/config.yaml 完整结构

### crawlers（采集源配置）

```yaml
crawlers:
  tencent:
    enabled: true           # 是否启用
    max_items: 15            # 最多采集条数
  sina_finance:
    enabled: true
    max_items: 20
  peoples_daily:
    enabled: true
    max_items: 10
  pengpai:
    enabled: true
    max_items: 15
  wsj:
    enabled: true
    max_items: 10
  weibo:
    enabled: true
    max_items: 15
  douyin:
    enabled: true
    max_items: 10
  xiaohongshu_hot:
    enabled: true
    max_items: 10
  cctv:
    enabled: true
    max_items: 10
  tech36kr:
    enabled: true
    max_items: 15
  ithome:
    enabled: true
    max_items: 10
  quantumbit:
    enabled: true
    max_items: 10
  astock:
    enabled: true
    max_items: 10
  northsouth_fund:
    enabled: true
    max_items: 5
  gold_price:
    enabled: true
    max_items: 5
  baidu:
    enabled: false           # 已停用
    max_items: 15
```

### filter（筛选配置）

```yaml
filter:
  exclude_keywords:
    - 广告
    - 推广
    - 综艺
    - 八卦
    - 娱乐圈
  min_score: 6.0             # AI筛选最低分
```

### card（卡片生成配置）

```yaml
card:
  max_items_per_card: 6      # 每张卡片最多新闻条数
  min_items_per_card: 3      # 低于此数跳过生成
  theme: warm                # 配色方案：light/warm/mint
  width: 1080                # 卡片宽度
  height: 1440               # 卡片高度
```

### ai（AI模型配置）

```yaml
ai:
  model: deepseek-chat
  temperature: 0.7
  max_tokens: 4000
```

### publisher（发布配置）

```yaml
publisher:
  platform: xiaohongshu
  daily_limit: 2             # 每日最多发布篇数
  interval: 7200             # 两篇之间间隔秒数
  collection: 每日热点快讯    # 小红书合集名
  headless: false            # 浏览器是否无头模式
```

### scheduler（定时任务配置）

```yaml
scheduler:
  times:
    - "08:00"
    - "11:30"
    - "18:00"
```

### feishu（飞书通知配置）

```yaml
feishu:
  enabled: true
  notify_on_success: true
  notify_on_failure: true
  bitable:
    enabled: true
    collection_name: AI新闻助手运营记录
```

### database（数据库配置）

```yaml
database:
  path: data/ainews.db
```

## .env 环境变量

| 变量名 | 用途 | 必需 |
|--------|------|------|
| `OPENAI_API_KEY` | DeepSeek API Key | ✅ 必填 |
| `OPENAI_BASE_URL` | `https://api.deepseek.com` | ✅ 必填 |
| `OPENAI_MODEL` | `deepseek-chat` | ✅ 必填 |
| `ZHIPU_API_KEY` | 智谱 GLM-4V（图片质检） | 可选 |
| `VOLC_ACCESS_KEY` | 火山引擎 Access Key（文生图） | 可选 |
| `VOLC_SECRET_KEY` | 火山引擎 Secret Key | 可选 |
| `FEISHU_WEBHOOK_URL` | 飞书群机器人 Webhook URL | 可选 |
| `FEISHU_APP_ID` | 飞书应用 App ID（多维表格） | 可选 |
| `FEISHU_APP_SECRET` | 飞书应用 Secret | 可选 |
| `FEISHU_BITABLE_APP_TOKEN` | 飞书多维表格 Token | 自动填入 |
| `FEISHU_BITABLE_TABLE_ID` | 飞书表格 ID | 自动填入 |
