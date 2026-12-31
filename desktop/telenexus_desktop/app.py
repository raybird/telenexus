"""控制視窗。只負責顯示與確認；實際操作由 worker 程序執行，視窗讀它的進度檔。"""

from __future__ import annotations

import argparse
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import theme
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # isort: skip

from . import launch, releases
from .backups import Backup, list_backups
from .config import load_appearance, load_deployment
from .deployment import Deployment, Problem, Status, Work
from .installer import is_installed_copy, running_version
from .log_view import LogView
from .operation import OperationView
from .overview import Overview
from .progress import TITLES, read_progress, state_dir
from .settings import HINTS, Settings
from .shell import OperationError, Redactor
from .updates import Updates
from .widgets import HORIZONTAL, VERTICAL, box, icon, label, plain_notes

APP_ID = "io.github.raybird.TeleNexus"
VERSION = running_version()  # 啟動時就讀：更新之後，檔案已經是新版，這個程序還是舊版
CAN_UPDATE = is_installed_copy()
REFRESH_SECONDS = 5
WORK_SECONDS = 30  # 要在容器裡執行命令才查得到，比讀狀態慢，所以不用每次都查
PAGES = {
    "overview": ("總覽", "go-home-symbolic"),
    "updates": ("更新與備份", "software-update-available-symbolic"),
    "logs": ("執行紀錄", "text-x-generic-symbolic"),
    "settings": ("設定", "preferences-system-symbolic"),
}
ON_UPDATES = ("upgrade", "update-app")  # 在「更新與備份」顯示進度的操作，其他的在總覽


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


@dataclass(frozen=True)
class Snapshot:
    """一次查到的內容。各自可能讀不到，不互相影響。"""

    status: Status | None
    error: OperationError | None
    model: str | None
    model_problem: tuple[str, datetime] | None
    backups: list[Backup] | None


def read_snapshot(path: Path) -> Snapshot:
    def attempt(read):
        try:
            return read(), None
        except OperationError as error:
            return None, error

    def status() -> Status:
        deployment.check()
        return deployment.status()

    deployment = Deployment(path)
    found, error = attempt(status)
    model = attempt(deployment.model)[0]
    # 檢查由主服務執行；它停止時留下的是舊結果
    checking = found and any(service.name == "telenexus" and service.container and service.container.running for service in found.services)
    problem = deployment.model_problem(model) if model and checking else None
    return Snapshot(found, error, model, problem, attempt(lambda: list_backups(path))[0])


class Window(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application, path: Path, check_upgrade: bool = False) -> None:
        super().__init__(application=app, title="TeleNexus", default_width=1000, default_height=700)
        self.set_size_request(360, 420)
        self.path = path
        self.check_upgrade = check_upgrade  # 讀到狀態後接著確認升級服務
        self.status: Status | None = None
        self.launched: tuple | None = None  # （程序, 開始時間）：進度檔還沒換成這一次的
        self.shown_operation: dict | None = None  # 進行中，或結果還沒按「完成」的操作
        self.confirming = False  # 正在確認能不能停止服務
        self.checking = False  # 正在檢查更新
        self.refreshing = False
        self.refresh_again = False  # 查詢途中情況又變了
        self.epoch = 0  # 每次操作後加一；操作前就開始查的狀態已經過時
        self.work_due = True
        self.timers: list[int] = []
        self.closed = False
        self.app_update = ""  # 桌面程式可以更新到的版本
        self.pending_upgrade: releases.Update | None = None  # 更新桌面程式之後要接著升級

        self.overview = Overview(self)
        self.updates = Updates(self, path, VERSION)
        self.logs = LogView(self)
        self.settings = Settings(self, path, VERSION)
        self.set_content(self._layout())
        self.connect("close-request", self._on_close)
        self.show_page("overview")

        self.timers = [
            GLib.timeout_add_seconds(1, self._tick, self.poll_progress),
            GLib.timeout_add_seconds(REFRESH_SECONDS, self._tick, self.refresh),
            GLib.timeout_add_seconds(WORK_SECONDS, self._tick, self._look_at_work),
        ]
        self.poll_progress()  # 可能馬上就要換成新版並停掉計時器，所以放在它們之後
        self.refresh()
        self._look_for_app_update()

    def _tick(self, action) -> bool:
        action()
        return True

    def toast(self, text: str) -> None:
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=6))

    # --- 版面 -------------------------------------------------------------

    def _layout(self) -> Gtk.Widget:
        self.pages = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.pages.add_named(self.overview, "overview")
        self.pages.add_named(self.updates, "updates")
        self.pages.add_named(self.logs, "logs")
        self.pages.add_named(self.settings, "settings")
        self.banner = Adw.Banner(button_label="更新")
        self.banner.connect("button-clicked", lambda _b: self._update_app(self.app_update))
        view = Adw.ToolbarView(content=self.pages)
        view.add_top_bar(Adw.HeaderBar())
        view.add_top_bar(self.banner)
        self.content = Adw.NavigationPage(title="總覽", child=view)
        self.split = Adw.NavigationSplitView(
            sidebar=Adw.NavigationPage(title="TeleNexus", child=self._sidebar()), content=self.content,
            min_sidebar_width=200, max_sidebar_width=230,
        )  # fmt: skip
        collapsed = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 800sp"))
        collapsed.add_setter(self.split, "collapsed", True)
        narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 620sp"))
        narrow.add_setter(self.split, "collapsed", True)
        for stacked in (self.overview.hero, self.overview.actions, self.overview.stats, self.logs.tools):
            narrow.add_setter(stacked, "orientation", VERTICAL)
        self.add_breakpoint(collapsed)
        self.add_breakpoint(narrow)  # 兩個都符合時用後加的
        self.toasts = Adw.ToastOverlay(child=self.split)
        return self.toasts

    def _sidebar(self) -> Gtk.Widget:
        logo = Gtk.Image(file=str(theme.LOGO_FILE), pixel_size=30, accessible_role=Gtk.AccessibleRole.PRESENTATION)
        header = Adw.HeaderBar(show_title=False)
        header.pack_start(box(HORIZONTAL, logo, Gtk.Label(label="TeleNexus", css_classes=["brand"]), spacing=10, margin_start=4))
        self.navigation = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, css_classes=["navigation-sidebar"])
        if self.navigation.find_property("tab-behavior"):  # GTK 4.18 起；Tab 直接到內容，不會經過每一列而切換頁面
            self.navigation.set_tab_behavior(Gtk.ListTabBehavior.ITEM)
        for title, icon_name in PAGES.values():
            row = Gtk.ListBoxRow(child=box(HORIZONTAL, icon(icon_name), Gtk.Label(label=title), spacing=11))
            row.update_property([Gtk.AccessibleProperty.LABEL], [title])
            self.navigation.append(row)
        self.navigation.connect("row-selected", lambda _l, row: row and self._select(list(PAGES)[row.get_index()]))
        self.navigation.connect("row-activated", lambda _l, _r: self.split.set_show_content(True))
        self.sidebar_version = label("", "muted", "small")
        versions = box(VERTICAL, self.sidebar_version, label(f"桌面程式 {VERSION}" if VERSION else "", "muted", "small"), spacing=2)
        view = Adw.ToolbarView(content=Gtk.ScrolledWindow(child=self.navigation, hscrollbar_policy=Gtk.PolicyType.NEVER))
        view.add_top_bar(header)
        view.add_bottom_bar(box(VERTICAL, versions, margin_start=20, margin_end=12, margin_bottom=16))
        return view

    def show_page(self, name: str) -> None:
        self.navigation.select_row(self.navigation.get_row_at_index(list(PAGES).index(name)))
        self.split.set_show_content(True)
        page = self.pages.get_visible_child()
        if page in (self.overview, self.updates) and page.get_visible_child_name() == "operation" and page.operation.done.get_visible():
            self.focus_on(page, page.operation.done)

    def focus_on(self, page: Gtk.Widget, widget: Gtk.Widget) -> None:
        """只在那一頁正在顯示時移動焦點；焦點落在看不見的元件上，鍵盤就沒有作用了。"""
        if self.pages.get_visible_child() is page and (self.split.get_show_content() or not self.split.get_collapsed()):
            widget.grab_focus()

    def _select(self, name: str) -> None:
        changed = self.pages.get_visible_child_name() != name  # 焦點移到側欄時，同一頁會再選一次
        self.pages.set_visible_child_name(name)
        self.content.set_title(PAGES[name][0])
        if changed and name == "logs":
            self.logs.load()

    # --- 狀態 -------------------------------------------------------------

    def _home(self, data: dict) -> Overview | Updates:
        """這個操作的進度顯示在哪一頁。"""
        return self.updates if data["operation"] in ON_UPDATES else self.overview

    @property
    def elsewhere(self) -> dict | None:
        """總覽要提到、但進度不在總覽的操作。"""
        data = self.shown_operation
        return data if data and self._home(data) is self.updates else None

    def refresh(self) -> None:
        if self.shown_operation and not self.elsewhere:
            return
        if self.refreshing:
            return
        self.refreshing = True
        epoch = self.epoch

        def done(snapshot: Snapshot | None, error: OperationError | None) -> None:
            if epoch == self.epoch:
                self.refreshing = False
                if not self.shown_operation or self.elsewhere:
                    self._show_snapshot(snapshot or Snapshot(None, error, None, None, None))
                if self.refresh_again:
                    self.refresh_again = False
                    self.refresh()

        self.in_background(lambda: read_snapshot(self.path), done)

    def _show_snapshot(self, snapshot: Snapshot) -> None:
        self.updates.show_backups(snapshot.backups)
        self.overview.show_facts(snapshot.model, snapshot.model_problem, snapshot.backups)
        status, error = snapshot.status, snapshot.error
        if error:
            if self.elsewhere and self.elsewhere["operation"] == "upgrade" and self.elsewhere["status"] == "running":
                # 途中會換掉部署檔與容器，短暫讀不到是正常的：留著原本的內容
                if not self.status:
                    self.overview.show_loading("升級進行中，暫時讀不到服務狀態")
                return
            self.status = None
            kind = error.kind if isinstance(error, Problem) else ""
            hint = HINTS.get(kind) or getattr(error, "hint", "請稍後再試一次。")
            heading = "無法管理 TeleNexus" if kind else "讀取狀態失敗"
            self.overview.show_problem(heading, error.message, hint, self.redacted(error.detail), wrong_folder=kind in HINTS)
        else:
            self.status = status
            self.overview.show_status(status, self.elsewhere)
            self.logs.show_services(status)
        version = self.status.version if self.status else None
        self.updates.show_version(version)
        self.sidebar_version.set_label(f"TeleNexus {version or '版本不明'}")
        self._update_controls()
        if self.work_due:
            self._look_at_work()
        if self.check_upgrade and version:
            self.check_upgrade = False
            self.show_page("updates")
            self.on_check_update()

    def _shows_work(self) -> bool:
        """更新桌面程式時服務照常工作，所以只有啟停與進行中的升級不查。"""
        if not self.status or self.status.overall == "stopped":
            return False
        data = self.shown_operation
        return not data or (data is self.elsewhere and not (data["operation"] == "upgrade" and data["status"] == "running"))

    def _look_at_work(self) -> None:
        """只供顯示。停止或升級之前會重新查一次，不使用這個數字。"""
        if not self._shows_work() or self.is_suspended():
            self.work_due = True  # 恢復之後馬上查，不等下一輪
            return
        self.work_due = False
        epoch = self.epoch

        def done(work: Work | None, _error: OperationError | None) -> None:
            if epoch == self.epoch and self._shows_work():
                self.overview.show_work(work)

        self.in_background(lambda: Deployment(self.path).work(), done)

    def _update_controls(self) -> None:
        """同一時間只能有一個操作；結果還沒看過時，也先看過再開始下一個。"""
        free = not self.confirming and self.shown_operation is None
        for widget in self.overview.buttons.values():
            widget.set_sensitive(free)
        self.settings.change.set_sensitive(free and not self.checking)
        self.updates.check.set_sensitive(free and not self.checking and bool(self.status and self.status.version))
        self.banner.set_sensitive(free)
        self.banner.set_revealed(bool(self.app_update) and self.shown_operation is None)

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
            if self.shown_operation:
                self._mark_seen(data)
                self._leave_operation()
                self.toast(data["message"])
        elif data and (data["status"] == "running" or not self._is_seen(data)):
            self._show_operation(data)
        elif self.shown_operation and not self.launched:
            self._leave_operation()

    def _show_operation(self, data: dict) -> None:
        if data == self.shown_operation:
            return
        first = self.shown_operation is None or self.shown_operation["started"] != data["started"]
        ended = data["status"] != "running" and (first or self.shown_operation["status"] == "running")
        moved = not first and _step(data) != _step(self.shown_operation)
        self.shown_operation = data
        home = self._home(data)
        view: OperationView = home.operation
        view.show_data(data)
        home.set_visible_child_name("operation")
        if self.elsewhere and self.status:
            self.overview.show_status(self.status, data)
        self._update_controls()
        self.updates.show_elsewhere(None if self.elsewhere else data)
        if first:
            self.show_page("updates" if home is self.updates else "overview")
        if ended:
            self.focus_on(home, view.done)
            self.work_due = True  # 升級期間沒有查工作數
        if ended or moved:  # 換到下一步時，服務多半也變了，不等下一輪
            self.refresh_again = self.refreshing
            self.refresh()

    def _mark_seen(self, data: dict) -> None:
        self._seen_file().write_text(str(data["started"]))

    def on_operation_seen(self, _button=None) -> None:
        self._mark_seen(self.shown_operation)
        self._leave_operation()

    def _leave_operation(self) -> None:
        self.shown_operation = None
        self.epoch += 1
        self.refreshing = False
        self.work_due = True
        self.overview.show_loading()
        self.updates.set_visible_child_name("main")
        self.updates.show_elsewhere(None)
        self._update_controls()
        self.refresh()

    def copy_restore(self, command: str) -> None:
        self.get_clipboard().set(command)
        self.toast("已複製，請在終端機貼上執行。")

    def open_folder(self, path: Path | str) -> None:
        Gtk.FileLauncher(file=Gio.File.new_for_path(str(path))).launch(self, None, None)

    # --- 啟停與升級 ---------------------------------------------------------

    def occupied(self) -> bool:
        """確認期間，另一個操作可能已經開始，或留下還沒看過的結果；不能蓋掉它。"""
        if self.shown_operation:
            self.toast(f"{TITLES[self.shown_operation['operation']]}還在進行，或結果還沒看過。請先查看，再試一次。")
        return bool(self.shown_operation)

    def _launch(self, operation: str, target: str | None = None, interrupt: bool = False) -> None:
        if self.occupied():
            return
        since = time.time()
        try:
            self.launched = (launch.start_worker(self.path, operation, target, interrupt), since)
        except OSError as error:
            self.toast(f"無法啟動操作：{error}")
            return
        self._show_operation(
            {"status": "running", "title": TITLES[operation], "operation": operation, "message": "", "detail": "",
             "steps": [], "started": since}
        )  # fmt: skip

    def _confirming(self, active: bool) -> None:
        self.confirming = active
        self._update_controls()

    def on_operation(self, operation: str) -> None:
        if operation == "start":
            self._launch(operation)
        else:
            self._confirm_work(operation, lambda interrupt: self._launch(operation, None, interrupt))

    def _confirm_work(self, operation: str, proceed) -> None:
        """有工作在執行、或看不出來時先問；預設是取消。"""
        self._confirming(True)

        def answered(work: Work | None, error: OperationError | None) -> None:
            self._confirming(False)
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

        self.in_background(lambda: Deployment(self.path).work(), answered)

    def redacted(self, text: str) -> str:
        return Redactor(self.path / ".env").tail(text)

    def _alert(self, heading: str, error: OperationError) -> None:
        self.explain(heading, f"{self.redacted(error.message)}\n\n{self.redacted(error.detail)}".strip())

    def explain(self, heading: str, body: str) -> None:
        dialog = Adw.AlertDialog(heading=heading, body=body, close_response="ok")
        dialog.add_response("ok", "關閉")
        dialog.present(self)

    def open_link(self, url: str) -> None:
        Gtk.UriLauncher(uri=url).launch(self, None, None)

    def in_background(self, work, done) -> None:
        """視窗關閉後，或已經換成管理另一個部署時，不再處理回來的結果。"""
        in_background(work, lambda result, error: None if self.closed else done(result, error))

    def on_console(self, _button, route: str = "") -> None:
        openers = (self.overview.console, self.overview.change_model)
        for opener in openers:
            opener.set_sensitive(False)
        appearance = self.settings.chosen

        def work() -> None:
            url = Deployment(self.path).console_url()
            launch.check_console(url)
            # 跟隨系統時不指定，由主控台自己的設定決定
            launch.open_console(url + ("" if appearance == "system" else f"?theme={appearance}") + route)

        def done(_result, error) -> None:
            for opener in openers:
                opener.set_sensitive(True)
            if error:
                self._alert("無法開啟主控台", error)

        self.in_background(work, done)

    # --- 更新桌面程式 -------------------------------------------------------

    def _look_for_app_update(self) -> None:
        """開啟視窗時查一次；查不到就不提示，不打擾使用者。"""
        if not CAN_UPDATE:
            return

        def done(latest: str | None, error: OperationError | None) -> None:
            if not error and releases.version_key(latest) > releases.version_key(VERSION):
                self.app_update = latest
                self.banner.set_title(f"桌面程式有新版 {latest}，更新時服務不會中斷")
                self._update_controls()

        self.in_background(releases.latest_version, done)

    def _update_app(self, target: str, then: releases.Update | None = None) -> None:
        if self.occupied():
            return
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
                self.on_operation_seen()
                self._confirm_work("upgrade", lambda interrupt: self._launch("upgrade", update.latest, interrupt))

        dialog.connect("response", answered)
        dialog.present(self)

    def on_check_update(self, _button=None) -> None:
        self.checking = True
        self.updates.check.set_label("查詢中")
        self._update_controls()
        current = self.status.version

        def done(update, error) -> None:
            self.checking = False
            self.updates.check.set_label("檢查更新")
            self._update_controls()
            if error:
                self._alert("無法檢查更新", error)
            elif not update.available:
                self.toast(f"已經是最新版 {update.current}。")
            elif not self.occupied():
                self._offer_update(update)

        self.in_background(lambda: releases.check_update(current), done)

    def _offer_update(self, update: releases.Update) -> None:
        app_first = CAN_UPDATE and releases.version_key(update.latest) > releases.version_key(VERSION)
        notes = label(plain_notes(update.notes))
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
        if not (data and data["status"] == "running" and data["operation"] == "upgrade"):
            self.close_for_good()
            return True
        dialog = Adw.AlertDialog(
            heading="升級還在進行",
            body="關閉視窗後，升級會在背景繼續做完，不會停在一半。重新開啟就能看到進度與結果。請不要關機或登出。",
            default_response="stay", close_response="stay",
        )  # fmt: skip
        dialog.add_response("stay", "繼續看進度")
        dialog.add_response("close", "關閉視窗")

        def answered(_dialog, response: str) -> None:
            if response == "close":
                self.close_for_good()

        dialog.connect("response", answered)
        dialog.present(self)
        return True

    def _stop_timers(self) -> None:
        for timer in self.timers:
            GLib.source_remove(timer)
        self.timers = []

    def close_for_good(self) -> None:
        """不經過確認直接關閉，也不再處理還沒回來的查詢。"""
        self.closed = True
        self._stop_timers()
        self.destroy()


def _step(data: dict) -> str | None:
    return next((step["id"] for step in data["steps"] if step["state"] == "running"), None)


class App(Adw.Application):
    def __init__(self, path: Path | None = None, upgrade: bool = False) -> None:
        super().__init__(application_id=APP_ID)
        self.path = path or load_deployment()
        self.upgrade = upgrade  # 剛更新完桌面程式，接著要確認升級服務
        self.restarting: dict | None = None

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        theme.apply(Gdk.Display.get_default())
        theme.set_appearance(load_appearance())

    def do_activate(self) -> None:
        window = self.get_active_window()
        if window is None:
            # 沒有設定時也要開得起來，由檢查說明原因
            window = Window(self, self.path or Path.home() / "尚未設定部署資料夾", check_upgrade=self.upgrade)
            self.upgrade = False
        window.present()

    def manage(self, path: Path) -> None:
        """改成管理另一個部署：進度、狀態與版本都不同，所以直接換一個視窗。"""
        old = self.get_active_window()
        self.path = path
        window = Window(self, path)
        window.set_default_size(*old.get_default_size())
        window.present()
        window.toast("已改成管理這個部署。")
        old.close_for_good()

    def restart(self, upgrade: bool) -> None:
        """先正常結束，main() 再換成新版；這樣新的程序才能取得同一個應用程式名稱。"""
        self.restarting = {"path": self.path, "upgrade": upgrade}
        self.quit()


def check() -> int:
    """安裝前的自我檢查。能執行到這裡，代表視窗用到的模組與 GTK 都載入了。"""
    from . import worker  # noqa: F401, PLC0415 - 操作程序的模組也要載入得了

    theme.STYLE_FILE.read_text(encoding="utf-8")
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
