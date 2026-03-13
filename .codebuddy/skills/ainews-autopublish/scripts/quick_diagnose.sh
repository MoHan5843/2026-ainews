#!/usr/bin/env bash
# AI新闻助手 快速诊断脚本
# 用法: bash .codebuddy/skills/ainews-autopublish/scripts/quick_diagnose.sh

set -euo pipefail

# 查找项目根目录
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# 从 .codebuddy/skills/ainews-autopublish/scripts/ 向上 4 层
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../../.." && pwd)"

if [ ! -f "$PROJECT_ROOT/main.py" ]; then
    echo "❌ 无法找到项目根目录"
    exit 1
fi

cd "$PROJECT_ROOT"

echo ""
echo "🔍 AI新闻助手 快速诊断"
echo "   项目路径: $PROJECT_ROOT"
echo "======================================================="
echo ""

# 1. Git 版本信息
echo "📌 [Git 版本]"
git --no-pager log --oneline --decorate -3 2>/dev/null || echo "  ⚠️ 非 Git 仓库"
echo ""

# 2. 当前 Tag
echo "🏷️  [版本标签]"
git tag -l -n1 2>/dev/null || echo "  无标签"
echo ""

# 3. 定时任务状态
echo "⏰ [定时任务]"
launchctl list 2>/dev/null | grep ainews || echo "  ⚠️ 未找到 ainews 定时任务"
echo ""

# 4. 最近日志
echo "📋 [最近发布日志]"
ls -lh logs/publish_*.log 2>/dev/null | tail -5 || echo "  无日志"
echo ""

# 5. 今天的日志摘要
TODAY=$(date +%Y-%m-%d)
LOG_FILE="logs/publish_${TODAY}.log"
if [ -f "$LOG_FILE" ]; then
    echo "📄 [今日日志: $LOG_FILE]"
    echo "  文件大小: $(wc -c < "$LOG_FILE") bytes"
    echo "  成功标记: $(grep -c "✅" "$LOG_FILE" 2>/dev/null || echo 0) 个"
    echo "  失败标记: $(grep -c "❌" "$LOG_FILE" 2>/dev/null || echo 0) 个"
    echo "  警告标记: $(grep -c "⚠️" "$LOG_FILE" 2>/dev/null || echo 0) 个"
else
    echo "📄 [今日无发布日志]"
fi
echo ""

# 6. 磁盘空间
echo "💾 [数据目录]"
if [ -d "data" ]; then
    echo "  data/ 总大小: $(du -sh data 2>/dev/null | cut -f1)"
    echo "  卡片图片数: $(ls data/covers/*.png 2>/dev/null | wc -l | tr -d ' ') 张"
    echo "  数据库大小: $(ls -lh data/ainews.db 2>/dev/null | awk '{print $5}')"
else
    echo "  data/ 目录不存在"
fi
echo ""

# 7. 进程检查
echo "🔄 [相关进程]"
ps aux | grep -E "main.py|auto_publish" | grep -v grep || echo "  无运行中的进程"
echo ""

echo "======================================================="
echo "✅ 诊断完成"
echo ""
