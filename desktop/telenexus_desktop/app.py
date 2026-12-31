"""控制視窗。只負責顯示與確認；實際操作由 worker 程序執行，視窗讀它的進度檔。"""

from __future__ import annotations

import argparse
import re
import sys
import threading
import time
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk, Pango  # noqa: E402

from . import launch, releases  # noqa: E402
from .config import load_deployment  # noqa: E402
from .deployment import Deployment, Problem, Status, Work  # noqa: E402
from .installer import is_installed_copy, running_version  # noqa: E402
from .progress import TITLES, read_progress, state_dir  # noqa: E402
from .shell import OperationError, Redactor  # noqa: E402

APP_ID = "io.github.raybird.TeleNexus"
VERSION = running_version()  # 啟動時就讀：更新之後，檔案已經是新版，這個程序還是舊版
CAN_UPDATE = is_installed_copy()
REFRESH_SECONDS = 5
OVERALL = {
    "running": ("服務正常執行中", "object-select-symbolic", "success"),
    "starting": ("服務啟動中", "content-loading-symbolic", "accent"),
    "partial": ("部分服務異常", "dialog-warning-symbolic", "warning"),
    "stopped": ("服務已停止", "media-playback-stop-symbolic", "dim-label"),
}
STEP_ICONS = {"done": "object-select-symbolic", "failed": "dialog-error-symbolic", "waiting": "content-loading-symbolic"}
STEP_TEXT = {"done": "完成", "failed": "失敗", "waiting": "等待中", "running": "進行中"}


def in_background(work, done) -> None:
    """在執行緒做事，結果回到主執行緒：done(結果, 錯誤)。"""

    def run():
        try:
            result, error = work(), None
        except OperationError as caught:
            result, error = None, caught
        except Exception as caught:  # noqa: BLE001 - 視窗要顯示原因，不能只在終端機留下追蹤
            result, error = None, OperationError("發生沒有預期的錯誤。", repr(caught))
        GLib.idle_add(lambda: done(result, error) and False)

    threading.Thread(target=run, daemon=True).start()


def label(text: str = "", *classes: str, selectable: bool = False) -> Gtk.Label:
    return Gtk.Label(label=text, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, selectable=selectable, css_classes=classes)


def short_label(text: str, *classes: str) -> Gtk.Label:
    return Gtk.Label(label=text, css_classes=classes)


def plain_notes(markdown: str) -> str:
    """更新紀錄是 Markdown；視窗只需要讀得順的純文字。"""
    text = re.sub(r"^#+ +", "", markdown, flags=re.MULTILINE)
    text = re.sub(r"^( *)[-*] +", r"\1• ", text, flags=re.MULTILINE)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return re.sub(r"\*\*|`", "", text)


def replace_rows(box: Gtk.ListBox, rows: list[Gtk.Widget]) -> None:
    box.remove_all()
    for row in rows:
        box.append(row)


class Window(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application, path: Path, check_upgrade: bool = False) -> None:
        super().__init__(application=app, title="TeleNexus", default_width=480, default_height=680)
        self.set_size_request(360, 420)
        self.path = path
        self.check_upgrade = check_upgrade  # 讀到狀態後接著確認升級服務
        self.status: Status | None = None
        self.launched: tuple | None = None  # （程序, 開始時間）：進度檔還沒換成這一次的
        self.shown_operation: dict | None = None
        self.refreshing = False
        self.epoch = 0  # 每次操作後加一；操作前就開始查的狀態已經過時
        self.last_rows: list = []
        self.timers: list[int] = []
        self.app_update = ""  # 桌面程式可以更新到的版本
        self.pending_upgrade: releases.Update | None = None  # 更新桌面程式之後要接著升級

        self.toasts = Adw.ToastOverlay()
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        for name, page in {
            "loading": Adw.StatusPage(title="讀取狀態中", child=Adw.Spinner(width_request=48, height_request=48)),
            "problem": self._problem_page(),
            "main": self._main_page(),
            "operation": self._operation_page(),
        }.items():
            self.stack.add_named(page, name)
        self.toasts.set_child(self.stack)
        view = Adw.ToolbarView(content=self.toasts)
        view.add_top_bar(Adw.HeaderBar())
        self.banner = Adw.Banner(button_label="更新")
        self.banner.connect("button-clicked", lambda _b: self._update_app(self.app_update))
        view.add_top_bar(self.banner)
        self.stack.connect("notify::visible-child-name", lambda *_: self._show_banner())
        self.set_content(view)
        self.connect("close-request", self._on_close)

        self.timers = [
            GLib.timeout_add_seconds(1, self._tick, self.poll_progress),
            GLib.timeout_add_seconds(REFRESH_SECONDS, self._tick, self.refresh),
        ]
        self.poll_progress()  # 可能馬上就要換成新版並停掉計時器，所以放在它們之後
        self.refresh()
        self._look_for_app_update()

    def _tick(self, action) -> bool:
        action()
        return True

    def toast(self, text: str) -> None:
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=6))

    # --- 頁面 -------------------------------------------------------------

    @staticmethod
    def _scrolled(child: Gtk.Widget) -> Gtk.Widget:
        clamp = Adw.Clamp(child=child, maximum_size=560, margin_top=24, margin_bottom=24, margin_start=16, margin_end=16)
        return Gtk.ScrolledWindow(child=clamp, hscrollbar_policy=Gtk.PolicyType.NEVER)

    def _problem_page(self) -> Gtk.Widget:
        self.problem_text = label(selectable=True)
        self.problem_detail = label("", "dim-label", "caption", "monospace", selectable=True)
        self.retry = retry = Gtk.Button(label="重試", halign=Gtk.Align.CENTER, css_classes=["pill", "suggested-action"])
        retry.connect("clicked", lambda _b: self.refresh())
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        for child in (self.problem_text, self.problem_detail, retry):
            box.append(child)
        self.problem = Adw.StatusPage(icon_name="dialog-warning-symbolic", child=box)
        return self.problem

    def _main_page(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)

        self.overall_icon = Gtk.Image(pixel_size=56, accessible_role=Gtk.AccessibleRole.PRESENTATION)
        self.overall_title = label("", "title-1")
        self.overall_version = label("", "dim-label")
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for child in (self.overall_icon, self.overall_title, self.overall_version):
            hero.append(child)
        box.append(hero)

        self.console = Gtk.Button(label="開啟主控台", halign=Gtk.Align.CENTER, css_classes=["pill", "suggested-action"])
        self.console.connect("clicked", self._on_console)
        box.append(self.console)

        actions = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
        self.buttons = {}
        for operation, text in (("start", "啟動"), ("stop", "停止"), ("restart", "重新啟動")):
            button = Gtk.Button(label=text)
            button.connect("clicked", self._on_operation, operation)
            actions.append(button)
            self.buttons[operation] = button
        box.append(actions)

        services = Adw.PreferencesGroup(title="服務")
        self.services = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        services.add(self.services)
        box.append(services)

        updates = Adw.PreferencesGroup(title="版本")
        self.version_row = Adw.ActionRow(title="服務版本")
        self.update_button = Gtk.Button(label="檢查更新", valign=Gtk.Align.CENTER)
        self.update_button.connect("clicked", self._on_check_update)
        self.version_row.add_suffix(self.update_button)
        updates.add(self.version_row)
        updates.add(Adw.ActionRow(title="桌面程式版本", subtitle=VERSION or "沒有版本資訊"))
        folder = Adw.ActionRow(title="部署資料夾", subtitle=GLib.markup_escape_text(str(self.path)), activatable=True)
        folder.add_suffix(Gtk.Image(icon_name="folder-open-symbolic", accessible_role=Gtk.AccessibleRole.PRESENTATION))
        folder.connect("activated", lambda _r: self._open_folder(self.path))
        updates.add(folder)
        box.append(updates)
        return self._scrolled(box)

    def _operation_page(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        self.op_title = label("", "title-2")
        self.op_message = label()
        self.op_steps = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        self.op_restore = Adw.ActionRow(title="退回原本版本的命令", subtitle_selectable=True, css_classes=["property"])
        copy = Gtk.Button(icon_name="edit-copy-symbolic", valign=Gtk.Align.CENTER, tooltip_text="複製命令", css_classes=["flat"])
        copy.connect("clicked", self._on_copy_restore)
        self.op_restore.add_suffix(copy)
        self.op_backup = Adw.ActionRow(title="備份與紀錄", activatable=True, css_classes=["property"])
        self.op_backup.add_suffix(Gtk.Image(icon_name="folder-open-symbolic", accessible_role=Gtk.AccessibleRole.PRESENTATION))
        self.op_backup.connect("activated", lambda _r: self._open_folder(Path(self.shown_operation["backup"])))
        self.op_files = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        self.op_files.append(self.op_restore)
        self.op_files.append(self.op_backup)
        self.op_detail_text = label("", "caption", "monospace", selectable=True)
        self.op_detail_text.set_xalign(0)
        self.op_detail = Gtk.Expander(label="詳細輸出", child=self.op_detail_text)
        self.op_done = Gtk.Button(label="完成", halign=Gtk.Align.CENTER, css_classes=["pill", "suggested-action"])
        self.op_done.connect("clicked", self._on_operation_seen)
        for child in (
            self.op_title, self.op_message, self.op_files, self.op_steps, self.op_detail, self.op_done
        ):  # fmt: skip
            box.append(child)
        return self._scrolled(box)

    # --- 狀態 -------------------------------------------------------------

    @property
    def operating(self) -> bool:
        return self.stack.get_visible_child_name() == "operation"

    def refresh(self) -> None:
        if self.refreshing or self.operating:
            return
        self.refreshing = True

        def load() -> Status:
            deployment = Deployment(self.path)
            deployment.check()
            return deployment.status()

        epoch = self.epoch

        def done(status: Status | None, error: OperationError | None) -> None:
            if epoch == self.epoch:
                self.refreshing = False
                if not self.operating:
                    self._show_status(status, error)

        in_background(load, done)

    def _show_status(self, status: Status | None, error: OperationError | None) -> None:
        if error:
            self.problem.set_title("無法管理 TeleNexus" if isinstance(error, Problem) else "讀取狀態失敗")
            self.problem.set_description(GLib.markup_escape_text(error.message))
            self.problem_text.set_label(getattr(error, "hint", "請稍後再試一次。"))
            self.problem_detail.set_label(self._redacted(error.detail))
            self.problem_detail.set_visible(bool(error.detail))
            if self.stack.get_visible_child_name() != "problem":
                self.stack.set_visible_child_name("problem")
                self.retry.grab_focus()  # 否則焦點落在可選取的文字上，整段反白
            return
        self.status = status
        title, icon, style = OVERALL[status.overall]
        self.overall_title.set_label(title)
        self.overall_icon.set_from_icon_name(icon)
        self.overall_icon.set_css_classes([style])
        version = status.version or "版本不明"
        self.overall_version.set_label(f"TeleNexus {version}")
        self.version_row.set_subtitle(version)
        self.update_button.set_sensitive(status.version is not None)
        stopped = status.overall == "stopped"
        self.buttons["start"].set_visible(status.overall in ("stopped", "partial"))
        self.buttons["stop"].set_visible(not stopped)
        self.buttons["restart"].set_visible(not stopped)
        self.console.set_sensitive(not stopped)
        rows = [(service.title, service.summary, bool(service.container and service.container.ready)) for service in status.services]
        if rows != self.last_rows:  # 沒有變化就不重建，避免打斷鍵盤焦點與螢幕閱讀器
            self.last_rows = rows
            replace_rows(self.services, [self._service_row(*row) for row in rows])
        self.stack.set_visible_child_name("main")
        if self.check_upgrade and status.version:
            self.check_upgrade = False
            self._on_check_update(self.update_button)

    @staticmethod
    def _service_row(title: str, summary: str, ready: bool) -> Gtk.Widget:
        row = Adw.ActionRow(title=title)
        if ready:
            icon, style = "object-select-symbolic", "success"
        elif summary == "啟動中":
            icon, style = "content-loading-symbolic", "dim-label"
        elif summary in ("已停止", "尚未建立", "尚未啟動"):
            icon, style = "media-playback-stop-symbolic", "dim-label"
        else:
            icon, style = "dialog-warning-symbolic", "warning"
        row.add_suffix(short_label(summary, style))
        row.add_suffix(Gtk.Image(icon_name=icon, css_classes=[style], accessible_role=Gtk.AccessibleRole.PRESENTATION))
        return row

    # --- 操作進度 ----------------------------------------------------------

    def _seen_file(self) -> Path:
        return state_dir(self.path) / "seen"

    def _is_seen(self, data: dict) -> bool:
        try:
            return self._seen_file().read_text() == str(data["started"])
        except OSError:
            return False

    def poll_progress(self) -> None:
        data = read_progress(self.path)
        if self.launched:
            process, since = self.launched
            if not data or data["started"] < since:
                if process.poll() is None:
                    return
                # 程序結束了卻沒有留下進度：沒拿到鎖，或根本沒有啟動
                self.launched = None
                self.toast("沒有開始：另一個操作正在進行。" if process.returncode == 3 else "無法啟動操作，請再試一次。")
                self._leave_operation()
                return
            if data["status"] != "running":
                process.poll()  # 收掉已經結束的子程序
                self.launched = None
        if data and data["operation"] == "update-app" and data["status"] != "running" and not self._is_seen(data):
            if data["status"] == "succeeded":
                self._finish_app_update(data)
                return
            if self.pending_upgrade:
                self._show_operation(data)
                self._offer_old_app(data)
                return
        if data and data["status"] == "succeeded" and data["operation"] != "upgrade":
            # 啟停成功看主畫面的狀態就夠了；失敗與升級的結果才需要停下來看
            if self.operating:
                self._mark_seen(data)
                self._leave_operation()
                self.toast(data["message"])
        elif data and (data["status"] == "running" or not self._is_seen(data)):
            self._show_operation(data)
        elif self.operating and not self.launched:
            self._leave_operation()

    def _show_operation(self, data: dict) -> None:
        if data == self.shown_operation and self.operating:
            return
        self.shown_operation = data
        running = data["status"] == "running"
        succeeded = data["status"] == "succeeded"
        suffix = {"running": "進行中", "succeeded": "完成", "failed": "失敗", "interrupted": "中斷"}[data["status"]]
        versions = f"（{data['from_version']} → {data['to_version']}）" if data.get("to_version") else ""
        self.op_title.set_label(f"{data['title']}{suffix}{versions}")
        self.op_message.set_label(data["message"])
        self.op_message.set_visible(bool(data["message"]))
        self.op_message.set_css_classes([] if running or succeeded else ["error"])
        replace_rows(self.op_steps, [self._step_row(step, running) for step in data["steps"]])
        restore, backup = data.get("restore", ""), data.get("backup", "")
        self.op_restore.set_subtitle(GLib.markup_escape_text(restore))
        self.op_restore.set_visible(bool(restore))
        self.op_backup.set_subtitle(GLib.markup_escape_text(backup))
        self.op_backup.set_visible(bool(backup))
        self.op_files.set_visible(bool(backup) and not running)
        self.op_detail_text.set_label(data["detail"])
        self.op_detail.set_visible(bool(data["detail"]))
        self.op_done.set_visible(not running)
        self.stack.set_visible_child_name("operation")
        if not running:
            self.op_done.grab_focus()

    @staticmethod
    def _step_row(step: dict, running: bool) -> Gtk.Widget:
        state = step["state"]
        row = Adw.ActionRow(title=step["title"])
        text = STEP_TEXT[state] if running or state in ("done", "failed") else "沒有執行"
        row.add_suffix(short_label(text, "dim-label"))
        if state == "running" and running:
            row.add_suffix(Adw.Spinner())
        else:
            style = {"done": "success", "failed": "error"}.get(state, "dim-label")
            row.add_suffix(
                Gtk.Image(
                    icon_name=STEP_ICONS.get(state, "dialog-warning-symbolic"), css_classes=[style],
                    accessible_role=Gtk.AccessibleRole.PRESENTATION,
                )
            )  # fmt: skip
        return row

    def _mark_seen(self, data: dict) -> None:
        self._seen_file().write_text(str(data["started"]))

    def _on_operation_seen(self, _button) -> None:
        self._mark_seen(self.shown_operation)
        self._leave_operation()

    def _leave_operation(self) -> None:
        self.shown_operation = None
        self.epoch += 1
        self.refreshing = False
        self.stack.set_visible_child_name("loading")
        self.refresh()

    def _on_copy_restore(self, _button) -> None:
        self.get_clipboard().set(self.shown_operation["restore"])
        self.toast("已複製，請在終端機貼上執行。")

    def _open_folder(self, path: Path) -> None:
        Gtk.FileLauncher(file=Gio.File.new_for_path(str(path))).launch(self, None, None)

    # --- 啟停與升級 ---------------------------------------------------------

    def _launch(self, operation: str, target: str | None = None, interrupt: bool = False) -> None:
        since = time.time()
        try:
            self.launched = (launch.start_worker(self.path, operation, target, interrupt), since)
        except OSError as error:
            self.toast(f"無法啟動操作：{error}")
            return
        self._show_operation(
            {"status": "running", "title": TITLES[operation], "operation": operation, "message": "準備中", "detail": "",
             "steps": [], "started": since}
        )  # fmt: skip

    def _busy(self, busy: bool) -> None:
        for button in (*self.buttons.values(), self.console, self.update_button, self.banner):
            button.set_sensitive(not busy)

    def _on_operation(self, _button, operation: str) -> None:
        if operation == "start":
            self._launch(operation)
        else:
            self._confirm_work(operation, lambda interrupt: self._launch(operation, None, interrupt))

    def _confirm_work(self, operation: str, proceed) -> None:
        """有工作在執行、或看不出來時先問；預設是取消。"""
        self._busy(True)

        def answered(work: Work | None, error: OperationError | None) -> None:
            self._busy(False)
            if error:
                self._alert("無法確認服務狀態", error)
                return
            if work.known and not work.busy:
                proceed(False)
                return
            action = {"stop": "停止", "restart": "重新啟動", "upgrade": "升級"}[operation]
            if work.known:
                heading = "有工作正在執行"
                body = f"執行中 {work.running} 個、排隊中 {work.pending} 個聊天或排程工作。{action}會中斷它們，而且不會自動重跑。"
            else:
                heading = "無法判斷有沒有工作正在執行"
                body = f"目前的版本沒有提供這項資訊，或服務沒有回應。如果有聊天或排程正在執行，{action}會中斷它們。"
            dialog = Adw.AlertDialog(heading=heading, body=body, default_response="cancel", close_response="cancel")
            dialog.add_response("cancel", "取消")
            dialog.add_response("continue", f"仍要{action}")
            dialog.set_response_appearance("continue", Adw.ResponseAppearance.DESTRUCTIVE)
            dialog.connect("response", lambda _d, response: response == "continue" and proceed(True))
            dialog.present(self)

        in_background(lambda: Deployment(self.path).work(), answered)

    def _redacted(self, text: str) -> str:
        return Redactor(self.path / ".env").tail(text)

    def _alert(self, heading: str, error: OperationError) -> None:
        body = f"{self._redacted(error.message)}\n\n{self._redacted(error.detail)}".strip()
        dialog = Adw.AlertDialog(heading=heading, body=body, close_response="ok")
        dialog.add_response("ok", "關閉")
        dialog.present(self)

    def _on_console(self, _button) -> None:
        self.console.set_sensitive(False)

        def work() -> None:
            url = Deployment(self.path).console_url()
            launch.check_console(url)
            launch.open_console(url)

        def done(_result, error) -> None:
            self.console.set_sensitive(True)
            if error:
                self._alert("無法開啟主控台", error)

        in_background(work, done)

    # --- 更新桌面程式 -------------------------------------------------------

    def _look_for_app_update(self) -> None:
        """開啟視窗時查一次；查不到就不提示，不打擾使用者。"""
        if not CAN_UPDATE:
            return

        def done(latest: str | None, error: OperationError | None) -> None:
            if not error and releases.version_key(latest) > releases.version_key(VERSION):
                self.app_update = latest
                self.banner.set_title(f"桌面程式有新版 {latest}，更新時服務不會中斷")
                self._show_banner()

        in_background(releases.latest_version, done)

    def _show_banner(self) -> None:
        self.banner.set_revealed(bool(self.app_update) and self.stack.get_visible_child_name() in ("main", "problem"))

    def _update_app(self, target: str, then: releases.Update | None = None) -> None:
        self.pending_upgrade = then
        self._launch("update-app", target)

    def _finish_app_update(self, data: dict) -> None:
        self._mark_seen(data)
        already_new = releases.version_key(data["to_version"]) <= releases.version_key(VERSION)
        if already_new or not CAN_UPDATE:  # 更新完成後才開啟的視窗
            self._leave_operation()
            self.toast(data["message"])
            return
        self._stop_timers()
        self.get_application().restart(upgrade=self.pending_upgrade is not None)

    def _offer_old_app(self, data: dict) -> None:
        """升級前更新桌面程式失敗：說明原因，由使用者決定要不要用現在的版本繼續。"""
        update, self.pending_upgrade = self.pending_upgrade, None
        dialog = Adw.AlertDialog(
            heading="桌面程式沒有更新成功",
            body=(
                f"{data['message']}\n\n可以用現在的版本繼續升級服務到 {update.latest}。"
                "新版如果改進了備份或升級流程，這次不會用到。"
            ),
            default_response="cancel", close_response="cancel",
        )  # fmt: skip
        dialog.add_response("cancel", "取消")
        dialog.add_response("continue", "用現在的版本繼續")

        def answered(_dialog, response: str) -> None:
            if response == "continue":
                self._on_operation_seen(None)
                self._confirm_work("upgrade", lambda interrupt: self._launch("upgrade", update.latest, interrupt))

        dialog.connect("response", answered)
        dialog.present(self)

    def _on_check_update(self, button) -> None:
        button.set_sensitive(False)
        button.set_label("查詢中")
        current = self.status.version

        def done(update, error) -> None:
            button.set_sensitive(True)
            button.set_label("檢查更新")
            if error:
                self._alert("無法檢查更新", error)
            elif not update.available:
                self.toast(f"已經是最新版 {update.current}。")
            else:
                self._offer_update(update)

        in_background(lambda: releases.check_update(current), done)

    def _offer_update(self, update: releases.Update) -> None:
        app_first = CAN_UPDATE and releases.version_key(update.latest) > releases.version_key(VERSION)
        notes = label(plain_notes(update.notes))
        notes.set_xalign(0)
        scroll = Gtk.ScrolledWindow(
            child=notes, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True, max_content_height=280
        )
        dialog = Adw.AlertDialog(
            heading=f"升級到 {update.latest}",
            body=(
                f"目前版本是 {update.current}。會先下載新版本，再停止服務、備份設定與資料，然後升級。"
                "服務中斷的時間通常只有幾分鐘。workspace 資料夾不會更動，所以不在備份裡。"
                + ("\n\n桌面程式也有新版，會先更新它並重新開啟視窗，再請你確認升級。" if app_first else "")
            ),
            extra_child=scroll, default_response="cancel", close_response="cancel", prefer_wide_layout=True,
        )  # fmt: skip
        dialog.add_response("cancel", "取消")
        dialog.add_response("upgrade", "先更新桌面程式" if app_first else "開始升級")
        dialog.set_response_appearance("upgrade", Adw.ResponseAppearance.SUGGESTED)
        start = lambda interrupt: self._launch("upgrade", update.latest, interrupt)  # noqa: E731

        def answered(_dialog, response: str) -> None:
            if response != "upgrade":
                return
            if app_first:
                self._update_app(update.latest, then=update)
            else:
                self._confirm_work("upgrade", start)

        dialog.connect("response", answered)
        dialog.present(self)

    def _on_close(self, _window) -> bool:
        data = self.shown_operation
        if not (self.operating and data and data["status"] == "running" and data["operation"] == "upgrade"):
            self._stop_timers()
            return False
        dialog = Adw.AlertDialog(
            heading="升級還在進行",
            body="關閉視窗後，升級會在背景繼續做完，不會停在一半。重新開啟就能看到進度與結果。請不要關機或登出。",
            default_response="stay", close_response="stay",
        )  # fmt: skip
        dialog.add_response("stay", "繼續看進度")
        dialog.add_response("close", "關閉視窗")

        def answered(_dialog, response: str) -> None:
            if response == "close":
                self._stop_timers()
                self.destroy()

        dialog.connect("response", answered)
        dialog.present(self)
        return True

    def _stop_timers(self) -> None:
        for timer in self.timers:
            GLib.source_remove(timer)
        self.timers = []


class App(Adw.Application):
    def __init__(self, path: Path | None = None, upgrade: bool = False) -> None:
        super().__init__(application_id=APP_ID)
        self.path = path or load_deployment()
        self.upgrade = upgrade  # 剛更新完桌面程式，接著要確認升級服務
        self.restarting: dict | None = None

    def do_activate(self) -> None:
        window = self.get_active_window()
        if window is None:
            # 沒有設定時也要開得起來，由檢查說明原因
            window = Window(self, self.path or Path.home() / "尚未設定部署資料夾", check_upgrade=self.upgrade)
            self.upgrade = False
        window.present()

    def restart(self, upgrade: bool) -> None:
        """先正常結束，main() 再換成新版；這樣新的程序才能取得同一個應用程式名稱。"""
        self.restarting = {"path": self.path, "upgrade": upgrade}
        self.quit()


def check() -> int:
    """安裝前的自我檢查。能執行到這裡，代表視窗用到的模組與 GTK 都載入了。"""
    from . import worker  # noqa: F401, PLC0415 - 操作程序的模組也要載入得了

    Adw.Spinner  # libadwaita 1.6 起才有，是用到的元件裡最新的  # noqa: B018
    return 0


def main() -> int:
    GLib.set_application_name("TeleNexus")
    GLib.set_prgname(APP_ID)
    parser = argparse.ArgumentParser()
    parser.add_argument("deployment", nargs="?", type=Path)
    parser.add_argument("--upgrade", action="store_true", help="開啟後接著確認升級服務")
    parser.add_argument("--check", action="store_true", help="只檢查這台電腦能不能執行")
    args = parser.parse_args()
    if args.check:
        return check()
    app = App(args.deployment.resolve() if args.deployment else None, args.upgrade)
    code = app.run([sys.argv[0]])
    if app.restarting:
        launch.restart_app(**app.restarting)
    return code


if __name__ == "__main__":
    sys.exit(main())
