#!/usr/bin/env bash
# AI新闻助手 一键环境安装脚本
# 用法: bash .codebuddy/skills/ainews-autopublish/scripts/setup.sh

set -euo pipefail

# 查找项目根目录
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../../.." && pwd)"

if [ ! -f "$PROJECT_ROOT/main.py" ]; then
    echo "❌ 无法找到项目根目录"
    exit 1
fi

cd "$PROJECT_ROOT"

echo ""
echo "🚀 AI新闻助手 环境安装"
echo "======================================================="
echo ""

# 1. 检查 Python
echo "📦 [1/5] 检查 Python..."
python3 --version || {
    echo "❌ 未安装 Python3"
    exit 1
}
echo ""

# 2. 安装依赖
echo "📚 [2/5] 安装 Python 依赖..."
pip3 install -r requirements.txt
echo ""

# 3. 安装 Playwright 浏览器
echo "🎭 [3/5] 安装 Playwright Chromium..."
playwright install chromium
echo ""

# 4. 配置 .env
echo "🔑 [4/5] 配置环境变量..."
if [ ! -f ".env" ]; then
    cp .env.example .env
    echo "  ✅ 已创建 .env（从 .env.example 复制）"
    echo "  ⚠️ 请编辑 .env 填入你的 API 密钥"
else
    echo "  ✅ .env 已存在"
fi
echo ""

# 5. 创建必要目录
echo "📁 [5/5] 创建数据目录..."
mkdir -p data/covers data/trend_cache logs xhs_auth templates
echo "  ✅ 目录创建完成"
echo ""

echo "======================================================="
echo "✅ 环境安装完成！"
echo ""
echo "下一步："
echo "  1. 编辑 .env 填入 API 密钥"
echo "  2. 运行 python3 main.py --list 测试（首次需扫码登录小红书）"
echo "  3. 运行 python3 main.py --card 测试卡片生成"
echo ""
