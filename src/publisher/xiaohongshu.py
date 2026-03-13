"""小红书自动发布 - Playwright"""

import os
import asyncio
from playwright.async_api import async_playwright, Page, Browser

AUTH_DIR = "xhs_auth"


class XiaohongshuPublisher:
    """小红书笔记发布"""

    PUBLISH_URL = "https://creator.xiaohongshu.com/publish/publish?source=official&type=publish"
    LOGIN_URL = "https://creator.xiaohongshu.com/login"

    def __init__(self):
        self.browser: Browser = None
        self.page: Page = None
        self._closed_by_user = False
        os.makedirs(AUTH_DIR, exist_ok=True)

    async def start(self):
        """启动浏览器"""
        self.pw = await async_playwright().start()
        self.browser = await self.pw.chromium.launch(
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
        )
        self.context = await self.browser.new_context(
            storage_state=self._auth_file() if os.path.exists(self._auth_file()) else None,
            viewport={"width": 1280, "height": 900},
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/131.0.0.0 Safari/537.36",
        )
        self.page = await self.context.new_page()

    def _auth_file(self) -> str:
        return os.path.join(AUTH_DIR, "xhs_state.json")

    async def _goto(self, url: str):
        """跳转页面"""
        await self.page.goto(url, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(6)
        # 额外等待页面稳定
        try:
            await self.page.wait_for_load_state("load", timeout=10000)
        except Exception:
            pass
        await asyncio.sleep(2)

    async def login(self):
        """登录（需手动扫码）"""
        await self._goto(self.LOGIN_URL)
        print("\n" + "=" * 50)
        print("请在浏览器中扫码登录小红书")
        print("登录成功后会自动继续...（最多等待120秒）")
        print("=" * 50 + "\n")

        try:
            await self.page.wait_for_url(
                lambda url: "login" not in url, timeout=120000
            )
            await asyncio.sleep(3)
            await self.context.storage_state(path=self._auth_file())
            print("[小红书] 登录成功，已保存登录状态")
        except Exception:
            print("[小红书] 登录超时，请重试")
            raise

    async def ensure_login(self):
        """确保已登录"""
        await self._goto(self.PUBLISH_URL)

        if "login" in self.page.url:
            print("[小红书] 需要登录...")
            await self.login()
            await self._goto(self.PUBLISH_URL)

        print(f"[小红书] 当前页面: {self.page.url}")

    async def _switch_to_image_tab(self):
        """切换到"上传图文"选项卡（多重策略）"""
        print("[小红书] 切换到「上传图文」选项卡...")

        # 先等待页面完全稳定
        await asyncio.sleep(3)

        # 策略1：通过 URL 参数直接导航到图文发布页
        try:
            current_url = self.page.url
            if "type=publish" not in current_url and "type=image" not in current_url:
                image_url = "https://creator.xiaohongshu.com/publish/publish?source=official&type=publish"
                await self.page.goto(image_url, wait_until="domcontentloaded", timeout=30000)
                await asyncio.sleep(5)
                try:
                    await self.page.wait_for_load_state("load", timeout=10000)
                except Exception:
                    pass
                await asyncio.sleep(3)
                print(f"[小红书] 已通过URL导航到图文发布页: {self.page.url}")

                # 检查是否已切换成功（页面上出现图片上传区域）
                file_inputs = await self.page.query_selector_all('input[type="file"]')
                for fi in file_inputs:
                    accept = await fi.get_attribute("accept") or ""
                    if any(ext in accept for ext in ["image", "jpg", "jpeg", "png", "webp"]):
                        print("[小红书] URL导航成功，已在图文上传页面")
                        return True
        except Exception as e:
            print(f"[小红书] URL导航失败: {e}")

        # 策略2：JavaScript 模拟点击 tab（包含多种匹配方式）
        switched = False
        try:
            result = await self.page.evaluate("""
                () => {
                    // 查找所有包含"上传图文"或"图文"的可点击元素
                    const keywords = ['上传图文', '图文'];
                    const clickable = 'div, span, a, li, button, label, p';
                    const elements = document.querySelectorAll(clickable);
                    
                    for (const keyword of keywords) {
                        for (const el of elements) {
                            const text = el.textContent.trim();
                            // 精确匹配或近似匹配（只包含关键词且长度短）
                            if ((text === keyword || (text.includes(keyword) && text.length <= keyword.length + 4))
                                && el.offsetWidth > 0 && el.offsetHeight > 0) {
                                // 尝试多种点击方式
                                el.click();
                                el.dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true}));
                                return {success: true, text: text, tag: el.tagName, className: (el.className || '').substring(0, 80)};
                            }
                        }
                    }
                    return {success: false};
                }
            """)
            print(f"[小红书] JS点击结果: {result}")
            if result.get("success"):
                switched = True
                await asyncio.sleep(4)
        except Exception as e:
            print(f"[小红书] JS点击失败: {e}")

        # 策略3：Playwright locator 尝试
        if not switched:
            for locator_fn in [
                lambda: self.page.locator('text="上传图文"'),
                lambda: self.page.get_by_text("上传图文", exact=True),
                lambda: self.page.get_by_text("图文", exact=True),
                lambda: self.page.get_by_role("tab", name="上传图文"),
                lambda: self.page.get_by_role("tab", name="图文"),
            ]:
                try:
                    el = locator_fn()
                    count = await el.count()
                    if count > 0:
                        await el.first.click()
                        print(f"[小红书] Playwright locator 点击成功")
                        switched = True
                        await asyncio.sleep(4)
                        break
                except Exception:
                    continue

        # 策略4：坐标点击 — 小红书 tab 栏通常在页面顶部固定位置
        if not switched:
            try:
                # 截图用于调试
                await self._save_debug("before_tab_click")
                # 尝试点击页面上部区域常见 tab 位置
                # 小红书创作平台 tab 一般在左侧第二个位置
                result = await self.page.evaluate("""
                    () => {
                        const all = document.querySelectorAll('*');
                        const candidates = [];
                        for (const el of all) {
                            const rect = el.getBoundingClientRect();
                            const text = el.textContent.trim();
                            if (rect.top < 200 && rect.height > 10 && rect.height < 80
                                && el.offsetWidth > 0 && text.length < 20 && text.length > 0) {
                                candidates.push({
                                    text: text, tag: el.tagName,
                                    x: rect.x, y: rect.y, w: rect.width, h: rect.height,
                                    className: (el.className || '').substring(0, 60)
                                });
                            }
                        }
                        return candidates.slice(0, 30);
                    }
                """)
                print(f"[小红书] 页面顶部元素: {result}")
            except Exception:
                pass
            await self._save_debug("tab_fail")

        if not switched:
            print("[小红书] ⚠️ 未能自动切换到图文tab，请在浏览器中手动点击「上传图文」")
            # 等待用户手动切换
            await asyncio.sleep(10)

        return switched or True  # 即使没切换成功也继续尝试上传

    async def _select_collection(self, collection_name: str = "每日热点快讯"):
        """在内容设置中选择合集
        
        Args:
            collection_name: 要选择的合集名称
        """
        print(f"[小红书] 正在选择合集: {collection_name}")

        try:
            # 先向下滚动页面，确保"内容设置"区域可见
            await self.page.evaluate("window.scrollBy(0, 500)")
            await asyncio.sleep(1)

            # 策略1：点击「选择合集」按钮打开合集下拉
            clicked_collection = False
            for selector_fn in [
                lambda: self.page.locator('text="选择合集"'),
                lambda: self.page.locator('text="加入合集"'),
                lambda: self.page.get_by_text("选择合集", exact=False),
                lambda: self.page.get_by_text("加入合集", exact=False),
            ]:
                try:
                    el = selector_fn()
                    count = await el.count()
                    if count > 0 and await el.first.is_visible():
                        await el.first.click()
                        print("[小红书] 已点击「选择合集」")
                        clicked_collection = True
                        await asyncio.sleep(2)
                        break
                except Exception:
                    continue

            # 策略1b: JS 点击
            if not clicked_collection:
                try:
                    result = await self.page.evaluate("""
                        () => {
                            const keywords = ['选择合集', '加入合集'];
                            const els = document.querySelectorAll('div, span, a, button, p');
                            for (const kw of keywords) {
                                for (const el of els) {
                                    const text = el.textContent.trim();
                                    if (text.includes(kw) && text.length <= kw.length + 6
                                        && el.offsetWidth > 0 && el.offsetHeight > 0) {
                                        el.click();
                                        return {success: true, text: text};
                                    }
                                }
                            }
                            return {success: false};
                        }
                    """)
                    if result.get("success"):
                        print(f"[小红书] JS点击合集按钮: {result}")
                        clicked_collection = True
                        await asyncio.sleep(2)
                except Exception as e:
                    print(f"[小红书] JS点击合集按钮失败: {e}")

            if not clicked_collection:
                print("[小红书] ⚠️ 未找到「选择合集」按钮")
                await self._save_debug("collection_btn")
                return False

            # 策略2：在下拉列表中选择目标合集
            selected = False
            for selector_fn in [
                lambda: self.page.locator(f'text="{collection_name}"'),
                lambda: self.page.get_by_text(collection_name, exact=True),
                lambda: self.page.get_by_text(collection_name, exact=False),
            ]:
                try:
                    el = selector_fn()
                    count = await el.count()
                    if count > 0:
                        # 可能有多个匹配，找可见的那个
                        for idx in range(count):
                            item = el.nth(idx)
                            if await item.is_visible():
                                await item.click()
                                print(f"[小红书] 已选择合集: {collection_name}")
                                selected = True
                                await asyncio.sleep(1)
                                break
                    if selected:
                        break
                except Exception:
                    continue

            # 策略2b: JS 点击合集名称
            if not selected:
                try:
                    result = await self.page.evaluate(f"""
                        () => {{
                            const name = "{collection_name}";
                            const els = document.querySelectorAll('div, span, li, a, p');
                            for (const el of els) {{
                                const text = el.textContent.trim();
                                if (text === name && el.offsetWidth > 0 && el.offsetHeight > 0) {{
                                    el.click();
                                    return {{success: true, text: text}};
                                }}
                            }}
                            // 模糊匹配
                            for (const el of els) {{
                                const text = el.textContent.trim();
                                if (text.includes(name) && text.length <= name.length + 4
                                    && el.offsetWidth > 0 && el.offsetHeight > 0) {{
                                    el.click();
                                    return {{success: true, text: text}};
                                }}
                            }}
                            return {{success: false}};
                        }}
                    """)
                    if result.get("success"):
                        print(f"[小红书] JS选择合集: {result}")
                        selected = True
                        await asyncio.sleep(1)
                except Exception as e:
                    print(f"[小红书] JS选择合集失败: {e}")

            if not selected:
                print(f"[小红书] ⚠️ 未找到合集「{collection_name}」")
                await self._save_debug("collection_select")
                return False

            # 滚动回顶部
            await self.page.evaluate("window.scrollTo(0, 0)")
            await asyncio.sleep(1)

            return True

        except Exception as e:
            print(f"[小红书] 选择合集失败: {e}")
            await self._save_debug("collection_error")
            return False

    async def publish(self, title: str, content: str, cover_path: str,
                      image_paths: list[str] = None, auto_publish: bool = False,
                      collection_name: str = None,
                      keep_browser_open: bool = False) -> bool:
        """发布图文笔记（支持多图）
        
        Args:
            title: 笔记标题
            content: 笔记正文
            cover_path: 封面图路径（第1张图）
            image_paths: 额外图片路径列表（第2张及以后），可选
            auto_publish: 是否自动发布。False 时填写完内容后等待用户确认再发布
            collection_name: 要加入的合集名称，为 None 时不选择合集
            keep_browser_open: 发布后是否保留浏览器打开
        """
        try:
            await self.ensure_login()

            # ========== 第0步：切换到"上传图文"选项卡 ==========
            await self._switch_to_image_tab()

            # ========== 第1步：上传图片（支持多图） ==========
            # 合并所有图片路径：封面图 + 额外图片
            all_images = [os.path.abspath(cover_path)]
            if image_paths:
                for p in image_paths:
                    abs_p = os.path.abspath(p)
                    if os.path.exists(abs_p):
                        all_images.append(abs_p)

            print(f"[小红书] 正在上传 {len(all_images)} 张图片...")

            uploaded = False
            # 多次尝试查找 file input（tab 切换后 DOM 可能需要时间）
            for attempt in range(3):
                file_inputs = await self.page.query_selector_all('input[type="file"]')
                print(f"[小红书] 第{attempt+1}次查找, 找到 {len(file_inputs)} 个 file input")

                # 优先找 accept 包含图片格式的
                for fi in file_inputs:
                    accept = await fi.get_attribute("accept") or ""
                    print(f"[小红书]   input accept='{accept}'")
                    if any(ext in accept for ext in ["image", "jpg", "jpeg", "png", "webp"]):
                        # 一次性上传多张图片
                        await fi.set_input_files(all_images)
                        print(f"[小红书] 已上传 {len(all_images)} 张图片")
                        uploaded = True
                        break

                # 如果没找到图片类型的，尝试第一个 file input
                if not uploaded and file_inputs:
                    await file_inputs[0].set_input_files(all_images)
                    print(f"[小红书] 已上传 {len(all_images)} 张图片（首个input）")
                    uploaded = True

                if uploaded:
                    break
                await asyncio.sleep(3)

            if not uploaded:
                print("[小红书] 未找到图片上传入口")
                await self._save_debug("upload")
                return False

            # 等待图片上传和处理（多图需要更久）
            wait_time = 8 + len(all_images) * 3
            print(f"[小红书] 等待图片处理完成（约{wait_time}秒）...")
            await asyncio.sleep(wait_time)

            # ========== 第2步：填写标题 ==========
            title_filled = False
            for selector in [
                'input[placeholder*="标题"]',
                '#title-input',
                'input.c-input_inner',
                'input[name="title"]',
                'input[maxlength="20"]',
            ]:
                try:
                    el = await self.page.query_selector(selector)
                    if el and await el.is_visible():
                        await el.click()
                        await asyncio.sleep(0.3)
                        await el.fill(title[:20])
                        print(f"[小红书] 已填写标题: {title[:20]}")
                        title_filled = True
                        break
                except Exception:
                    continue

            if not title_filled:
                print("[小红书] 未找到标题输入框")
                await self._save_debug("title")

            # ========== 第3步：填写正文 ==========
            content_filled = False
            for selector in [
                'div.ql-editor[contenteditable="true"]',
                '#post-textarea div[contenteditable="true"]',
                'div.ql-editor',
                'p[data-placeholder]',
            ]:
                try:
                    el = await self.page.query_selector(selector)
                    if el:
                        await el.click()
                        await asyncio.sleep(0.3)
                        await self.page.keyboard.press("Meta+a")
                        await self.page.keyboard.press("Backspace")
                        await asyncio.sleep(0.2)
                        await self.page.keyboard.type(content, delay=10)
                        print("[小红书] 已填写正文")
                        content_filled = True
                        break
                except Exception:
                    continue

            if not content_filled:
                # 备用：点击包含 placeholder 文字的元素
                try:
                    el = self.page.locator('[contenteditable="true"]').first
                    await el.click()
                    await asyncio.sleep(0.3)
                    await self.page.keyboard.type(content, delay=10)
                    print("[小红书] 已填写正文（备用方式）")
                    content_filled = True
                except Exception:
                    print("[小红书] 未找到正文编辑器")
                    await self._save_debug("content")

            await asyncio.sleep(2)

            # ========== 第3.5步：选择合集（如果指定了） ==========
            if collection_name:
                await self._select_collection(collection_name)

            # ========== 第4步：等待用户确认 或 自动发布 ==========
            if not auto_publish:
                # 暂停，让用户在浏览器中预览并手动发布
                print("\n" + "=" * 50)
                print("📋 笔记内容已填写完毕！")
                print(f"   标题: {title[:20]}")
                print("=" * 50)
                print("  请在浏览器中检查内容，确认无误后点击「发布」按钮")
                print("  关闭浏览器窗口即可结束程序")
                print("=" * 50)

                # 等待浏览器被用户手动关闭，而不是程序自动关闭
                try:
                    await self.page.wait_for_event("close", timeout=0)
                except Exception:
                    pass

                print("[小红书] 浏览器已关闭")
                self._closed_by_user = True
                return True

            # 自动点击发布
            published = False
            for selector in [
                'button:has-text("发布笔记")',
                'button:has-text("发布")',
                'button.publishBtn',
                'button.css-k3hpu5',
            ]:
                try:
                    el = await self.page.query_selector(selector)
                    if el and await el.is_visible():
                        await el.click()
                        print("[小红书] 已点击发布按钮")
                        await asyncio.sleep(5)
                        print("[小红书] 发布成功！")
                        published = True
                        break
                except Exception:
                    continue

            if not published:
                try:
                    btn = self.page.locator('button >> text="发布"').first
                    if await btn.is_visible():
                        await btn.click()
                        print("[小红书] 已点击发布按钮（备用方式）")
                        await asyncio.sleep(5)
                        print("[小红书] 发布成功！")
                        published = True
                except Exception:
                    print("[小红书] 未找到发布按钮")
                    await self._save_debug("publish")

            # 如果需要保留浏览器打开
            if keep_browser_open and published:
                print("[小红书] 发布完成，浏览器保持打开")

            return published

        except Exception as e:
            print(f"[小红书] 发布失败: {e}")
            await self._save_debug("error")
            return False

    async def _save_debug(self, name: str):
        """保存调试截图"""
        try:
            os.makedirs("data", exist_ok=True)
            path = f"data/debug_{name}.png"
            await self.page.screenshot(path=path)
            print(f"[小红书] 调试截图已保存: {path}")
        except Exception:
            pass

    async def close(self):
        """关闭浏览器（如果用户已手动关闭则跳过）"""
        if self._closed_by_user:
            # 用户已通过关闭浏览器窗口结束，只需清理 playwright
            try:
                if self.pw:
                    await self.pw.stop()
            except Exception:
                pass
            return
        try:
            if self.context:
                await self.context.close()
        except Exception:
            pass
        try:
            if self.browser:
                await self.browser.close()
        except Exception:
            pass
        try:
            if self.pw:
                await self.pw.stop()
        except Exception:
            pass
