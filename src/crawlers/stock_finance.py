"""A 股快评 + 资金流向 + 北向/南向资金 + 黄金价格 采集器

专门采集财经实时数据，补齐财经类卡片的核心内容：
1. A 股大盘快评（上证/深证/创业板涨跌）
2. 板块资金流向（哪些板块资金流入/流出）
3. 北向资金（沪股通/深股通）和南向资金（港股通）动态
4. 黄金价格（现货黄金/COMEX 黄金/上海金）
5. 大宗商品期货（原油/铜/铁矿石等）
"""

import re
from datetime import datetime
from src.crawlers.base import BaseCrawler, NewsItem


class AStockCrawler(BaseCrawler):
    """A 股大盘快评 + 板块资金流向

    数据源：
    - 东方财富大盘指数 API
    - 东方财富板块资金流向 API
    - 新浪财经 A 股快讯
    """

    SOURCE_NAME = "A股快评"

    # 东方财富 - 大盘实时行情（上证/深证/创业板）
    INDEX_URL = (
        "https://push2.eastmoney.com/api/qt/ulist.np/get?"
        "fltt=2&secids=1.000001,0.399001,0.399006&fields=f2,f3,f4,f12,f14"
    )
    # 东方财富 - 板块资金流向
    SECTOR_FLOW_URL = (
        "https://push2.eastmoney.com/api/qt/clist/get?"
        "fid=f62&po=1&pz={count}&pn=1&np=1&fltt=2"
        "&fs=m:90+t:2&fields=f12,f14,f62,f184,f66,f69,f72,f75,f78,f81"
    )
    # 新浪财经 A 股频道快讯
    SINA_STOCK_URL = (
        "https://feed.mix.sina.com.cn/api/roll/get"
        "?pageid=153&lid=2517&num={count}&page=1"
    )

    async def crawl(self) -> list[NewsItem]:
        items = []

        # ── 1. A 股大盘指数行情 ──
        try:
            data = await self.fetch_json(self.INDEX_URL)
            if data and data.get("data"):
                diff = data["data"].get("diff", [])
                index_parts = []
                for idx in diff:
                    name = idx.get("f14", "")
                    price = idx.get("f2", 0)
                    change_pct = idx.get("f3", 0)
                    change_pts = idx.get("f4", 0)

                    if price and name:
                        arrow = "↑" if change_pct > 0 else "↓" if change_pct < 0 else "→"
                        color = "红" if change_pct > 0 else "绿" if change_pct < 0 else "平"
                        index_parts.append(f"{name} {price}（{arrow}{abs(change_pct):.2f}%）")

                if index_parts:
                    today = datetime.now().strftime("%m月%d日")
                    summary_text = "、".join(index_parts)

                    # 判断整体情绪
                    avg_change = sum(
                        idx.get("f3", 0) for idx in diff if idx.get("f3") is not None
                    ) / max(len(diff), 1)

                    if avg_change > 1:
                        mood = "大涨"
                    elif avg_change > 0:
                        mood = "小幅上涨"
                    elif avg_change > -1:
                        mood = "小幅回调"
                    else:
                        mood = "大跌"

                    items.append(NewsItem(
                        title=f"A股{today}收盘快评：三大指数{mood}",
                        summary=f"今日A股行情：{summary_text}",
                        url="https://finance.eastmoney.com/",
                        source=self.SOURCE_NAME,
                        category="finance",
                    ))
        except Exception as e:
            print(f"[{self.SOURCE_NAME}] 大盘指数获取异常: {e}")

        # ── 2. 板块资金流向（TOP5 流入/流出） ──
        try:
            data = await self.fetch_json(self.SECTOR_FLOW_URL.format(count=20))
            if data and data.get("data"):
                diff = data["data"].get("diff", [])
                if diff:
                    # 按主力净流入排序
                    inflow_sectors = []
                    outflow_sectors = []

                    for sector in diff:
                        name = sector.get("f14", "")
                        main_flow = sector.get("f62", 0)  # 主力净流入
                        if not name:
                            continue

                        flow_yi = main_flow / 100000000  # 转亿元
                        if main_flow > 0:
                            inflow_sectors.append(f"{name}（+{flow_yi:.1f}亿）")
                        else:
                            outflow_sectors.append(f"{name}（{flow_yi:.1f}亿）")

                    # 资金流入 TOP5
                    if inflow_sectors:
                        items.append(NewsItem(
                            title=f"资金流向：今日主力资金净流入板块 TOP5",
                            summary=f"主力资金流入板块：{'、'.join(inflow_sectors[:5])}",
                            url="https://data.eastmoney.com/bkzj/hy.html",
                            source="资金流向",
                            category="finance",
                        ))

                    # 资金流出 TOP5
                    if outflow_sectors:
                        items.append(NewsItem(
                            title=f"资金流向：今日主力资金净流出板块 TOP5",
                            summary=f"主力资金流出板块：{'、'.join(outflow_sectors[:5])}",
                            url="https://data.eastmoney.com/bkzj/hy.html",
                            source="资金流向",
                            category="finance",
                        ))
        except Exception as e:
            print(f"[{self.SOURCE_NAME}] 板块资金流向异常: {e}")

        # ── 3. 新浪财经 A 股快讯补充 ──
        try:
            data = await self.fetch_json(self.SINA_STOCK_URL.format(count=self.max_items))
            if data:
                result = data.get("result", {})
                if result.get("status", {}).get("code") == 0:
                    for news in result.get("data", []):
                        title = news.get("title", "").strip()
                        if not title:
                            continue
                        # 排除广告
                        if any(kw in title for kw in ["广告", "推广", "研报"]):
                            continue

                        intro = news.get("intro", "").strip()
                        url = news.get("url", "")

                        # 去重
                        if any(n.title == title for n in items):
                            continue

                        items.append(NewsItem(
                            title=title,
                            summary=intro,
                            url=url,
                            source="新浪A股",
                            category="finance",
                        ))

                        if len(items) >= self.max_items + 4:  # 前面已有行情+资金流向
                            break
        except Exception as e:
            print(f"[{self.SOURCE_NAME}] 新浪A股快讯异常: {e}")

        print(f"[{self.SOURCE_NAME}] 采集到 {len(items)} 条")
        return items


class NorthSouthFundCrawler(BaseCrawler):
    """北向资金（沪股通/深股通） + 南向资金（港股通）

    数据源：东方财富北向/南向资金 API (kamt.rtmin)
    注：kamtbs.wpt 已失效(404)，统一使用 kamt.rtmin 接口
    """

    SOURCE_NAME = "北向南向资金"

    # 北向/南向资金实时 API（包含 s2n 和 n2s 两个方向的数据）
    FUND_URL = (
        "https://push2.eastmoney.com/api/qt/kamt.rtmin/get?"
        "fields1=f1,f2,f3,f4&fields2=f51,f52,f53,f54,f55,f56"
    )

    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/131.0.0.0 Safari/537.36",
        "Accept": "*/*",
        "Referer": "https://data.eastmoney.com/",
    }

    def _parse_flow_list(self, flow_list: list) -> dict:
        """解析资金流向时序数据列表

        数据格式：['9:30,沪股通净流入,深股通净流入,北向合计净流入,剩余额度,0', ...]
        每条数据按逗号分隔：时间,沪股通值,深股通值,合计值,剩余额度,flags

        Returns:
            {"hgt": float, "sgt": float, "total": float} 单位：万元
        """
        if not flow_list or not isinstance(flow_list, list):
            return {}

        # 取最后一条有效数据
        for entry in reversed(flow_list):
            if not entry or not isinstance(entry, str):
                continue
            parts = entry.split(",")
            if len(parts) >= 4:
                try:
                    hgt = float(parts[1]) if parts[1] else 0
                    sgt = float(parts[2]) if parts[2] else 0
                    total = float(parts[3]) if parts[3] else 0
                    if total != 0 or hgt != 0 or sgt != 0:
                        return {"hgt": hgt, "sgt": sgt, "total": total}
                except (ValueError, IndexError):
                    continue
        return {}

    async def crawl(self) -> list[NewsItem]:
        items = []
        today = datetime.now().strftime("%m月%d日")

        try:
            data = await self.fetch_json(self.FUND_URL)
            if data and data.get("data"):
                d = data["data"]

                # ── 北向资金（s2n = South to North） ──
                s2n_list = d.get("s2n", [])
                s2n = self._parse_flow_list(s2n_list)
                if s2n:
                    total_yi = s2n["total"] / 10000  # 万元转亿元
                    arrow = "净流入" if total_yi > 0 else "净流出"
                    parts = [f"北向资金{arrow}{abs(total_yi):.2f}亿元"]

                    hgt_yi = s2n["hgt"] / 10000
                    sgt_yi = s2n["sgt"] / 10000
                    if hgt_yi != 0:
                        parts.append(f"沪股通{'净流入' if hgt_yi > 0 else '净流出'}{abs(hgt_yi):.2f}亿")
                    if sgt_yi != 0:
                        parts.append(f"深股通{'净流入' if sgt_yi > 0 else '净流出'}{abs(sgt_yi):.2f}亿")

                    items.append(NewsItem(
                        title=f"{today}北向资金动态：{parts[0]}",
                        summary="；".join(parts),
                        url="https://data.eastmoney.com/hsgt/index.html",
                        source=self.SOURCE_NAME,
                        category="finance",
                    ))

                # ── 南向资金（n2s = North to South） ──
                n2s_list = d.get("n2s", [])
                n2s = self._parse_flow_list(n2s_list)
                if n2s:
                    total_yi = n2s["total"] / 10000
                    arrow = "净流入" if total_yi > 0 else "净流出"
                    items.append(NewsItem(
                        title=f"{today}南向资金动态：港股通{arrow}{abs(total_yi):.2f}亿元",
                        summary=f"南向资金（港股通）今日{arrow}{abs(total_yi):.2f}亿元",
                        url="https://data.eastmoney.com/hsgt/index.html",
                        source=self.SOURCE_NAME,
                        category="finance",
                    ))
        except Exception as e:
            print(f"[{self.SOURCE_NAME}] 资金数据异常: {e}")

        # ── 备用：新浪财经北向资金新闻 ──
        if not items:
            try:
                sina_url = (
                    "https://feed.mix.sina.com.cn/api/roll/get"
                    "?pageid=153&lid=2516&k=%E5%8C%97%E5%90%91%E8%B5%84%E9%87%91&num=5&page=1"
                )
                data = await self.fetch_json(sina_url)
                if data:
                    result = data.get("result", {})
                    if result.get("status", {}).get("code") == 0:
                        for news in result.get("data", []):
                            title = news.get("title", "").strip()
                            if not title:
                                continue
                            fund_keywords = ["北向", "南向", "沪股通", "深股通", "港股通", "外资"]
                            if not any(kw in title for kw in fund_keywords):
                                continue
                            intro = news.get("intro", "").strip()
                            url = news.get("url", "")
                            items.append(NewsItem(
                                title=title,
                                summary=intro,
                                url=url,
                                source="北向南向资金",
                                category="finance",
                            ))
                            if len(items) >= 2:
                                break
            except Exception as e:
                print(f"[{self.SOURCE_NAME}] 新浪北向资金新闻异常: {e}")

        print(f"[{self.SOURCE_NAME}] 采集到 {len(items)} 条")
        return items


class GoldPriceCrawler(BaseCrawler):
    """黄金价格 + 大宗商品期货行情

    数据源：
    - 新浪财经贵金属/期货行情 API（主力，东方财富 API 已失效 rc=102）
    - 新浪财经期货频道新闻（补充）
    """

    SOURCE_NAME = "黄金行情"

    # 新浪贵金属 + 大宗商品行情（主力方案）
    # hf_GC=纽约黄金, hf_SI=纽约白银, hf_CL=纽约原油, hf_HG=美铜
    SINA_HQ_URL = "https://hq.sinajs.cn/list=hf_GC,hf_SI,hf_CL,hf_HG"
    # 品种名称映射
    SINA_NAMES = {
        "hf_GC": "纽约黄金",
        "hf_SI": "纽约白银",
        "hf_CL": "纽约原油",
        "hf_HG": "美铜",
    }

    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/131.0.0.0 Safari/537.36",
        "Accept": "*/*",
        "Referer": "https://finance.sina.com.cn/",
    }

    def _parse_sina_hq(self, raw_text: str) -> list:
        """解析新浪行情数据

        格式：var hq_str_hf_GC="最新价,,开盘,收盘,最高,最低,时间,昨收,均价,flags,count1,count2,日期,名称,0";

        Returns:
            [{"code": "hf_GC", "name": "纽约黄金", "price": 5188.0, "open": 5186.8,
              "prev_close": 5103.7, "change_pct": 1.66}]
        """
        results = []
        for line in raw_text.strip().split("\n"):
            line = line.strip()
            if not line or "=" not in line:
                continue
            try:
                # 提取 code 和数据
                code_part = line.split("=")[0].replace("var hq_str_", "").strip()
                data_part = line.split("=")[1].strip().strip('";')
                if not data_part:
                    continue

                fields = data_part.split(",")
                if len(fields) < 14:
                    continue

                price = float(fields[0]) if fields[0] else 0
                open_price = float(fields[2]) if fields[2] else 0
                prev_close = float(fields[7]) if fields[7] else 0
                name = fields[13] if len(fields) > 13 else self.SINA_NAMES.get(code_part, code_part)

                # 计算涨跌幅
                change_pct = 0
                if prev_close and prev_close > 0:
                    change_pct = (price - prev_close) / prev_close * 100

                if price > 0:
                    results.append({
                        "code": code_part,
                        "name": name,
                        "price": price,
                        "open": open_price,
                        "prev_close": prev_close,
                        "change_pct": round(change_pct, 2),
                    })
            except (ValueError, IndexError):
                continue

        return results

    async def crawl(self) -> list[NewsItem]:
        items = []
        today = datetime.now().strftime("%m月%d日")

        # ── 1. 新浪行情 API（主力方案） ──
        try:
            text = await self.fetch(self.SINA_HQ_URL)
            if text:
                quotes = self._parse_sina_hq(text)

                # 找出黄金数据
                gold = next((q for q in quotes if q["code"] == "hf_GC"), None)
                if gold:
                    arrow = "↑" if gold["change_pct"] > 0 else "↓"
                    trend = "上涨" if gold["change_pct"] > 0 else "下跌"
                    items.append(NewsItem(
                        title=f"{today}黄金价格：现货黄金{trend}{abs(gold['change_pct']):.2f}%",
                        summary=f"纽约黄金报${gold['price']:.1f}（{arrow}{abs(gold['change_pct']):.2f}%），昨收${gold['prev_close']:.1f}",
                        url="https://finance.sina.com.cn/futures/quotes/GC.shtml",
                        source=self.SOURCE_NAME,
                        category="finance",
                    ))

                # 大宗商品汇总（原油/铜/白银，排除已单独处理的黄金）
                commodity_parts = []
                for q in quotes:
                    if q["code"] == "hf_GC":
                        continue  # 黄金已单独处理
                    arrow = "↑" if q["change_pct"] > 0 else "↓"
                    unit = "美分/磅" if "铜" in q["name"] else "美元"
                    commodity_parts.append(f"{q['name']} ${q['price']:.1f}（{arrow}{abs(q['change_pct']):.2f}%）")

                if commodity_parts:
                    items.append(NewsItem(
                        title=f"大宗商品：原油/白银/铜期货行情速报",
                        summary="大宗商品行情：" + "、".join(commodity_parts),
                        url="https://finance.sina.com.cn/futuremarket/",
                        source="期货行情",
                        category="finance",
                    ))
        except Exception as e:
            print(f"[{self.SOURCE_NAME}] 新浪行情异常: {e}")

        # ── 2. 新浪期货新闻（补充 / 兜底） ──
        if not items:
            try:
                sina_future_url = (
                    "https://feed.mix.sina.com.cn/api/roll/get"
                    "?pageid=153&lid=2520&num=10&page=1"
                )
                data = await self.fetch_json(sina_future_url)
                if data:
                    result = data.get("result", {})
                    if result.get("status", {}).get("code") == 0:
                        for news in result.get("data", []):
                            title = news.get("title", "").strip()
                            if not title:
                                continue
                            gold_keywords = ["黄金", "金价", "原油", "油价", "铜", "铁矿", "期货", "大宗"]
                            if not any(kw in title for kw in gold_keywords):
                                continue

                            intro = news.get("intro", "").strip()
                            url = news.get("url", "")

                            items.append(NewsItem(
                                title=title,
                                summary=intro,
                                url=url,
                                source="新浪期货",
                                category="finance",
                            ))
                            if len(items) >= 3:
                                break
            except Exception as e:
                print(f"[{self.SOURCE_NAME}] 新浪期货频道异常: {e}")

        print(f"[{self.SOURCE_NAME}] 采集到 {len(items)} 条")
        return items
