"""issue 0035 SCN-002～009：實際開視窗操作。沒有 GTK 或螢幕時略過。

    xvfb-run -a dbus-run-session -- /usr/bin/python3 -B -m unittest discover -s tests/desktop -p test_window.py
設定 SHOTS=<目錄> 會把每個畫面存成 PNG。
"""

import os
import re
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from support import NEW, OLD, SERVICES, DesktopCase
from telenexus_desktop import launch, progress, releases, worker
from telenexus_desktop.shell import OperationError

try:
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gtk

    if not Gtk.init_check():
        raise ImportError("沒有螢幕")
except (ImportError, ValueError) as error:
    raise unittest.SkipTest(f"無法開視窗：{error}") from error

from telenexus_desktop import app as desktop  # noqa: E402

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
            window._stop_timers()
            window.destroy()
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
            self.assertLess(time.monotonic(), end, f"等不到；畫面文字：{self.texts()}")
            self.settle(0.02)

    def open(self) -> None:
        self.app.activate()
        self.window = self.app.get_active_window()
        self.until(lambda: self.window.stack.get_visible_child_name() != "loading")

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

    def press(self, text: str) -> None:
        found = [w for w in self.widgets() if isinstance(w, Gtk.Button) and (w.get_label() or "").replace("_", "") == text]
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
        snapshot = Gtk.Snapshot()
        Gtk.WidgetPaintable(widget=self.window).snapshot(snapshot, width, height)
        texture = self.window.get_renderer().render_texture(snapshot.to_node(), None)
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
        self.assertFalse(self.window.console.is_sensitive())
        self.shot("3-已停止")

    def test_problem_explains_what_to_do_and_recovers(self):
        self.set_state(fail={"version": "permission denied while trying to connect"})
        self.open()
        self.assertTrue(self.sees("無法管理 TeleNexus") and self.sees("docker"))
        self.assertEqual(self.window.get_focus(), self.window.retry)
        self.shot("4-沒有權限")
        self.set_state(fail={})
        self.press("重試")
        self.until(lambda: self.sees("服務正常執行中"))

    def test_stop_without_work_needs_no_confirmation(self):
        self.open()
        self.press("停止")
        self.until(lambda: self.window.stack.get_visible_child_name() == "operation")
        self.until(lambda: self.window.stack.get_visible_child_name() == "main")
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
        self.press("檢查更新")
        return self.dialog()

    def test_upgrade_shows_steps_and_survives_closing_the_window(self):
        self.set_state(work={"telenexus": [[0, 0], [1, 0]], "agent-runner": [[0, 0]]})
        self.open()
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
        self.set_state(fail={"up": "port is already allocated"})
        self.open()
        self.press("啟動")
        self.until(lambda: self.sees("啟動服務失敗"))
        self.assertTrue(self.window.op_detail.get_visible())
        self.assertIn("port is already allocated", self.window.op_detail_text.get_label())
        self.press("完成")
        self.until(lambda: self.sees("服務已停止"))

    def test_latest_version_and_offline(self):
        self.open()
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

    def test_operation_started_elsewhere_is_shown(self):
        self.open()
        with progress.operation_lock(self.path):
            progress.Progress(self.path, "restart", [("stop", "停止服務")])
            self.until(lambda: self.sees("重新啟動服務進行中"))
        self.until(lambda: self.sees("中斷"))

    def test_every_icon_exists_in_the_standard_theme(self):
        self.open()
        source = Path(desktop.__file__).read_text()
        names = set(re.findall(r'"([a-z]+(?:-[a-z]+)*-symbolic)"', source))
        self.assertGreater(len(names), 5)
        for theme in ("Adwaita", "Yaru"):
            icons = Gtk.IconTheme(theme_name=theme)
            for name in names if Path("/usr/share/icons", theme).exists() else ():
                self.assertTrue(icons.has_icon(name), f"{theme} 沒有 {name}")

    def test_release_notes_are_readable_text(self):
        text = desktop.plain_notes("## 2.46.0\n\n- **新** `x` 見 [說明](https://a.b)\n  - 子項")
        self.assertEqual(text, "2.46.0\n\n• 新 x 見 說明\n  • 子項")

    def test_window_is_usable_when_narrow(self):
        self.open()
        self.window.set_default_size(360, 420)
        self.settle(0.5)
        self.assertLessEqual(self.window.get_width(), 380)
        self.shot("12-最小尺寸")


if __name__ == "__main__":
    unittest.main()
