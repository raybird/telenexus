"""issue 0035 SCN-002～009、issue 0036 SCN-004～007：實際開視窗操作。沒有 GTK 或螢幕時略過。

    xvfb-run -a dbus-run-session -- /usr/bin/python3 -B -m unittest discover -s tests/desktop -p test_window.py
設定 SHOTS=<目錄> 會把每個畫面存成 PNG。
"""

import os
import re
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from support import NEW, OLD, SERVICES, DesktopCase
from telenexus_desktop import installer, launch, progress, releases, worker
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
            self.assertLess(time.monotonic(), end, f"等不到；畫面文字：{self.texts()}；{self.window.op_detail_text.get_label()}")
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
        self.assertIn(OLD, self.texts())
        self.assertTrue(self.sees("桌面程式版本"))
        self.settle(0.5)
        self.shot("13-桌面程式有新版")
        self.press("更新")
        self.until(lambda: self.window.stack.get_visible_child_name() == "operation")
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
                self.until(lambda: self.sees("服務正常執行中"))
        self.until(lambda: self.sees("升級完成"))
        self.assertEqual([item[0] for item in self.launches], ["update-app", "update-app", "upgrade"])


for name in [name for name in dir(WindowTest) if name.startswith("test_")]:
    setattr(SelfUpdateTest, name, None)  # 只借用操作視窗的方法，不重跑原本的案例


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
            [sys.executable, "-B", "-c", self.DRIVER, str(program), url], env=env, stderr=subprocess.DEVNULL
        )
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)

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
