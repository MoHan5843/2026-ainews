# 部署指南

## 方式一：macOS launchd（推荐，当前使用）

### plist 配置文件

路径：`~/Library/LaunchAgents/com.sannity.ainews.autopublish.plist`

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.sannity.ainews.autopublish</string>

    <key>ProgramArguments</key>
    <array>
        <string>/usr/bin/env</string>
        <string>bash</string>
        <string>/Users/sannity/Desktop/2026-ainews/auto_publish.sh</string>
    </array>

    <key>StartCalendarInterval</key>
    <array>
        <dict>
            <key>Hour</key><integer>8</integer>
            <key>Minute</key><integer>0</integer>
        </dict>
        <dict>
            <key>Hour</key><integer>11</integer>
            <key>Minute</key><integer>30</integer>
        </dict>
        <dict>
            <key>Hour</key><integer>18</integer>
            <key>Minute</key><integer>0</integer>
        </dict>
    </array>

    <key>WorkingDirectory</key>
    <string>/Users/sannity/Desktop/2026-ainews</string>

    <key>StandardOutPath</key>
    <string>/Users/sannity/Desktop/2026-ainews/logs/launchd_stdout.log</string>
    <key>StandardErrorPath</key>
    <string>/Users/sannity/Desktop/2026-ainews/logs/launchd_stderr.log</string>

    <key>RunAtLoad</key>
    <false/>
</dict>
</plist>
```

### 管理命令

```bash
# 加载定时任务
launchctl load ~/Library/LaunchAgents/com.sannity.ainews.autopublish.plist

# 卸载定时任务
launchctl unload ~/Library/LaunchAgents/com.sannity.ainews.autopublish.plist

# 查看运行状态
launchctl list | grep ainews

# 手动触发一次
launchctl start com.sannity.ainews.autopublish
```

## 方式二：APScheduler 内置调度

```bash
# 启动常驻调度进程
python3 main.py --schedule
```

在 `config/config.yaml` 的 `scheduler.times` 配置执行时间点。
适合 Linux 服务器或不想配置 launchd 的场景。

## 方式三：crontab

```bash
crontab -e

# 添加以下内容
0 8 * * * cd /Users/sannity/Desktop/2026-ainews && bash auto_publish.sh >> logs/cron.log 2>&1
30 11 * * * cd /Users/sannity/Desktop/2026-ainews && bash auto_publish.sh >> logs/cron.log 2>&1
0 18 * * * cd /Users/sannity/Desktop/2026-ainews && bash auto_publish.sh >> logs/cron.log 2>&1
```

## 首次部署检查清单

1. **Python 环境**
   ```bash
   python3 --version  # 需要 3.9+
   pip3 install -r requirements.txt
   ```

2. **Playwright 浏览器**
   ```bash
   playwright install chromium
   ```

3. **环境变量**
   ```bash
   cp .env.example .env
   # 编辑 .env 填入 API 密钥
   ```

4. **小红书登录**
   ```bash
   python3 main.py --list  # 第一次运行会弹出浏览器让你扫码登录
   ```

5. **测试运行**
   ```bash
   python3 main.py --card           # 测试卡片生成
   python3 main.py --notify-test    # 测试飞书通知
   ```

6. **启动定时任务**
   ```bash
   launchctl load ~/Library/LaunchAgents/com.sannity.ainews.autopublish.plist
   ```

## 日志说明

| 文件 | 内容 |
|------|------|
| `logs/publish_YYYY-MM-DD.log` | 每日发布日志（主要查看） |
| `logs/launchd_stdout.log` | launchd 标准输出 |
| `logs/launchd_stderr.log` | launchd 错误输出 |

## 健康检查

运行 Skill 自带的健康检查脚本：

```bash
python3 .codebuddy/skills/ainews-autopublish/scripts/health_check.py
```

检查项目：
- Python 环境和依赖
- API 密钥配置
- 各爬虫源连通性
- Playwright 浏览器
- 定时任务状态
- 最近发布日志
