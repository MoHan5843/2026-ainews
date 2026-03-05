"""定时调度"""

import asyncio
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from main import run_pipeline, load_config


def start_scheduler():
    """启动定时调度"""
    config = load_config()
    sc = config.get("scheduler", {})
    interval_hours = sc.get("crawl_interval", 4)

    scheduler = AsyncIOScheduler()

    scheduler.add_job(
        run_pipeline,
        trigger="interval",
        hours=interval_hours,
        kwargs={"publish": True},
        id="news_pipeline",
        name="热点新闻采集发布",
        max_instances=1,
    )

    # 启动时立即执行一次
    scheduler.add_job(
        run_pipeline,
        trigger="date",
        kwargs={"publish": True},
        id="news_pipeline_init",
        name="首次执行",
    )

    scheduler.start()
    print(f"⏰ 定时任务已启动，每 {interval_hours} 小时执行一次")
    print("按 Ctrl+C 停止\n")

    try:
        asyncio.get_event_loop().run_forever()
    except (KeyboardInterrupt, SystemExit):
        scheduler.shutdown()
        print("\n定时任务已停止")


if __name__ == "__main__":
    start_scheduler()
