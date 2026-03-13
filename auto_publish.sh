#!/bin/bash
# ============================================================
# 每日自动发布脚本
#
# 两种运行方式：
#   1. ./auto_publish.sh --schedule   # 常驻进程，APScheduler 定时执行（推荐）
#   2. ./auto_publish.sh              # 单次执行（由 launchd/crontab 调用）
# ============================================================

# 项目根目录（绝对路径）
PROJECT_DIR="/Users/sannity/Desktop/2026-ainews"

# 日志目录
LOG_DIR="${PROJECT_DIR}/logs"
mkdir -p "${LOG_DIR}"

# 日志文件（按日期滚动）
DATE=$(date +"%Y-%m-%d")
LOG_FILE="${LOG_DIR}/publish_${DATE}.log"

# 记录开始时间
echo "" >> "${LOG_FILE}"
echo "========================================" >> "${LOG_FILE}"
echo "🚀 定时发布开始: $(date '+%Y-%m-%d %H:%M:%S')" >> "${LOG_FILE}"
echo "========================================" >> "${LOG_FILE}"

# 切换到项目目录
cd "${PROJECT_DIR}" || {
    echo "❌ 无法进入项目目录: ${PROJECT_DIR}" >> "${LOG_FILE}"
    exit 1
}

# 加载环境变量（PATH + .env）
export PATH="/usr/local/opt/python/libexec/bin:/Users/sannity/Library/Python/3.9/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$PATH"

# 判断运行模式
if [ "$1" = "--schedule" ]; then
    # 常驻模式：APScheduler 定时调度（每日 8:00 / 11:30 / 18:00）
    echo "⏰ 启动定时调度模式..." >> "${LOG_FILE}"
    /usr/bin/python3 main.py --schedule >> "${LOG_FILE}" 2>&1
else
    # 单次模式：立即执行一次完整任务（采集+生成+发布+飞书通知）
    echo "🔄 单次执行模式..." >> "${LOG_FILE}"
    /usr/bin/python3 main.py --run-now >> "${LOG_FILE}" 2>&1
fi

EXIT_CODE=$?

# 记录结果
echo "" >> "${LOG_FILE}"
if [ ${EXIT_CODE} -eq 0 ]; then
    echo "✅ 完成: $(date '+%Y-%m-%d %H:%M:%S')" >> "${LOG_FILE}"
else
    echo "❌ 失败 (exit code: ${EXIT_CODE}): $(date '+%Y-%m-%d %H:%M:%S')" >> "${LOG_FILE}"
fi
echo "========================================" >> "${LOG_FILE}"

# 清理超过 30 天的旧日志
find "${LOG_DIR}" -name "publish_*.log" -mtime +30 -delete 2>/dev/null

exit ${EXIT_CODE}
