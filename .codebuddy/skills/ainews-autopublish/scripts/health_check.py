#!/usr/bin/env python3
"""AI新闻助手 健康检查脚本

检查项目运行环境是否就绪：
- Python 版本和依赖
- 环境变量/API 密钥配置
- 各新闻源连通性
- Playwright 浏览器
- 定时任务状态
- 最近发布日志
"""

import asyncio
import importlib
import os
import subprocess
import sys
from pathlib import Path


def find_project_root() -> Path:
    """从当前脚本位置向上查找项目根目录（包含 main.py 的目录）"""
    current = Path(__file__).resolve()
    for parent in [current] + list(current.parents):
        if (parent / "main.py").exists() and (parent / "src").exists():
            return parent
    # 兜底：尝试 cwd
    cwd = Path.cwd()
    if (cwd / "main.py").exists():
        return cwd
    print("❌ 无法找到项目根目录（包含 main.py 的目录）")
    sys.exit(1)


def check_python_version():
    """检查 Python 版本"""
    v = sys.version_info
    if v.major >= 3 and v.minor >= 9:
        print(f"  ✅ Python {v.major}.{v.minor}.{v.micro}")
    else:
        print(f"  ❌ Python {v.major}.{v.minor}.{v.micro} — 需要 3.9+")


def check_dependencies(project_root: Path):
    """检查 pip 依赖"""
    req_file = project_root / "requirements.txt"
    if not req_file.exists():
        print("  ⚠️ requirements.txt 不存在")
        return

    missing = []
    packages = {
        "httpx": "httpx",
        "openai": "openai",
        "PIL": "Pillow",
        "playwright": "playwright",
        "apscheduler": "APScheduler",
        "yaml": "PyYAML",
        "dotenv": "python-dotenv",
        "feedparser": "feedparser",
        "parsel": "parsel",
    }

    for module, pkg_name in packages.items():
        try:
            importlib.import_module(module)
            print(f"  ✅ {pkg_name}")
        except ImportError:
            print(f"  ❌ {pkg_name} — 未安装")
            missing.append(pkg_name)

    if missing:
        print(f"\n  💡 安装缺失依赖: pip3 install {' '.join(missing)}")


def check_env_vars(project_root: Path):
    """检查环境变量"""
    env_file = project_root / ".env"
    if not env_file.exists():
        print("  ❌ .env 文件不存在 — 运行 cp .env.example .env 并填入密钥")
        return

    # 加载 .env
    try:
        from dotenv import load_dotenv
        load_dotenv(env_file)
    except ImportError:
        pass

    required = {
        "OPENAI_API_KEY": "DeepSeek API Key",
        "OPENAI_BASE_URL": "API Base URL",
    }
    optional = {
        "OPENAI_MODEL": "模型名",
        "ZHIPU_API_KEY": "智谱 GLM-4V（图片质检）",
        "FEISHU_WEBHOOK_URL": "飞书 Webhook",
        "FEISHU_APP_ID": "飞书应用 ID",
        "VOLC_ACCESS_KEY": "火山引擎（文生图）",
    }

    for key, desc in required.items():
        val = os.getenv(key, "")
        if val:
            masked = val[:8] + "..." if len(val) > 10 else val
            print(f"  ✅ {key} = {masked} ({desc})")
        else:
            print(f"  ❌ {key} — 未配置（{desc}）")

    for key, desc in optional.items():
        val = os.getenv(key, "")
        if val:
            print(f"  ✅ {key} ({desc})")
        else:
            print(f"  ⚪ {key} — 未配置（{desc}，可选）")


def check_playwright():
    """检查 Playwright 浏览器"""
    try:
        result = subprocess.run(
            ["playwright", "install", "--dry-run", "chromium"],
            capture_output=True, text=True, timeout=10
        )
        # dry-run 不一定支持，尝试另一种检查方式
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            browser.close()
            print("  ✅ Playwright Chromium 可用")
    except Exception as e:
        print(f"  ❌ Playwright Chromium 不可用: {e}")
        print("  💡 修复: playwright install chromium")


def check_launchd():
    """检查 macOS launchd 定时任务"""
    if sys.platform != "darwin":
        print("  ⚪ 非 macOS，跳过 launchd 检查")
        return

    try:
        result = subprocess.run(
            ["launchctl", "list"],
            capture_output=True, text=True, timeout=5
        )
        if "ainews" in result.stdout:
            for line in result.stdout.strip().split("\n"):
                if "ainews" in line:
                    parts = line.split("\t")
                    pid = parts[0] if len(parts) > 0 else "-"
                    status = parts[1] if len(parts) > 1 else "-"
                    name = parts[2] if len(parts) > 2 else "-"
                    print(f"  ✅ {name} (PID: {pid}, 状态码: {status})")
        else:
            print("  ⚠️ 未找到 ainews 定时任务")
            print("  💡 加载: launchctl load ~/Library/LaunchAgents/com.sannity.ainews.autopublish.plist")
    except Exception as e:
        print(f"  ⚠️ 无法检查 launchd: {e}")


def check_recent_logs(project_root: Path):
    """检查最近的发布日志"""
    logs_dir = project_root / "logs"
    if not logs_dir.exists():
        print("  ⚪ logs 目录不存在")
        return

    publish_logs = sorted(logs_dir.glob("publish_*.log"), reverse=True)
    if not publish_logs:
        print("  ⚪ 没有发布日志")
        return

    for log_file in publish_logs[:3]:
        size = log_file.stat().st_size
        name = log_file.name
        # 检查是否有成功标记
        content = log_file.read_text(encoding="utf-8", errors="ignore")
        if "✅ 完成" in content or "发布成功" in content:
            status = "✅"
        elif "❌" in content or "失败" in content:
            status = "⚠️"
        else:
            status = "🔄"
        print(f"  {status} {name} ({size} bytes)")


async def check_crawlers_connectivity(project_root: Path):
    """快速测试几个关键爬虫的连通性"""
    sys.path.insert(0, str(project_root))

    test_urls = {
        "新浪财经": "https://feed.mix.sina.com.cn/api/roll/get?pageid=153&lid=2509&k=&num=5",
        "腾讯新闻": "https://i.news.qq.com/trpc.qqnews_web.kv_srv.kv_srv_http_proxy/list?sub_srv_id=24hours&srv_id=pc&offset=0&limit=5",
        "36Kr": "https://gateway.36kr.com/api/mis/nav/home/nav/rank/hot",
    }

    try:
        import httpx
        async with httpx.AsyncClient(timeout=10.0) as client:
            for name, url in test_urls.items():
                try:
                    resp = await client.get(url, headers={"User-Agent": "Mozilla/5.0"})
                    if resp.status_code == 200:
                        print(f"  ✅ {name} — HTTP 200")
                    else:
                        print(f"  ⚠️ {name} — HTTP {resp.status_code}")
                except Exception as e:
                    print(f"  ❌ {name} — {e}")
    except ImportError:
        print("  ⚠️ httpx 未安装，跳过连通性检查")


def main():
    project_root = find_project_root()
    print(f"\n🏥 AI新闻助手 健康检查")
    print(f"   项目路径: {project_root}")
    print(f"{'=' * 55}\n")

    print("📦 [1/6] Python 环境")
    check_python_version()
    print()

    print("📚 [2/6] 依赖检查")
    check_dependencies(project_root)
    print()

    print("🔑 [3/6] 环境变量")
    check_env_vars(project_root)
    print()

    print("🌐 [4/6] 新闻源连通性")
    asyncio.run(check_crawlers_connectivity(project_root))
    print()

    print("🎭 [5/6] Playwright 浏览器")
    check_playwright()
    print()

    print("⏰ [6/6] 定时任务")
    check_launchd()
    print()

    print("📋 最近发布日志")
    check_recent_logs(project_root)
    print()

    print(f"{'=' * 55}")
    print("✅ 健康检查完成\n")


if __name__ == "__main__":
    main()
