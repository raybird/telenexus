"""issue 0035 SCN-002～009、issue 0036 SCN-004～007、issue 0037 SCN-001～006：實際開視窗操作。沒有 GTK 或螢幕時略過。

    xvfb-run -a dbus-run-session -- /usr/bin/python3 -B -m unittest discover -s tests/desktop -p test_window.py
設定 SHOTS=<目錄> 會把每個畫面存成 PNG。
"""

import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from support import NEW, OLD, ROOT, SERVICES, TOKEN, DesktopCase, compose_text
from telenexus_desktop import config, installer, launch, progress, releases, worker
from telenexus_desktop.deployment import Deployment
from telenexus_desktop.shell import OperationError
from telenexus_desktop.upgrade import STEPS

try:
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gtk, Pango

    if not Gtk.init_check():
        raise ImportError("沒有螢幕")
except (ImportError, ValueError) as error:
    raise unittest.SkipTest(f"無法開視窗：{error}") from error

from telenexus_desktop import app as desktop  # noqa: E402
from telenexus_desktop import settings, theme  # noqa: E402

from test_self_update import NEWER, CoreCase, ReleaseServer, make_source, tree  # noqa: E402

LOG = GLib.LogLevelFlags.LEVEL_WARNING | GLib.LogLevelFlags.LEVEL_CRITICAL


class WindowTest(DesktopCase):
    app = None

    def setUp(self) -> None:
        super().setUp()
        self.patch(mock.patch.object(desktop, "REFRESH_SECONDS", 1))
        self.launches = []
        self.patch(mock.patch.object(launch, "start_worker", self.fake_worker))
        if WindowTest.app is None:  # 一個程序只能註冊一次
            WindowTest.app = desktop.App(self.path)
            self.app.register(None)
        self.app.path = self.path
        self.addCleanup(self.close)

    def close(self) -> None:
        for window in self.app.get_windows():
            window.close_for_good()
        for thread in threading.enumerate():
            if thread.daemon:  # 還在執行假 docker 的查詢；等它結束才能刪掉暫存目錄
                thread.join(10)
        self.settle(0.1)

    def fake_worker(self, path, operation, target=None, interrupt=False):
        """在同一個程序的執行緒執行真正的操作，這樣才用得到測試縮短的等待時間。"""
        self.launches.append((operation, target, interrupt))
        thread = threading.Thread(target=worker.execute, args=(path, operation, target, interrupt), daemon=True)
        thread.start()
        return mock.Mock(poll=lambda: None if thread.is_alive() else 0, returncode=0)

    # --- 操作視窗 -----------------------------------------------------------

    def settle(self, seconds: float) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if not GLib.MainContext.default().iteration(False):
                time.sleep(0.005)

    def until(self, condition, timeout=20.0):
        end = time.monotonic() + timeout
        while not condition():
            self.assertLess(time.monotonic(), end, f"等不到；畫面文字：{self.texts()}；{self.details()}")
            self.settle(0.02)

    def open(self) -> None:
        self.app.activate()
        self.window = self.app.get_active_window()
        self.until(lambda: self.window.overview.get_visible_child_name() != "loading")

    def go(self, page: str) -> None:
        """從側欄切換頁面。"""
        titles = [title for title, _icon in desktop.PAGES.values()]
        self.window.navigation.select_row(self.window.navigation.get_row_at_index(titles.index(page)))
        pages = self.window.pages
        self.settle(0.05)  # 切換的動畫下一格才開始
        self.until(lambda: not pages.get_transition_running())
        self.until(lambda: not any(page.get_mapped() for page in pages if page is not pages.get_visible_child()))

    def details(self) -> list[str]:
        return [page.operation.detail_text.get_label() for page in (self.window.overview, self.window.updates)]

    def operating(self, page: str) -> bool:
        return getattr(self.window, page).get_visible_child_name() == "operation"

    def widgets(self, root=None):
        root = root or self.window
        yield root
        child = root.get_first_child()
        while child:
            if child.get_mapped():
                yield from self.widgets(child)
            child = child.get_next_sibling()

    def texts(self) -> list[str]:
        return [widget.get_label() for widget in self.widgets() if isinstance(widget, Gtk.Label) and widget.get_label()]

    def sees(self, text: str) -> bool:
        return any(text in found for found in self.texts())

    def button_text(self, button: Gtk.Button) -> str:
        labels = [w.get_label() for w in self.widgets(button) if isinstance(w, Gtk.Label)]
        return (button.get_label() or "".join(labels)).replace("_", "")

    def press(self, text: str) -> None:
        found = [w for w in self.widgets() if isinstance(w, Gtk.Button) and self.button_text(w) == text]
        self.assertEqual(len(found), 1, f"找不到按鈕 {text}：{self.texts()}")
        self.assertTrue(found[0].is_sensitive(), text)
        found[0].emit("clicked")

    def dialog(self) -> Adw.AlertDialog:
        self.until(lambda: self.window.get_visible_dialog() is not None)
        self.settle(0.4)
        return self.window.get_visible_dialog()

    def shot(self, name: str) -> None:
        if not os.environ.get("SHOTS"):
            return
        self.settle(0.5)
        width, height = self.window.get_width(), self.window.get_height()
        nodes = []

        def drawn() -> bool:  # 視窗正要重新排版時取不到畫面
            snapshot = Gtk.Snapshot()
            Gtk.WidgetPaintable(widget=self.window).snapshot(snapshot, width, height)
            nodes.append(snapshot.to_node())
            return nodes[-1] is not None

        self.until(drawn)
        texture = self.window.get_renderer().render_texture(nodes[-1], None)
        texture.save_to_png(str(Path(os.environ["SHOTS"]) / f"{name}.png"))

    # --- 情境 ---------------------------------------------------------------

    def test_status_updates_without_user_action(self):
        self.open()
        self.assertTrue(self.sees("服務正常執行中") and self.sees(f"TeleNexus {OLD}"))
        self.assertEqual(self.texts().count("正常"), len(SERVICES))
        self.shot("1-執行中")
        self.set_box("memoria", health="unhealthy")
        self.until(lambda: self.sees("部分服務異常"))
        self.shot("2-部分異常")
        for name in SERVICES:
            self.set_box(name, state="exited")
        self.until(lambda: self.sees("服務已停止"))
        self.assertFalse(self.window.overview.console.get_visible())
        self.shot("3-已停止")

    def test_problem_explains_what_to_do_and_recovers(self):
        self.set_state(fail={"version": "permission denied while trying to connect"})
        self.open()
        self.assertTrue(self.sees("無法管理 TeleNexus") and self.sees("docker"))
        self.assertEqual(self.window.get_focus(), self.window.overview.retry)
        self.shot("4-沒有權限")
        self.set_state(fail={})
        self.press("重試")
        self.until(lambda: self.sees("服務正常執行中"))

    def test_stop_without_work_needs_no_confirmation(self):
        self.open()
        self.press("停止")
        self.until(lambda: self.operating("overview"))
        self.until(lambda: self.window.overview.get_visible_child_name() == "main")
        self.assertEqual(self.launches, [("stop", None, False)])
        self.assertTrue(self.sees("資料都保留著"))
        self.assertTrue(self.sees("服務已停止"), "離開進度後不能先顯示操作前的舊狀態")
        self.press("啟動")
        self.until(lambda: self.sees("服務正常執行中"))
        self.assertEqual(self.running(), sorted(SERVICES))

    def test_work_or_unknown_asks_first_and_cancel_is_default(self):
        self.open()
        for work, heading in (([2, 1], "有工作正在執行"), (None, "無法判斷有沒有工作正在執行")):
            self.set_state(work={"telenexus": [work], "agent-runner": [[0, 0]]})
            self.press("停止")
            dialog = self.dialog()
            self.assertEqual(dialog.get_heading(), heading)
            self.assertEqual((dialog.get_default_response(), dialog.get_close_response()), ("cancel", "cancel"))
            self.shot("5-有工作" if work else "6-無法判斷")
            self.press("取消")
            self.until(lambda: self.window.get_visible_dialog() is None)
        self.settle(0.3)
        self.assertEqual(self.launches, [])
        self.assertEqual(self.running(), sorted(SERVICES))
        self.press("停止")
        self.dialog()
        self.press("仍要停止")
        self.until(lambda: self.sees("服務已停止"))
        self.assertEqual(self.launches, [("stop", None, True)])

    def offer(self):
        notes = "## 2.46.0 — 2027-01-02\n\n- 主控台的對話可以搜尋。\n- 修正排程名稱顯示不完整。"
        self.patch(mock.patch.object(releases, "check_update", lambda current: releases.Update(current, NEW, notes)))
        self.go("更新與備份")
        self.press("檢查更新")
        return self.dialog()

    def test_upgrade_shows_steps_and_survives_closing_the_window(self):
        self.open()
        self.until(lambda: self.sees("沒有排隊的工作"))  # 總覽先查過一次，之後的回答才會依序給確認與升級
        self.set_state(work={"telenexus": [[0, 0], [1, 0]], "agent-runner": [[0, 0]]})
        dialog = self.offer()
        self.assertEqual(dialog.get_default_response(), "cancel")
        self.assertTrue(self.sees("主控台的對話可以搜尋"))
        self.shot("7-有新版本")
        self.press("開始升級")
        self.until(lambda: self.sees("等") and self.sees("進行中") and self.sees("下載"))
        self.until(lambda: any(s["id"] == "idle" and s["state"] == "running" for s in progress.read_progress(self.path)["steps"]))
        self.settle(1.2)
        self.shot("8-升級中")
        self.window.close()
        self.assertEqual(self.dialog().get_heading(), "升級還在進行")
        self.shot("9-升級中關閉")
        self.press("關閉視窗")
        self.until(lambda: not self.app.get_windows())

        self.set_state(work={"telenexus": [[0, 0]], "agent-runner": [[0, 0]]})
        self.open()  # 重新開啟就看得到進度與結果
        self.until(lambda: self.sees("升級完成"))
        self.assertTrue(self.sees(f"{OLD} → {NEW}"))
        self.shot("10-升級完成")
        self.press("完成")
        self.until(lambda: self.sees(f"TeleNexus {NEW}"))

    def test_failed_upgrade_shows_how_to_go_back(self):
        self.set_state(health_after_up={"memoria": "unhealthy"})
        self.open()
        self.offer()
        self.press("開始升級")
        self.until(lambda: self.sees("升級失敗"))
        self.assertTrue(self.sees("restore.sh") and self.sees("長期記憶：異常"))
        self.shot("11-升級失敗")

    def test_failed_start_stays_until_acknowledged(self):
        for name in SERVICES:
            self.set_box(name, state="exited")
        self.set_state(fail={"up": "port is already allocated\nweb-\x1b[31msecret\x1b[0m 結尾"})
        self.open()
        self.press("啟動")
        self.until(lambda: self.sees("啟動服務失敗"))
        self.assertTrue(self.window.overview.operation.detail.get_visible())
        self.assertIn("port is already allocated\n*** 結尾", self.details()[0])  # issue 0039 AC-8：夾著顏色碼的密碼
        self.press("完成")
        self.until(lambda: self.sees("服務已停止"))

    def test_errors_shown_by_the_window_are_redacted(self):
        """issue 0039 AC-8。對話框、總覽與執行紀錄頁的錯誤內容都用相同的遮蔽。"""
        key = "Ab1_" * 6
        error = OperationError("訊息web-\x1b[31msecret", f"第一行\nabc\x1b[32msk-{key} 後面")
        self.open()
        self.window._alert("失敗", error)
        self.assertEqual(self.dialog().get_body(), "訊息***\n\n第一行\nabc*** 後面")
        self.press("關閉")
        self.until(lambda: self.window.get_visible_dialog() is None)
        with mock.patch.object(Deployment, "status", side_effect=OperationError("讀不到服務", error.detail)):
            self.until(lambda: self.sees("讀不到服務"))
            self.assertTrue(self.sees("第一行\nabc*** 後面"))
            self.assertFalse(self.sees(key))
        with mock.patch("telenexus_desktop.log_view.read_logs", side_effect=OperationError("讀不到執行紀錄。", error.detail)):
            self.go("執行紀錄")
            self.until(lambda: self.sees("讀不到執行紀錄。\n\n第一行\nabc*** 後面"))

    def test_latest_version_and_offline(self):
        self.open()
        self.go("更新與備份")
        with mock.patch.object(releases, "check_update", side_effect=OperationError("連不到 GitHub。")):
            self.press("檢查更新")
            self.assertEqual(self.dialog().get_heading(), "無法檢查更新")
            self.press("關閉")
            self.until(lambda: self.window.get_visible_dialog() is None)
        with mock.patch.object(releases, "check_update", lambda current: releases.Update(current, OLD, "")):
            self.press("檢查更新")
            self.until(lambda: self.sees("已經是最新版"))

    def test_console_opens_only_when_it_responds(self):
        self.open()
        with mock.patch.object(launch, "open_console") as opened:
            with mock.patch.object(launch, "check_console", side_effect=OperationError("Web Console 還沒準備好。")):
                self.press("開啟主控台")
                self.assertEqual(self.dialog().get_heading(), "無法開啟主控台")
                self.press("關閉")
                self.until(lambda: self.window.get_visible_dialog() is None)
            opened.assert_not_called()
            with mock.patch.object(launch, "check_console"):
                self.press("開啟主控台")
                self.until(lambda: opened.called)
            opened.assert_called_once_with("http://localhost:3030/")

    def test_console_uses_the_chosen_appearance(self):
        self.open()
        self.addCleanup(theme.set_appearance, "system")
        with mock.patch.object(launch, "open_console") as opened, mock.patch.object(launch, "check_console"):
            for index, address in ((2, "http://localhost:3030/?theme=dark"), (1, "http://localhost:3030/?theme=light"), (0, "http://localhost:3030/")):
                self.window.settings.appearance.set_selected(index)
                opened.reset_mock()
                self.press("開啟主控台")
                self.until(lambda: opened.called)
                opened.assert_called_once_with(address)
                self.until(self.window.overview.console.is_sensitive)

    def test_operation_started_elsewhere_is_shown(self):
        self.open()
        with progress.operation_lock(self.path):
            progress.Progress(self.path, "restart", [("stop", "停止服務")])
            self.until(lambda: self.sees("重新啟動服務進行中"))
        self.until(lambda: self.sees("中斷"))

    def test_every_icon_exists_in_the_standard_theme(self):
        self.open()
        source = "".join(path.read_text() for path in Path(desktop.__file__).parent.glob("*.py"))
        names = set(re.findall(r'"([a-z]+(?:-[a-z]+)*-symbolic)"', source))
        self.assertGreater(len(names), 5)
        icons = Gtk.IconTheme(theme_name=theme.ICON_THEME)
        for name in names:
            self.assertTrue(icons.has_icon(name), f"沒有 {name}")
        self.assertEqual(Gtk.Settings.get_default().get_property("gtk-icon-theme-name"), theme.ICON_THEME)

    def test_release_notes_are_readable_text(self):
        text = desktop.plain_notes("## 2.46.0\n\n- **新** `x` 見 [說明](https://a.b)\n  - 子項")
        self.assertEqual(text, "2.46.0\n\n• 新 x 見 說明\n  • 子項")

    def test_window_is_usable_when_narrow(self):
        self.open()
        self.window.set_default_size(360, 420)
        self.settle(0.5)
        self.assertLessEqual(self.window.get_width(), 380)
        self.shot("12-最小尺寸")


class SelfUpdateTest(WindowTest):
    """已安裝的是 OLD，最新正式版是 NEW。"""

    def setUp(self) -> None:
        super().setUp()
        self.source = make_source(self.root / "new", NEW)
        with mock.patch.object(installer, "_self_check"):
            installer.install(make_source(self.root / "old", OLD), self.path)
        self.patch(mock.patch.object(desktop, "VERSION", OLD))
        self.patch(mock.patch.object(desktop, "CAN_UPDATE", True))
        self.latest = self.patch(mock.patch.object(releases, "latest_version", return_value=NEW))
        self.restart = self.patch(mock.patch.object(self.app, "restart"))
        self.offline = False

    def fake_bundle(self, tag, target):
        if self.offline and target.name.startswith("telenexus-desktop-"):  # 只有更新桌面程式時連不上
            raise OperationError("連不到 GitHub，請確認網路連線。")
        bundle = super().fake_bundle(tag, target)
        make_source(bundle / "desktop", tag)
        return bundle

    def app_files(self):
        return tree(installer.app_dir())

    def wait_banner(self) -> None:
        """橫幅展開的動畫開始後，內容才看得到、按得到。"""
        self.until(lambda: self.window.banner.get_revealed() and self.sees(f"桌面程式有新版 {NEW}"))

    def test_banner_updates_only_the_app_and_restarts(self):
        self.open()
        self.wait_banner()
        self.go("更新與備份")
        self.assertIn(OLD, self.texts())
        self.assertTrue(self.sees("桌面程式版本"))
        self.settle(0.5)
        self.shot("13-桌面程式有新版")
        self.press("更新")
        self.until(lambda: self.operating("updates"))
        self.until(lambda: not self.window.banner.get_revealed())
        self.until(lambda: self.restart.called)
        self.restart.assert_called_once_with(upgrade=False)
        self.assertTrue(self.app_files() == tree(self.source))
        self.assertEqual(self.actions(), [], "服務不能停止或重新啟動")
        self.latest.assert_called_once()

        self.window.destroy()  # 換成新版之後
        with mock.patch.object(desktop, "VERSION", NEW):
            self.open()
            self.until(lambda: self.sees("服務正常執行中"))
            self.settle(1.5)
            self.assertFalse(self.window.banner.get_revealed())
        self.restart.assert_called_once()

    def test_window_opened_after_the_update_finished_does_not_restart(self):
        worker.execute(self.path, "update-app", NEW)
        with mock.patch.object(desktop, "VERSION", NEW):
            self.open()
            self.until(lambda: self.sees(f"桌面程式已更新到 {NEW}"))
            self.until(lambda: self.sees("服務正常執行中"))
        self.restart.assert_not_called()

    def test_window_opened_with_the_old_program_restarts_once(self):
        """更新在程式啟動之後、視窗開啟之前完成。"""
        worker.execute(self.path, "update-app", NEW)
        self.open()
        self.restart.assert_called_once_with(upgrade=False)
        self.window.destroy()
        self.open()
        self.until(lambda: self.sees("服務正常執行中"))
        self.restart.assert_called_once()

    def test_window_newer_than_the_finished_update_does_not_restart(self):
        worker.execute(self.path, "update-app", NEW)
        with mock.patch.object(desktop, "VERSION", NEWER):
            self.open()
            self.until(lambda: self.sees("服務正常執行中"))
        self.restart.assert_not_called()

    def test_unknown_latest_version_is_silent(self):
        self.latest.side_effect = OperationError("連不到 GitHub。")
        self.open()
        self.until(lambda: self.latest.called)
        self.settle(0.5)
        self.assertFalse(self.window.banner.get_revealed())
        self.assertIsNone(self.window.get_visible_dialog())
        self.assertFalse(self.sees("GitHub"))
        self.assertTrue(self.sees("服務正常執行中"))

    def test_failed_update_explains_and_can_be_retried(self):
        self.open()
        self.wait_banner()
        before, self.offline = self.app_files(), True
        self.press("更新")
        self.until(lambda: self.sees("更新桌面程式失敗"))
        self.assertTrue(self.sees("連不到 GitHub"))
        self.assertIsNone(self.window.get_visible_dialog())
        self.shot("14-更新失敗")
        self.assertTrue(self.app_files() == before)
        self.restart.assert_not_called()
        self.press("完成")
        self.wait_banner()
        self.offline = False
        self.press("更新")
        self.until(lambda: self.restart.called)

    def test_app_can_be_updated_when_services_cannot_be_managed(self):
        self.set_state(fail={"version": "permission denied while trying to connect"})
        self.open()
        self.wait_banner()
        self.press("更新")
        self.until(lambda: self.restart.called)

    def test_banner_is_hidden_while_operating(self):
        self.open()
        self.wait_banner()
        with progress.operation_lock(self.path):
            progress.Progress(self.path, "restart", [("stop", "停止服務")])
            self.until(lambda: self.sees("重新啟動服務進行中"))
            self.assertFalse(self.window.banner.get_revealed())

    def test_upgrade_updates_the_app_first(self):
        self.open()
        self.offer()
        self.assertTrue(self.sees("會先更新它並重新開啟視窗"))
        self.shot("15-升級前先更新")
        self.press("先更新桌面程式")
        self.until(lambda: self.restart.called)
        self.restart.assert_called_once_with(upgrade=True)
        self.assertEqual(self.actions(), [])

        self.window.destroy()
        self.app.upgrade = True  # 新版以 --upgrade 開啟
        with mock.patch.object(desktop, "VERSION", NEW):
            self.open()
            dialog = self.dialog()
            self.assertEqual((dialog.get_heading(), dialog.get_default_response()), (f"升級到 {NEW}", "cancel"))
            self.assertEqual(self.actions(), [], "確認之前不能停止服務")
            self.press("開始升級")
            self.until(lambda: self.sees("升級完成"))
        self.assertEqual([item[0] for item in self.launches], ["update-app", "upgrade"])
        self.assertFalse(self.app.upgrade)

    def test_upgrade_can_continue_when_the_app_cannot_update(self):
        self.offline = True
        self.open()
        for answer in ("取消", "用現在的版本繼續"):
            self.offer()
            self.press("先更新桌面程式")
            self.until(lambda: self.window.get_visible_dialog() and self.window.get_visible_dialog().get_heading() == "桌面程式沒有更新成功")
            dialog = self.dialog()
            self.assertEqual((dialog.get_default_response(), dialog.get_close_response()), ("cancel", "cancel"))
            self.assertTrue(self.sees("連不到 GitHub"))
            self.shot("16-更新失敗仍可升級")
            self.press(answer)
            if answer == "取消":
                self.until(lambda: self.window.get_visible_dialog() is None)
                self.settle(1.5)
                self.assertEqual(self.actions(), [])
                self.press("完成")
                self.until(lambda: self.window.updates.check.is_sensitive())
        self.until(lambda: self.sees("升級完成"))
        self.assertEqual([item[0] for item in self.launches], ["update-app", "update-app", "upgrade"])


class LookTest(WindowTest):
    """issue 0037：外觀、總覽的資訊、備份清單與切換頁面。"""

    def setUp(self) -> None:
        super().setUp()
        self.manager = Adw.StyleManager.get_default()
        self.addCleanup(self.manager.set_color_scheme, Adw.ColorScheme.DEFAULT)

    def stat(self, name: str) -> tuple[str, str]:
        stat = getattr(self.window.overview, name)
        return stat.value.get_label(), stat.note.get_label().strip()

    def seconds_ago(self, seconds: float) -> str:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - seconds))

    def controls(self) -> dict[str, bool]:
        """會開始操作的按鈕現在能不能按。"""
        found = {name: button.is_sensitive() for name, button in self.window.overview.buttons.items()}
        return {**found, "check": self.window.updates.check.is_sensitive()}

    # --- SCN-001 ----------------------------------------------------------

    def test_colors_match_the_web_console(self):
        css = (ROOT / "src/web/public/app/styles.css").read_text()
        web = dict(re.findall(r"--([\w-]+): light-dark\((#\w+, #\w+)\)", css))
        self.assertGreater(len(web), 10)
        for name, pair in theme.PALETTE.items():
            if name not in ("ok", "ok-soft", "warn"):  # Web Console 沒有這幾個變數；它的綠色當文字用對比不足
                self.assertEqual(", ".join(pair), web[name], name)
        self.assertIn(theme.PALETTE["accent"][0], theme.LOGO_FILE.read_text())

    def test_text_contrast(self):
        def luminance(color):
            parts = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
            linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts]
            return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

        surfaces = ("bg", "surface", "surface-2", "accent-soft")
        pairs = [(text, back) for text in ("text", "muted", "accent") for back in surfaces]
        pairs += [(tone, back) for tone in ("ok", "warn", "danger") for back in ("bg", "surface", f"{tone}-soft")]
        pairs += [("on-accent", "accent"), ("on-danger", "danger")]
        for dark in (False, True):
            for text, back in pairs:
                high, low = sorted((luminance(theme.PALETTE[name][dark]) for name in (text, back)), reverse=True)
                self.assertGreaterEqual((high + 0.05) / (low + 0.05), 4.5, f"{text} 在 {back} 上，深色 {dark}")

    def test_own_colors_in_light_and_dark(self):
        self.make_backup("20260301-080000-v2.45.0-to-v2.46.0")
        self.open()
        for scheme, dark in ((Adw.ColorScheme.FORCE_DARK, True), (Adw.ColorScheme.FORCE_LIGHT, False)):
            self.manager.set_color_scheme(scheme)
            self.settle(0.5)
            self.go("更新與備份")
            about = next(w for w in self.widgets() if isinstance(w, Gtk.Label) and "之後新增的對話" in w.get_label())
            self.go("總覽")
            for widget, name in ((self.window.overview.console, "on-accent"), (about, "muted"), (self.window.overview.explain, "muted")):
                color = widget.get_color()
                shown = "#" + "".join(f"{round(value * 255):02x}" for value in (color.red, color.green, color.blue))
                self.assertEqual(shown, theme.PALETTE[name][dark])
            self.shot(f"20-總覽{'深色' if dark else '淺色'}")
            self.go("更新與備份")
            self.shot(f"21-更新與備份{'深色' if dark else '淺色'}")
            for name in ("執行紀錄", "設定"):
                self.go(name)
                self.settle(0.5)
                self.shot(f"26-{name}{'深色' if dark else '淺色'}")
            self.go("總覽")

    def test_punctuation_uses_the_same_font_as_the_text(self):
        """系統語系是英文時也一樣；英數字後面的標點最容易取錯。"""
        self.open()
        context = self.window.overview.explain.get_pango_context()
        layout = Pango.Layout(context)
        layout.set_text("版本 v2.45.0，會先下載。Telegram、排程「好」；完成：是", -1)
        families, item = set(), layout.get_iter()
        while True:
            run = item.get_run_readonly()
            if run:
                family = run.item.analysis.font.describe().get_family()
                text = layout.get_text().encode()[run.item.offset : run.item.offset + run.item.length].decode()
                if re.search(r"[，。、「」；：\u4e00-\u9fff]", text):
                    families.add(family)
            if not item.next_run():
                break
        self.assertEqual(len(families), 1, families)
        self.assertRegex(families.pop(), "TC|HK")

    def test_glyphs_are_not_clipped(self):
        """GTK 的自動文字微調會切掉「工」的上緣，文字改變時也留下殘影。"""
        self.assertEqual(Gtk.Settings.get_default().get_property("gtk-font-rendering"), Gtk.FontRendering.MANUAL)

    # --- SCN-002、003 ------------------------------------------------------

    def test_overview_shows_what_is_going_on(self):
        for name in SERVICES:
            self.set_box(name, started=self.seconds_ago(3 * 86400))
        self.set_box("memoria", started=self.seconds_ago(2 * 3600 + 60))
        self.set_state(work={"telenexus": [[2, 1]], "agent-runner": [[1, 0]]})
        (self.path / "data/ai-config.override.yaml").write_text("model: nvidia/z-ai/glm-5.3-flash\n")
        self.make_backup(f"{datetime.now():%Y%m%d}-000000-v2.44.0-to-v2.45.0")
        (self.make_backup("20991231-000000-v2.45.0-to-v2.46.0") / "restore.sh").unlink()  # 不完整的不能當成最近的備份
        self.open()
        self.until(lambda: self.stat("work") == ("2", "另有 1 個排隊中"))
        self.assertTrue(self.sees("4 個服務都正常，已持續執行 2 小時"))
        self.assertEqual(self.stat("model"), ("glm-5.3-flash", "nvidia/z-ai"))
        self.assertEqual(self.stat("backup"), ("今天 00:00", "升級前自動建立"))
        self.assertEqual(self.texts().count("3 天"), 3)
        self.assertTrue(self.sees("保存與搜尋過去的對話"))

    def test_model_that_does_not_respond(self):
        (self.path / "data/ai-config.override.yaml").write_text("model: vendor/broken\n")
        since = datetime.now().replace(hour=0, minute=5, second=0, microsecond=0)
        (self.path / "data/model-health-state.json").write_text(
            json.dumps({"status": "failing", "signature": "unknown:1", "since": since.timestamp() * 1000, "model": "vendor/broken"})
        )
        self.open()
        self.until(lambda: self.sees("服務正常執行中"))
        self.assertEqual(self.stat("model"), ("broken", "vendor"))
        overview = self.window.overview
        self.assertEqual(overview.model.alert.get_label(), "沒有回應，今天 00:05 起")
        self.assertTrue(overview.model.warning.get_visible())
        self.shot("30-模型沒有回應")
        with mock.patch.object(launch, "open_console") as opened, mock.patch.object(launch, "check_console"):
            self.press("更換")
            self.until(lambda: opened.called)
            opened.assert_called_once_with("http://localhost:3030/#/models")
            self.window.settings.appearance.set_selected(2)
            self.addCleanup(theme.set_appearance, "system")
            self.until(overview.change_model.is_sensitive)
            opened.reset_mock()
            self.press("更換")
            self.until(lambda: opened.called)
            opened.assert_called_once_with("http://localhost:3030/?theme=dark#/models")
        # opencode 版本太舊時換模型沒有用，說明不同（issue 0038 AC-1）
        (self.path / "data/model-health-state.json").write_text(
            json.dumps({"status": "failing", "signature": "client-outdated:426:1", "since": since.timestamp() * 1000, "model": "vendor/broken"})
        )
        self.window.refresh()
        self.until(lambda: overview.model.alert.get_label() == "服務需要更新，今天 00:05 起")
        # 換好之後立刻不再提示，不等下一次檢查
        (self.path / "data/ai-config.override.yaml").write_text("model: vendor/works\n")
        self.window.refresh()
        self.until(lambda: self.stat("model") == ("works", "vendor"))
        self.assertFalse(overview.model.warning.get_visible())

    def test_stopped_services_do_not_show_an_old_model_problem(self):
        (self.path / "data/model-health-state.json").write_text(
            json.dumps({"status": "failing", "signature": "unknown:1", "since": 1798695631431, "model": "mock/a"})
        )
        for name in SERVICES:
            self.set_box(name, state="exited")
        self.open()
        self.until(lambda: self.sees("服務已停止"))
        self.assertEqual(self.stat("model"), ("a", "mock"))
        self.assertFalse(self.window.overview.model.warning.get_visible())
        self.assertFalse(self.window.overview.change_model.get_visible())
        # 只有主服務停止時也沒有在檢查
        for name in SERVICES:
            self.set_box(name, state="exited" if name == "telenexus" else "running")
        self.window.refresh()
        self.until(lambda: self.sees("部分服務異常"))
        self.assertFalse(self.window.overview.model.warning.get_visible())

    def test_unreadable_information_is_not_guessed(self):
        self.set_state(work={"telenexus": [None], "agent-runner": [None]})
        (self.path / "ai-config.yaml").unlink()
        (self.path / "ai-config.yaml").mkdir()
        (self.path / "backups").write_text("不是資料夾")
        for name in SERVICES:
            self.set_box(name, started="")
        self.open()
        self.until(lambda: self.stat("work")[0] == "無法取得")
        self.assertEqual((self.stat("model")[0], self.stat("backup")[0]), ("無法取得", "無法取得"))
        self.assertTrue(self.sees("服務正常執行中") and self.sees("4 個服務都正常"))
        self.assertFalse(self.sees("已持續執行"))
        self.assertTrue(self.window.overview.console.is_sensitive())
        self.go("更新與備份")
        self.assertTrue(self.sees("讀不到備份資料夾") and self.sees(OLD))

    @unittest.skipIf(os.geteuid() == 0, "root 讀得到所有檔案")
    def test_unreadable_latest_backup_is_not_hidden(self):
        locked = self.make_backup("20260301-080000-v2.45.0-to-v2.46.0")
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o700)
        self.open()
        self.assertEqual(self.stat("backup"), ("無法取得", "讀不到最新的備份"))
        self.make_backup("20260201-080000-v2.44.0-to-v2.45.0")
        self.go("更新與備份")
        self.until(lambda: self.sees("v2.44.0 升級到 v2.45.0 之前"))
        self.assertTrue(self.sees("讀不到內容，不能用來退回"))
        self.assertEqual(self.window.overview.backup.value.get_label(), "無法取得", "不能把較舊的寫成最近的")
        self.make_backup("20260401-080000-v2.46.0-to-v2.47.0")
        self.until(lambda: self.window.overview.backup.value.get_label() == "4月1日 08:00")

    def test_main_button_is_what_is_needed_now(self):
        self.open()

        def main_button():
            overview = self.window.overview
            buttons = {**overview.buttons, "console": overview.console}
            return [name for name, item in buttons.items() if item.get_visible() and item.has_css_class("suggested-action")]

        self.assertEqual(main_button(), ["console"])
        self.set_box("memoria", health="unhealthy")
        self.until(lambda: self.sees("長期記憶異常，相關功能可能無法使用"))
        self.assertEqual(main_button(), ["restart"])
        self.assertFalse(self.window.overview.buttons["start"].get_visible())
        self.set_box("memoria", state="exited")
        self.until(lambda: self.sees("長期記憶已停止"))
        self.assertEqual(main_button(), ["start"])
        self.set_box("memoria", state="running", health="starting")
        self.until(lambda: self.sees("服務啟動中"))
        self.assertEqual(main_button(), ["console"])
        for name in SERVICES:
            self.set_box(name, state="exited")
        self.until(lambda: self.sees("訊息與排程目前不會處理"))
        self.assertEqual(main_button(), ["start"])
        self.assertEqual(self.stat("work"), ("—", "服務停止中"))

    def test_updates_page_works_without_docker(self):
        self.make_backup("20260301-080000-v2.45.0-to-v2.46.0")
        self.set_state(fail={"version": "Cannot connect to the Docker daemon"})
        self.open()
        self.assertTrue(self.sees("連不到 Docker"))
        self.go("更新與備份")
        self.assertTrue(self.sees("3月1日 08:00") or self.sees("2026-03-01 08:00"))
        self.assertFalse(self.window.updates.check.is_sensitive())

    # --- SCN-004、005 ------------------------------------------------------

    def test_backups_can_be_opened_and_copied(self):
        good = self.make_backup("20260301-080000-v2.45.0-to-v2.46.0")
        (self.make_backup("20260201-080000-v2.44.0-to-v2.45.0") / "manifest.json").unlink()
        self.open()
        self.go("更新與備份")
        self.assertTrue(self.sees("v2.45.0 升級到 v2.46.0 之前") and self.sees("不完整，不能用來退回"))
        self.assertTrue(self.sees("之後新增的對話、記憶與排程會消失"))
        tips = {w.get_tooltip_text(): w for w in self.widgets() if isinstance(w, Gtk.Button) and w.get_tooltip_text()}
        copies = [button for text, button in tips.items() if text.startswith("複製退回")]
        self.assertEqual(len(copies), 1, "不完整的備份不提供退回命令")
        copies[0].emit("clicked")
        copied = []
        self.window.get_clipboard().read_text_async(None, lambda board, result: copied.append(board.read_text_finish(result)))
        self.until(lambda: copied)
        self.assertEqual(copied[0], f"bash '{good}/restore.sh'")
        with mock.patch.object(desktop.Gtk, "FileLauncher") as launcher:
            next(button for text, button in tips.items() if text.startswith("開啟")).emit("clicked")
        self.assertEqual(launcher.call_args.kwargs["file"].get_path(), str(good))

    def test_other_pages_stay_available_during_an_upgrade(self):
        self.open()
        with progress.operation_lock(self.path):
            running = progress.Progress(self.path, "upgrade", STEPS, from_version=OLD, to_version=NEW)
            running.step("check")
            running.step("download")
            self.until(lambda: self.sees("第 2 步，共 8 步 · 目前不影響服務"))
            self.go("總覽")
            self.assertTrue(self.sees("升級進行中") and self.sees("主服務"))
            self.assertEqual(self.stat("work")[0], "—", "不留下升級前的數字")
            self.assertEqual(set(self.controls().values()), {False})
            running.step("stop")
            running.step("backup")
            self.set_box("memoria", state="exited")
            self.until(lambda: self.sees("第 5 步，共 8 步 · 服務暫停中") and self.sees("已停止"))
            self.shot("22-升級中的總覽")
            self.set_state(fail={"config": "empty compose file"})  # 正在換部署檔
            self.settle(2.5)
            self.assertTrue(self.sees("升級進行中"), "途中讀不到狀態不能變成錯誤畫面")
            self.set_state(fail={})
            self.press("查看進度")
            self.until(lambda: self.sees("可以關閉視窗"))
            self.go("總覽")
            running.finish(False, "備份失敗。")
        self.until(lambda: self.sees("升級失敗"))
        self.assertTrue(self.sees("停在第 5 步，共 8 步：備份設定與資料"))
        self.assertEqual(set(self.controls().values()), {False}, "結果看過之後才能開始下一個操作")
        self.press("查看結果")
        self.until(lambda: self.sees("備份失敗。"))
        self.press("完成")
        self.until(lambda: self.window.updates.check.is_sensitive())
        self.go("總覽")
        self.until(lambda: self.sees("部分服務異常"))
        self.assertEqual(set(self.controls().values()), {True})

    def test_updates_wait_for_a_running_stop(self):
        self.open()
        with progress.operation_lock(self.path):
            running = progress.Progress(self.path, "stop", [("check", "檢查部署"), ("stop", "停止服務")])
            running.step("stop")
            self.until(lambda: self.sees("第 2 步，共 2 步 · 正在停止服務"))
            self.go("更新與備份")
            self.assertEqual(set(self.controls().values()), {False})
            running.finish(True, "好了")
        self.until(lambda: self.window.updates.check.is_sensitive())
        self.assertEqual(self.window.pages.get_visible_child_name(), "updates", "不把使用者拉回總覽")

    def test_step_times_and_old_progress_files(self):
        with progress.operation_lock(self.path):
            done = progress.Progress(self.path, "upgrade", STEPS, from_version=OLD, to_version=NEW)
        for step in done.data["steps"]:
            step.update(state="done", started=1000, finished=1174.4)
        done.data["steps"][0] = {"id": "check", "title": "檢查部署與版本", "state": "done"}  # v2.47.0 寫的沒有時間
        done.finish(True, "好了")
        self.open()
        self.until(lambda: self.sees("升級完成"))
        self.assertEqual(self.texts().count("2 分 54 秒"), len(STEPS) - 1)

    def test_interrupted_upgrade_shows_where_it_stopped(self):
        with progress.operation_lock(self.path):
            running = progress.Progress(self.path, "upgrade", STEPS, from_version=OLD, to_version=NEW)
            for key in ("check", "download", "idle", "stop", "backup", "verify", "install"):
                running.step(key)
            self.open()
            self.until(lambda: self.sees("第 7 步，共 8 步 · 服務暫停中"))
        self.until(lambda: self.sees("升級中斷"))  # 程序不在了，例如重新開機
        self.assertTrue(self.sees("停在第 7 步，共 8 步：套用新版本"))
        self.assertEqual([self.texts().count(text) for text in ("完成", "中斷", "沒有執行")], [6 + 1, 1, 1], "另一個「完成」是按鈕")
        self.shot("24-升級中斷")

    def test_upgrading_a_stopped_deployment_does_not_claim_it_is_running(self):
        for name in SERVICES:
            self.set_box(name, state="exited")
        self.open()
        with progress.operation_lock(self.path):
            running = progress.Progress(self.path, "upgrade", STEPS, from_version=OLD, to_version=NEW)
            running.step("download")
            self.until(lambda: self.sees("第 2 步，共 8 步"))
            self.go("總覽")
            self.assertEqual(self.texts().count("已停止"), len(SERVICES))
            self.assertFalse(self.sees("照常執行"))

    def test_work_stays_current_while_the_app_is_updated(self):
        self.set_state(work={"telenexus": [[3, 2]], "agent-runner": [[0, 0]]})
        self.patch(mock.patch.object(desktop, "WORK_SECONDS", 1))
        self.open()
        self.until(lambda: self.stat("work") == ("3", "另有 2 個排隊中"))
        with progress.operation_lock(self.path):
            running = progress.Progress(self.path, "update-app", [("download", "下載")], from_version=OLD, to_version=NEW)
            running.step("download")
            self.until(lambda: self.operating("updates"))
            self.set_state(work={"telenexus": [[1, 0]], "agent-runner": [[0, 0]]})
            self.until(lambda: self.stat("work") == ("1", "沒有排隊的工作"))
            running.finish(False, "失敗了")
        self.until(lambda: self.sees("失敗了"))
        self.set_state(work={"telenexus": [[0, 0]], "agent-runner": [[0, 0]]})
        self.until(lambda: self.stat("work") == ("0", "沒有排隊的工作"))

    def test_work_is_looked_up_again_when_an_upgrade_ends(self):
        self.open()
        with progress.operation_lock(self.path):
            running = progress.Progress(self.path, "upgrade", STEPS, from_version=OLD, to_version=NEW)
            running.step("download")
            self.until(lambda: self.stat("work") == ("—", "升級期間不查詢"))
            self.set_state(work={"telenexus": [[1, 0]], "agent-runner": [[0, 0]]})
            self.settle(1.5)
            self.assertEqual(self.stat("work")[0], "—")
            running.finish(True, "好了")
        self.until(lambda: self.stat("work")[0] == "1")

    def test_window_opened_while_the_upgrade_replaces_files(self):
        self.set_state(fail={"config": "empty compose file"})
        with progress.operation_lock(self.path):
            running = progress.Progress(self.path, "upgrade", STEPS, from_version=OLD, to_version=NEW)
            running.step("install")
            self.app.activate()
            self.window = self.app.get_active_window()
            self.until(lambda: self.operating("updates"))
            self.go("總覽")
            self.until(lambda: self.sees("升級進行中，暫時讀不到服務狀態"))
            self.set_state(fail={})
            self.until(lambda: self.sees("第 7 步，共 8 步 · 服務暫停中"))

    def test_only_one_operation_at_a_time(self):
        self.set_state(work={"telenexus": [[0, 0]], "agent-runner": [[0, 0]]})
        answer, update = threading.Event(), releases.Update(OLD, NEW, "內容")
        self.addCleanup(answer.set)
        self.patch(mock.patch.object(releases, "check_update", lambda current: answer.wait(20) and update))
        self.open()
        self.go("更新與備份")
        self.press("檢查更新")
        self.go("總覽")
        real, asked = Deployment.work, threading.Event()
        self.addCleanup(asked.set)
        with mock.patch.object(Deployment, "work", lambda deployment: asked.wait(20) and real(deployment)):
            self.press("停止")
            self.assertEqual(set(self.controls().values()), {False}, "確認期間不能再按")
            self.set_state(fail={"stop": "壞掉了"})
            asked.set()
            self.until(lambda: self.sees("停止服務失敗"))
        answer.set()  # 這時才查到新版
        self.until(lambda: self.sees("停止服務還在進行，或結果還沒看過"))
        self.assertIsNone(self.window.get_visible_dialog())
        self.window._launch("upgrade", NEW)
        self.window._update_app(NEW)
        self.assertEqual([launched[0] for launched in self.launches], ["stop"])
        self.assertTrue(self.sees("停止服務失敗"))

    def test_late_answers_do_not_replace_newer_ones(self):
        """操作之前查到的狀態與工作數，操作之後才回來。"""
        self.open()
        self.until(lambda: self.stat("work")[0] == "0")
        window, release, read, done = self.window, threading.Event(), [], []
        window._stop_timers()  # 否則計時器會再查一次，蓋掉要檢查的結果
        self.until(lambda: not window.refreshing)
        self.addCleanup(release.set)
        real = desktop.in_background

        def late(work, finish):
            def answer():
                result = work()
                read.append(1)
                release.wait(20)
                return result

            real(answer, lambda *result: (finish(*result), done.append(1)))

        with mock.patch.object(desktop, "in_background", late):
            window.refresh()
            window._look_at_work()
        self.until(lambda: len(read) == 2)
        self.set_box("memoria", state="exited")
        self.set_state(work={"telenexus": [[3, 0]], "agent-runner": [[0, 0]]})
        window._leave_operation()
        self.until(lambda: self.sees("長期記憶已停止") and self.stat("work")[0] == "3")
        release.set()
        self.until(lambda: len(done) == 2)
        self.assertTrue(self.sees("長期記憶已停止"))
        self.assertEqual(self.stat("work")[0], "3")

    def test_work_is_not_looked_up_while_out_of_sight(self):
        self.open()
        self.until(lambda: self.stat("work")[0] == "0")
        self.set_state(work={"telenexus": [[3, 0]], "agent-runner": [[0, 0]]})
        with mock.patch.object(self.window, "is_suspended", lambda: True):
            self.window._look_at_work()
            self.settle(1.5)
            self.assertEqual(self.stat("work")[0], "0")
        self.until(lambda: self.stat("work")[0] == "3")  # 看得到之後馬上查

    def test_services_are_read_again_when_the_step_changes(self):
        self.open()
        self.window._stop_timers()  # 只剩換步驟時的查詢
        self.until(lambda: not self.window.refreshing)
        with progress.operation_lock(self.path):
            running = progress.Progress(self.path, "upgrade", STEPS, from_version=OLD, to_version=NEW)
            running.step("stop")
            self.window.poll_progress()
            self.until(lambda: not self.window.refreshing)
            for name in SERVICES:
                self.set_box(name, state="exited")
            self.go("總覽")
            self.assertEqual(self.texts().count("正常"), len(SERVICES))
            running.step("backup")
            self.window.poll_progress()
            self.until(lambda: self.texts().count("已停止") == len(SERVICES))
            answers = []  # 上一次查詢還沒回來就換了步驟：回來的是舊狀態，要再查一次
            with mock.patch.object(self.window, "in_background", lambda work, done: answers.append(done)):
                self.window.refresh()
                self.window.refresh()  # 定時的查詢不必排隊
                self.assertEqual(len(answers), 1)
                running.step("verify")
                self.window.poll_progress()
                self.assertEqual(len(answers), 1)
                answers[0](None, OperationError("舊的"))
                self.assertEqual(len(answers), 2)
                answers[1](None, OperationError("新的"))
                self.assertEqual(len(answers), 2)

    # --- SCN-007 ----------------------------------------------------------

    def log(self) -> str:
        buffer = self.window.logs.text.get_buffer()
        return buffer.get_text(*buffer.get_bounds(), False)

    def loaded(self) -> bool:
        return self.window.logs.reload.get_label() == "重新讀取"

    def reload(self) -> None:
        self.until(self.loaded)
        self.press("重新讀取")

    def pick(self, title: str) -> None:
        titles = [item.get_string() for item in self.window.logs.service.get_model()]
        self.window.logs.service.set_selected(titles.index(title))

    def test_logs_by_service_reload_and_copy(self):
        line = lambda second, text: ["stdout", f"2026-01-01T00:00:{second:02}.000000000Z {text}"]  # noqa: E731
        self.set_state(logs={"telenexus": [line(1, f"收到 {TOKEN}")], "memoria": [line(2, "記住了")]})
        self.open()
        self.go("執行紀錄")
        self.until(lambda: "[長期記憶] 記住了" in self.log())
        self.assertIn("[主服務] 收到 ***", self.log())
        widths = {self.window.logs.text.create_pango_layout(text).get_pixel_size()[0] for text in ("iiii", "MMMM")}
        self.assertEqual(len(widths), 1, "紀錄要用等寬字型")
        self.assertNotIn(TOKEN, self.log())
        self.pick("長期記憶")
        self.until(lambda: self.log().endswith("記住了") and "收到" not in self.log())
        self.assertNotIn("[長期記憶]", self.log())
        self.set_state(logs={"memoria": [line(2, "記住了"), line(3, "又一筆")]})
        self.reload()
        self.until(lambda: "又一筆" in self.log())
        self.press("複製")
        copied = []
        self.window.get_clipboard().read_text_async(None, lambda board, result: copied.append(board.read_text_finish(result)))
        self.until(lambda: copied)
        self.assertEqual(copied[0], self.log())

    def test_newest_logs_are_in_view(self):
        self.set_state(logs={"memoria": [], "telenexus": [["stdout", f"2026-01-01T00:00:00.000000000Z 第 {n} 行"] for n in range(500)]})
        self.open()

        def at_the_end() -> bool:
            bar = self.window.logs.scroll.get_vadjustment()
            return bar.get_upper() > bar.get_page_size() * 2 and bar.get_value() + bar.get_page_size() > bar.get_upper() - 30

        self.go("執行紀錄")
        self.until(lambda: "第 499 行" in self.log())
        self.until(at_the_end)
        self.pick("長期記憶")
        self.until(lambda: self.sees("還沒有紀錄"))
        self.pick("主服務")
        self.until(lambda: "第 499 行" in self.log())
        self.until(at_the_end)
        self.window.logs.scroll.get_vadjustment().set_value(0)
        self.reload()
        self.until(at_the_end)

    def test_repeated_reloads_read_once(self):
        self.open()
        self.go("執行紀錄")
        self.until(self.loaded)
        answers = []
        with mock.patch.object(self.window, "in_background", lambda work, done: answers.append((work, done))):
            for _ in range(5):
                self.window.logs.reload.emit("clicked")
            self.assertEqual(len(answers), 1)
            answers[0][1](answers[0][0](), None)
            self.window.logs.reload.emit("clicked")
            self.assertEqual(len(answers), 2)

    def test_reload_keeps_the_keyboard_focus(self):
        self.open()
        self.go("執行紀錄")
        self.until(self.loaded)
        self.window.logs.reload.grab_focus()
        self.reload()
        self.assertIs(self.window.get_focus(), self.window.logs.reload)
        self.until(self.loaded)
        self.assertIs(self.window.get_focus(), self.window.logs.reload)

    def test_changing_service_hides_the_previous_logs(self):
        self.open()
        self.go("執行紀錄")
        self.until(lambda: "telenexus started" in self.log())
        with mock.patch.object(self.window, "in_background"):  # 還沒讀完
            self.pick("長期記憶")
        self.assertEqual(self.log(), "")
        self.assertFalse(self.window.logs.copy.is_sensitive())

    def test_logs_of_stopped_missing_and_unreadable_services(self):
        for name in SERVICES:
            self.set_box(name, state="exited")
        self.open()
        self.go("執行紀錄")
        self.until(lambda: "agent-runner started" in self.log())
        self.pick("長期記憶")
        self.until(lambda: "memoria started" in self.log())
        self.set_state(logs={"memoria": []})
        self.reload()
        self.until(lambda: self.sees("還沒有紀錄"))
        self.assertFalse(self.window.logs.copy.is_sensitive())
        self.set_state(fail={"logs memoria": "driver does not support reading"})
        self.reload()
        self.until(lambda: self.sees("driver does not support reading"))
        self.pick("全部服務")
        self.until(lambda: self.sees("讀不到這些服務的紀錄：長期記憶"))
        self.assertIn("telenexus started", self.log())
        self.set_state(fail={"version": "Cannot connect to the Docker daemon"})
        self.reload()
        self.until(lambda: self.sees("連不到 Docker"))
        self.assertEqual(self.log(), "", "不能留著舊的紀錄，讓人以為是現在的")

    def test_late_logs_do_not_replace_the_chosen_service(self):
        self.open()
        self.go("執行紀錄")
        self.until(lambda: "telenexus started" in self.log())
        answers = []
        with mock.patch.object(self.window, "in_background", lambda work, done: answers.append((work, done))):
            self.pick("長期記憶")
            self.pick("主服務")
            self.window._select("logs")  # 焦點移到側欄時同一頁會再選一次，不必重讀
        self.assertEqual(len(answers), 2)
        for work, done in reversed(answers):
            done(work(), None)
        self.assertIn("telenexus started", self.log())
        self.assertNotIn("memoria", self.log())

    def test_chosen_service_stays_while_it_exists(self):
        self.open()
        self.go("執行紀錄")
        self.pick("長期記憶")
        self.set_box("memoria-ui")
        self.until(lambda: self.window.logs.service.get_model().get_n_items() == len(SERVICES) + 2)
        self.assertEqual(self.window.logs.selected, "memoria")
        boxes = self.state["boxes"]
        del boxes["memoria"]
        self.set_state(boxes=boxes)
        self.until(lambda: self.window.logs.selected is None)
        self.until(lambda: "telenexus started" in self.log())

    # --- SCN-008 ----------------------------------------------------------

    def test_closed_window_ignores_late_answers(self):
        self.open()
        done = mock.Mock()
        self.window.in_background(lambda: time.sleep(0.2), done)
        self.window.close()
        self.until(lambda: not self.app.get_windows())
        self.settle(0.5)
        done.assert_not_called()

    def test_appearance_applies_now_and_next_time(self):
        self.open()
        self.go("設定")
        self.window.settings.appearance.set_selected(2)
        self.assertTrue(self.manager.get_dark())
        self.assertEqual(config.load_appearance(), "dark")
        self.window.settings.appearance.set_selected(1)
        self.assertFalse(self.manager.get_dark())
        self.close()
        self.manager.set_color_scheme(Adw.ColorScheme.DEFAULT)
        config.save_appearance("dark")
        with mock.patch.object(Adw.Application, "do_startup"), mock.patch.object(theme, "apply"):
            self.app.do_startup()  # 下次開啟
        self.open()
        self.assertTrue(self.manager.get_dark())
        self.assertEqual(self.window.settings.appearance.get_selected(), 2)
        with mock.patch.object(config, "save_appearance", side_effect=OSError(28, "空間不足")):
            self.window.settings.appearance.set_selected(0)
        self.assertEqual(self.manager.get_color_scheme(), Adw.ColorScheme.DEFAULT)
        self.until(lambda: self.sees("無法保留到下次開啟：空間不足"))

    def other_deployment(self) -> Path:
        other = self.root / "另一個"
        (other / "backups").mkdir(parents=True)
        (other / "docker-compose.yml").write_text(compose_text(NEW))
        return other

    def test_manage_another_deployment(self):
        config.save_deployment(self.path)
        config.save_appearance("light")
        other = self.other_deployment()
        self.open()
        self.go("設定")
        old = self.window
        with mock.patch.object(settings.Gtk, "FileDialog") as chooser:
            chooser.return_value.select_folder_finish.return_value.get_path.return_value = str(other)
            self.press("更改")
            chooser.return_value.select_folder.call_args.args[2](None, None)
        self.set_state(working_dir=str(other))
        self.window = self.app.get_active_window()
        self.assertIsNot(self.window, old)
        self.assertEqual((self.window.path, self.app.path, config.load_deployment()), (other, other, other))
        self.assertEqual(config.load_appearance(), "light", "其他設定要保留")
        self.assertEqual((old.timers, len(self.app.get_windows())), ([], 1))
        done = mock.Mock()
        old.in_background(lambda: "晚到的結果", done)
        self.settle(0.3)
        done.assert_not_called()
        self.until(lambda: self.sees(f"TeleNexus {NEW}"))
        self.assertTrue(self.sees("已改成管理這個部署"))
        self.go("設定")
        self.assertTrue(self.sees(str(other)))
        self.window.settings.manage(other)
        self.until(lambda: self.sees("已經在管理這個部署"))

    def test_wrong_folder_keeps_the_current_deployment(self):
        config.save_deployment(self.path)
        source = self.root / "原始碼"
        source.mkdir()
        self.open()
        self.go("設定")
        window = self.window
        for path, reason in ((source, "找不到部署目錄"), (source, "不是用安裝程式建立"), (None, "不在這台電腦上")):
            if reason.startswith("不是"):
                (source / "docker-compose.yml").write_text("services: {a: {build: .}}")
            window.settings.manage(path)
            dialog = self.dialog()
            self.assertEqual(dialog.get_heading(), "沒有更改管理的部署")
            self.assertIn(reason, dialog.get_body())
            self.assertNotIn("curl", dialog.get_body())
            dialog.force_close()
            self.until(lambda: window.get_visible_dialog() is None)
        with mock.patch.object(config, "save_deployment", side_effect=OSError(28, "空間不足")):
            window.settings.manage(self.other_deployment())
        self.assertIn("空間不足", self.dialog().get_body())
        self.assertIs(self.app.get_active_window(), window)
        self.assertEqual((window.path, config.load_deployment()), (self.path, self.path))

    def test_deployment_cannot_change_during_an_operation(self):
        other = self.other_deployment()
        self.open()
        with progress.operation_lock(self.path):
            running = progress.Progress(self.path, "stop", [("stop", "停止服務")])
            running.step("stop")
            self.until(lambda: self.operating("overview"))
            self.go("設定")
            self.assertFalse(self.window.settings.change.is_sensitive())
            self.window.settings.manage(other)  # 選資料夾的視窗開著時，操作才開始
            self.assertEqual(self.window.path, self.path)
            running.finish(True, "好了")
        self.until(lambda: self.window.settings.change.is_sensitive())

    def test_missing_deployment_can_be_chosen_from_the_window(self):
        self.app.path = self.root / "搬走了"
        self.open()
        for page in ("總覽", "執行紀錄"):
            self.go(page)
            self.until(lambda: self.sees("找不到部署目錄") and self.sees("請選擇裡面有 docker-compose.yml 的資料夾"))
            self.assertFalse(self.sees("curl"), page)
        self.go("總覽")
        self.assertTrue(self.sees("無法管理 TeleNexus"))
        self.press("選擇部署資料夾")
        self.until(lambda: self.sees("管理的部署"))
        self.assertTrue(self.window.settings.change.is_sensitive())
        self.window.settings.manage(self.path)
        self.window = self.app.get_active_window()
        self.until(lambda: self.sees("服務正常執行中"))

    def test_version_and_project_address(self):
        self.open()
        self.go("設定")
        self.assertTrue(self.sees("桌面程式版本") and self.sees("https://github.com/raybird/telenexus"))
        with mock.patch.object(desktop.Gtk, "UriLauncher") as launcher:
            self.window.settings.project.emit("activated")
        self.assertEqual(launcher.call_args.kwargs["uri"], "https://github.com/raybird/telenexus")

    # --- SCN-006 ----------------------------------------------------------

    def assert_keyboard_works(self):
        focus = self.window.get_focus()
        self.assertTrue(focus is None or focus.get_mapped(), f"焦點在看不見的 {focus and self.describe(focus)}")
        self.assertTrue(self.window.child_focus(Gtk.DirectionType.TAB_FORWARD))
        self.assertTrue(self.window.get_focus().get_mapped())

    def test_focus_stays_on_the_page_in_view(self):
        self.open()
        with progress.operation_lock(self.path):
            running = progress.Progress(self.path, "upgrade", STEPS, from_version=OLD, to_version=NEW)
            running.step("download")
            self.until(lambda: self.operating("updates"))
            self.go("總覽")
            self.window.overview.follow.grab_focus()
            running.finish(False, "失敗的原因")
        self.until(lambda: self.sees("查看結果"))
        self.assertEqual(self.window.get_focus(), self.window.overview.follow)
        self.assert_keyboard_works()
        self.press("查看結果")
        self.until(lambda: self.sees("失敗的原因"))
        self.assertEqual(self.window.get_focus(), self.window.updates.operation.done)
        self.press("完成")
        self.until(lambda: self.window.updates.check.is_sensitive())
        self.window.updates.check.grab_focus()
        self.set_state(fail={"version": "Cannot connect to the Docker daemon"})
        self.until(lambda: self.window.overview.get_visible_child_name() == "problem")
        self.assert_keyboard_works()

    def test_focus_stays_in_the_sidebar_when_it_covers_the_page(self):
        self.open()
        self.window.set_default_size(400, 600)
        self.until(lambda: self.window.split.get_collapsed())
        with progress.operation_lock(self.path):
            running = progress.Progress(self.path, "upgrade", STEPS, from_version=OLD, to_version=NEW)
            self.until(lambda: self.operating("updates"))
            self.window.split.set_show_content(False)
            self.settle(0.6)
            self.window.navigation.get_row_at_index(1).grab_focus()
            running.finish(False, "失敗的原因")
        self.until(lambda: self.window.shown_operation["status"] == "failed")
        self.assert_keyboard_works()

    def test_failed_stop_is_mentioned_on_the_updates_page(self):
        self.open()
        with progress.operation_lock(self.path):
            running = progress.Progress(self.path, "stop", [("stop", "停止服務")])
            running.step("stop")
            self.until(lambda: self.operating("overview"))
            self.go("更新與備份")
            self.assertTrue(self.sees("停止服務進行中") and self.sees("查看進度"))
            running.finish(False, "停不下來")
        self.until(lambda: self.sees("停止服務失敗"))
        self.shot("25-另一頁的結果")
        self.assert_keyboard_works()
        self.press("查看結果")
        self.until(lambda: self.sees("停不下來"))
        self.assertEqual(self.window.get_focus(), self.window.overview.operation.done)
        self.press("完成")
        self.until(lambda: self.sees("服務正常執行中"))
        self.go("更新與備份")
        self.assertFalse(self.sees("查看結果"))

    def test_every_page_fits_the_smallest_window(self):
        (self.path / "data/ai-config.override.yaml").write_text("model: openrouter/deepseek-v4-flash-long-name-free\n")
        (self.path / "data/model-health-state.json").write_text(json.dumps({
            "status": "failing", "signature": "unknown:1", "since": 1798695631431, "model": "openrouter/deepseek-v4-flash-long-name-free",
        }))  # fmt: skip
        self.make_backup("20260301-080000-v2.45.0-to-v2.46.0")
        self.open()
        self.until(lambda: self.sees("沒有排隊的工作"))
        settings = Gtk.Settings.get_default()
        dpi = settings.get_property("gtk-xft-dpi")
        self.addCleanup(settings.set_property, "gtk-xft-dpi", dpi)
        for width, scale in ((360, 1), (600, 1), (760, 1), (560, 1.5), (1000, 1.5)):
            settings.set_property("gtk-xft-dpi", int(96 * 1024 * scale))
            self.window.set_default_size(width, 600)
            self.settle(0.6)
            self.assertLessEqual(self.window.get_width(), width)
            for title in ("總覽", "更新與備份", "執行紀錄", "設定"):
                self.go(title)
                self.window.split.set_show_content(True)
                self.settle(0.3)
                page = self.window.pages
                for widget in self.widgets(page):
                    if not isinstance(widget, (Gtk.Label, Gtk.Button, Gtk.Box, Adw.ActionRow)):
                        continue  # 捲軸的裝飾會超出一點
                    ok, bounds = widget.compute_bounds(self.window)  # 頁面本身也會被撐大，所以和視窗比
                    if ok and bounds.get_width():
                        self.assertGreaterEqual(bounds.get_x(), -1, (width, scale, widget))
                        self.assertLessEqual(bounds.get_x() + bounds.get_width(), self.window.get_width() + 1, (width, scale, widget))
                    if isinstance(widget, Gtk.Label):
                        self.assertFalse(widget.get_layout().is_ellipsized(), (width, scale, widget.get_label()))
                self.shot(f"23-{title}-{width}-{scale}")
        settings.set_property("gtk-xft-dpi", dpi)
        self.window.set_default_size(400, 600)
        self.settle(0.6)
        self.assertTrue(self.window.split.get_collapsed())
        self.window.split.set_show_content(False)  # 返回鍵
        self.settle(0.5)
        self.assertTrue(self.sees("更新與備份"))
        self.window.navigation.get_row_at_index(1).activate()
        self.until(lambda: self.window.split.get_show_content() and self.sees("服務版本"))

    def describe(self, widget) -> str:
        return f"{type(widget).__name__}:{self.button_text(widget) or widget.get_tooltip_text() if isinstance(widget, Gtk.Button) else widget.get_name()}"

    def test_keyboard_reaches_everything_and_buttons_have_names(self):
        self.make_backup("20260301-080000-v2.45.0-to-v2.46.0")
        self.open()
        for title, expected in (("總覽", {"重新啟動", "停止", "開啟主控台"}), ("更新與備份", {"檢查更新"}), ("執行紀錄", {"重新讀取", "複製"}), ("設定", {"更改"})):
            self.go(title)
            self.until(self.loaded)
            self.window.set_focus(None)
            reached = []
            while self.window.child_focus(Gtk.DirectionType.TAB_FORWARD) and self.window.get_focus() not in reached:
                reached.append(self.window.get_focus())
            self.assertEqual(self.window.content.get_title(), title, "Tab 不能切換頁面")
            controls = [w for w in self.widgets(self.window.pages) if isinstance(w, Gtk.Button) or (isinstance(w, Adw.ActionRow) and w.get_activatable())]
            self.assertGreaterEqual({self.button_text(w) for w in controls if isinstance(w, Gtk.Button)}, expected)
            for control in controls:
                self.assertIn(control, reached, f"{title}：Tab 到不了 {self.describe(control)}；{[self.describe(w) for w in reached]}")
                if isinstance(control, Gtk.Button):
                    self.assertTrue(self.button_text(control) or control.get_tooltip_text())


for name in [name for name in dir(WindowTest) if name.startswith("test_")]:
    for borrower in (SelfUpdateTest, LookTest):
        setattr(borrower, name, None)  # 只借用操作視窗的方法，不重跑原本的案例


class RestartTest(CoreCase):
    """真的按下更新：同一個程序換成新版，並重新取得應用程式名稱。"""

    DRIVER = """
import sys
sys.argv = sys.argv[1:]
sys.path.insert(0, sys.argv[0].rpartition("/")[0])
import threading
from unittest import mock
from telenexus_desktop import app, releases, worker
url = sys.argv.pop()
if not url:  # 更新已經完成，只有這個程序還是舊版
    app.VERSION = "v2.45.0"
    sys.exit(app.main())
releases.LATEST_URL, releases.TAG_URL = url + "/latest", url + "/tags/{tag}"

def press():
    window = app.Gtk.Application.get_default().get_active_window()
    if window and window.banner.get_revealed():
        window.banner.emit("button-clicked")
        return False
    return True

def start_worker(path, operation, target=None, interrupt=False):  # 留在同一個程序，才會連到假的 release 伺服器
    thread = threading.Thread(target=worker.execute, args=(path, operation, target, interrupt), daemon=True)
    thread.start()
    return mock.Mock(poll=lambda: None if thread.is_alive() else 0, returncode=0)

app.launch.start_worker = start_worker
app.GLib.timeout_add(100, press)
sys.exit(app.main())
"""

    def test_process_becomes_the_new_version(self):
        server = ReleaseServer(self)
        server.publish(make_source(self.root / "newer", NEWER))
        installer.install(self.old, self.path)
        self.assert_becomes_new(server.url)

    def test_update_finished_before_the_window_opened(self):
        installer.install(make_source(self.root / "newer", NEWER), self.path)
        with progress.operation_lock(self.path):
            progress.Progress(self.path, "update-app", worker.APP_STEPS, to_version=NEWER).finish(True, "完成")
        self.assert_becomes_new("")

    def assert_becomes_new(self, url: str) -> None:
        program = installer.app_dir() / "telenexus-desktop"
        env = {**os.environ, "https_proxy": "http://127.0.0.1:1"}  # 換成新版之後不連到真的 GitHub
        process = subprocess.Popen(
            [sys.executable, "-B", "-c", self.DRIVER, str(program), url], env=env, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )  # fmt: skip
        self.addCleanup(process.wait)
        self.addCleanup(os.killpg, process.pid, signal.SIGKILL)  # 連同它正在執行的假 docker

        def owner() -> str:
            call = ["gdbus", "call", "--session", "--dest", "org.freedesktop.DBus", "--object-path", "/", "--method",
                    "org.freedesktop.DBus.GetConnectionUnixProcessID", desktop.APP_ID]  # fmt: skip
            return subprocess.run(call, capture_output=True, text=True, check=False).stdout

        end = time.monotonic() + 40
        while True:
            self.assertIsNone(process.poll(), "程序結束了")
            command = Path(f"/proc/{process.pid}/cmdline").read_bytes().decode().split("\0")
            if command[1:2] == [str(program)] and str(process.pid) in owner():
                break
            self.assertLess(time.monotonic(), end, command)
            time.sleep(0.1)
        self.assertEqual(command[2:], [str(self.path), ""], "繼續管理同一個部署")
        self.assertTrue(tree(installer.app_dir()) == tree(self.root / "newer"))
        self.assertEqual(self.actions(), [])
        time.sleep(1)
        self.assertIsNone(process.poll(), "新版要持續執行")


if __name__ == "__main__":
    unittest.main()
