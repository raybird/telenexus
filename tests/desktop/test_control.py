"""issue 0035 SCN-002～006、009：狀態、啟停、工作判斷、更新查詢與操作鎖。"""

import json
import os
import subprocess
import sys
import time
import unittest
from datetime import datetime, timezone
from unittest import mock

from support import NEW, OLD, ROOT, SERVICES, TOKEN, DesktopCase, compose_text
from telenexus_desktop import config, installer, progress, releases, worker
from telenexus_desktop.backups import list_backups
from telenexus_desktop.deployment import Deployment, Problem
from telenexus_desktop.logs import LINE_LIMIT, TAIL, read_logs
from telenexus_desktop.shell import OperationError, Redactor

CHANGELOG = """# 更新紀錄

## 2.46.0 — 2027-01-02

新的

## 2.45.1 — 2026-12-30

中間

## 2.45.0 — 2026-12-30

目前的
"""


class StatusTest(DesktopCase):
    def overall(self):
        return self.deployment.status().overall

    def test_status_follows_the_containers(self):
        status = self.deployment.status()
        self.assertEqual(status.version, OLD)
        self.assertEqual([service.name for service in status.services], list(SERVICES[:3]) + ["tunnel-manager"])
        self.assertEqual({service.summary for service in status.services}, {"正常"})
        self.assertEqual(self.overall(), "running")

        self.set_box("memoria", health="starting")
        self.assertEqual(self.overall(), "starting")
        self.set_box("memoria", health="unhealthy")
        self.assertEqual(self.overall(), "partial")
        for name in SERVICES:
            self.set_box(name, state="exited")
        self.assertEqual(self.overall(), "stopped")
        self.set_state(boxes={})
        self.assertEqual(self.overall(), "stopped")
        self.assertEqual({service.summary for service in self.deployment.status().services}, {"尚未建立"})

    def assert_problem(self, kind):
        with self.assertRaises(Problem) as caught:
            Deployment(self.path).check()
        self.assertEqual(caught.exception.kind, kind)
        self.assertTrue(caught.exception.hint)

    def test_each_problem_has_its_own_explanation(self):
        self.deployment.check()
        for error, kind in {
            "permission denied while trying to connect to the docker API": "permission",
            "Cannot connect to the Docker daemon": "not-running",
        }.items():
            self.set_state(fail={"version": error})
            self.assert_problem(kind)
        self.set_state(fail={"compose version": "docker: 'compose' is not a docker command"})
        self.assert_problem("no-compose")
        self.set_state(fail={})

        with mock.patch.dict(os.environ, {"PATH": "/nonexistent"}):
            self.assert_problem("no-docker")
        (self.path / "docker-compose.yml").write_text("services:\n  web:\n    image: nginx\n")
        self.assert_problem("not-telenexus")
        (self.path / "docker-compose.yml").unlink()
        self.assert_problem("missing")

    def test_other_directory_with_the_same_project_name_is_never_touched(self):
        self.set_state(working_dir="/somewhere/else")
        for operation in ("start", "stop", "restart", "upgrade"):
            self.assertFalse(worker.execute(self.path, operation, NEW))
        self.assertEqual(self.actions(), [])
        self.assertEqual(self.running(), sorted(SERVICES))

    def test_desktop_environment_does_not_leak_into_compose(self):
        with mock.patch.dict(os.environ, {"COMPOSE_PROJECT_NAME": "other", "WEB_PORT": "1"}):
            from telenexus_desktop.shell import clean_env

            self.assertNotIn("COMPOSE_PROJECT_NAME", clean_env())
            self.assertNotIn("WEB_PORT", clean_env())

    def test_console_url(self):
        self.assertEqual(self.deployment.console_url(), "http://localhost:3030/")
        self.set_state(host_ip="0.0.0.0")
        self.assertEqual(self.deployment.console_url(), "http://localhost:3030/")
        self.set_state(host_ip="192.168.1.5")
        self.assertEqual(self.deployment.console_url(), "http://192.168.1.5:3030/")
        self.set_state(web_enabled="false")
        with self.assertRaises(OperationError):
            self.deployment.console_url()


class WorkTest(DesktopCase):
    def work(self, queue, runner):
        self.set_state(work={"telenexus": [queue], "agent-runner": [runner]})
        return self.deployment.work()

    def test_work_is_counted_once_and_unknown_is_not_idle(self):
        idle = self.work([0, 0], [0, 0])
        self.assertTrue(idle.known and not idle.busy)
        same = self.work([1, 2], [1, 0])
        self.assertEqual((same.running, same.pending), (1, 2))
        self.assertTrue(self.work([0, 0], [1, 0]).busy)
        self.assertFalse(self.work(None, [0, 0]).known)
        self.assertFalse(self.work([0, 0], [None, 0]).known)  # 舊版 runner 沒有這個數字
        self.assertTrue(self.work(None, [1, 0]).busy)

    def test_stopped_services_have_no_work(self):
        for name in SERVICES:
            self.set_box(name, state="exited")
        work = self.work(None, None)
        self.assertTrue(work.known and not work.busy)


class OperationTest(DesktopCase):
    def test_start_stop_restart(self):
        self.assertTrue(worker.execute(self.path, "stop"))
        self.assertEqual(self.running(), [])
        self.assertTrue(worker.execute(self.path, "start"))
        self.assertEqual(self.running(), sorted(SERVICES))
        self.assertTrue(worker.execute(self.path, "restart"))
        self.assertEqual(self.actions(), ["stop", "up", "stop", "up"])
        for call in self.state["calls"]:
            self.assertFalse({"down", "rm", "prune", "--volumes"} & set(call), call)

    def test_optional_service_comes_back_after_restart(self):
        self.set_box("memoria-ui")
        for operations in (["restart"], ["stop", "start"]):
            for operation in operations:
                self.assertTrue(worker.execute(self.path, operation))
            self.assertIn("memoria-ui", self.running())
            self.assertEqual(self.deployment.status().overall, "running")

    def test_success_always_matches_the_status_page(self):
        self.set_box("memoria-ui")
        self.patch(mock.patch.object(worker, "READY_TIMEOUT", 0.05))
        self.set_state(health_after_up={"memoria-ui": "unhealthy"})
        self.assertFalse(worker.execute(self.path, "restart"))
        self.assertEqual(self.deployment.status().overall, "partial")

    def test_start_never_replaces_a_running_service(self):
        """部分服務停止時按啟動，不能重建還在執行的容器而中斷工作。"""
        self.set_box("memoria", state="exited")
        self.set_box("telenexus", image="ghcr.io/raybird/telenexus:v2.44.0")  # 設定改過，compose 會想重建
        self.assertTrue(worker.execute(self.path, "start"))
        self.assertEqual(self.running(), sorted(SERVICES))
        self.assertTrue(self.state["boxes"]["telenexus"]["image"].endswith("v2.44.0"))

    def test_container_of_a_removed_service_is_left_alone(self):
        self.set_box("old-service")
        self.assertTrue(worker.execute(self.path, "stop"))
        self.assertEqual(self.running(), ["old-service"])

    def test_failure_shows_reason_and_redacted_output(self):
        self.set_state(fail={"up": f"port is already allocated {TOKEN}"})
        self.assertFalse(worker.execute(self.path, "start"))
        data = progress.read_progress(self.path)
        self.assertEqual(data["detail"], "port is already allocated ***")

    def test_colored_output_of_a_failure_is_redacted(self):
        """issue 0039 AC-8。容器的紀錄可能有顏色碼；詳細輸出和執行紀錄用相同的遮蔽，分行與順序不變。"""
        self.set_state(fail={"up": "\n".join((
            "\x1b[32m第一行\x1b[0m", "a web-\x1b[31msecret\x1b[0m b", f"abc\x1b[32msk-{KEY} c", "", f"金鑰Bearer {KEY} d",
            f"\\u001b[32msk-{KEY} e", "x\ty\x07z",
        ))})  # fmt: skip
        for operation in ("start", "restart"):
            self.assertFalse(worker.execute(self.path, operation))
            detail = progress.read_progress(self.path)["detail"]
            self.assertEqual(detail.split("\n"), ["第一行", "a *** b", "abc*** c", "", "金鑰Bearer *** d", "\\u001b[32m*** e", "x\tyz"])

    def test_colored_logs_of_an_unhealthy_service_are_redacted(self):
        """issue 0039 AC-8。服務不正常時，詳細輸出是容器最近的紀錄。"""
        self.patch(mock.patch.object(worker, "READY_TIMEOUT", 0.05))
        self.set_state(health_after_up={"agent-runner": "unhealthy"})
        with mock.patch.object(Deployment, "recent_logs", return_value="a | web-\x1b[31msecret\nb | 好"):
            self.assertFalse(worker.execute(self.path, "restart"))
        self.assertEqual(progress.read_progress(self.path)["detail"], "a | ***\nb | 好")

    def test_secret_cut_by_the_length_limit_is_still_masked(self):
        """很長的輸出只留最後一段；密碼剛好在切開的位置時，也不能留下後半截。"""
        for shown in range(1, 40, 6):
            for limit in (2000, 4000):
                self.set_state(fail={"up": TOKEN + "x" * (limit - shown)})
                self.assertFalse(worker.execute(self.path, "start"))
                detail = progress.read_progress(self.path)["detail"]
                self.assertNotIn("A", detail, (shown, limit))
                self.assertLessEqual(len(detail), 4000)

    def test_success_needs_every_service_ready(self):
        self.patch(mock.patch.object(worker, "READY_TIMEOUT", 0.05))
        self.set_state(health_after_up={"agent-runner": "unhealthy"})
        self.assertFalse(worker.execute(self.path, "restart"))
        self.assertIn("AI 執行：異常", progress.read_progress(self.path)["message"])


class OverviewDataTest(DesktopCase):
    """issue 0037 SCN-002～005：總覽、備份清單與步驟時間讀的資料。"""

    def test_model_problem(self):
        state = self.path / "data/model-health-state.json"
        failing = {"status": "failing", "signature": "unknown:-1", "since": 1798695631431, "model": "a/b"}
        since = datetime.fromtimestamp(1798695631.431)
        for change, words in (
            ({}, "沒有回應"), ({"signature": None}, "沒有回應"), ({"signature": "upstream-error:500:1"}, "沒有回應"),
            ({"signature": "quota-exhausted:1"}, "額度用完"), ({"signature": "rate-limited:0"}, "使用量受限"),
            ({"signature": "client-outdated:426:-7"}, "服務需要更新"), ({"signature": "model-invalid:410:1"}, "沒有回應"),
        ):  # fmt: skip
            state.write_text(json.dumps({**failing, **change}))
            self.assertEqual(self.deployment.model_problem("a/b"), (words, since), change)
        # 正常、換過模型、舊版服務沒有記模型，或內容看不懂時都不提示
        for text in (
            json.dumps({**failing, "status": "healthy"}), json.dumps({**failing, "model": "c/d"}),
            json.dumps({key: value for key, value in failing.items() if key != "model"}),
            json.dumps({**failing, "since": None}), json.dumps({**failing, "since": 1e30}), "[]", "{", "",
        ):  # fmt: skip
            state.write_text(text)
            self.assertIsNone(self.deployment.model_problem("a/b"), text)
        state.unlink()
        self.assertIsNone(self.deployment.model_problem("a/b"))

    def test_model_in_effect(self):
        override = self.path / "data" / "ai-config.override.yaml"
        self.assertEqual(self.deployment.model(), "mock/a")
        for text, model in (
            ("model: nvidia/z-ai/glm-5.3-flash\n", "nvidia/z-ai/glm-5.3-flash"),
            ('model: "opencode/big pickle" # 註解\n', "opencode/big pickle"),
            ("other: 1\nmodel: 'a/b#c'\n", "a/b#c"),
            ("model: a/b # 註解\r\n", "a/b"),
            ("model:\n", "mock/a"), ("model: ''\n", "mock/a"), ("chat:\n  model: x/y\n", "mock/a"), ("# model: x/y\n", "mock/a"),
            ("model: null\n", "mock/a"), ("model: ~\n", "mock/a"),
        ):  # fmt: skip
            override.write_text(text, newline="")
            self.assertEqual(self.deployment.model(), model, text)
        (self.path / "ai-config.yaml").unlink()
        self.assertEqual(self.deployment.model(), "")
        override.unlink()
        override.mkdir()
        with self.assertRaises(OperationError):
            self.deployment.model()

    def test_running_since(self):
        self.set_box("memoria", started="2026-05-01T08:00:00.5+08:00")
        status = self.deployment.status()
        self.assertEqual(status.started, datetime(2026, 5, 1, 0, 0, 0, 500000, timezone.utc).timestamp())
        self.assertEqual(status.services[0].container.started, datetime(2026, 1, 1, 0, 0, 0, 123456, timezone.utc).timestamp())
        for value in ("0001-01-01T00:00:00Z", "", "壞掉"):
            self.set_box("memoria", started=value)
            self.assertIsNone(self.deployment.status().started, value)
        self.set_box("memoria", state="exited", started="2026-05-01T08:00:00Z")
        self.assertIsNone(self.deployment.status().services[2].container.started, "停止之後不是執行時間")

    def test_backups(self):
        self.assertEqual(list_backups(self.path), [])
        old = self.make_backup("20260101-080000-v2.44.0-to-v2.45.0")
        new = self.make_backup("20260301-080000-v2.45.0-to-v2.46.0")
        for name in ("mine", "20269999-999999-v2.44.0-to-v2.45.0"):
            self.make_backup(name)
        (self.path / "backups" / "20260101-080000-v1.0.0-to-v1.0.1").write_text("不是資料夾")
        found = list_backups(self.path)
        self.assertEqual([backup.path for backup in found], [new, old])
        self.assertEqual((found[0].from_version, found[0].to_version, found[0].complete), ("v2.45.0", "v2.46.0", True))
        self.assertEqual(found[0].size, sum(file.stat().st_size for file in new.iterdir()))
        done = subprocess.run(["bash", "-c", f"set -- {found[0].restore_command}; echo $#; echo \"$2\""], capture_output=True, text=True)
        self.assertEqual(done.stdout.splitlines(), ["2", str(new / "restore.sh")])

    def test_incomplete_backup_is_marked(self):
        breakages = {
            "少了檔案": lambda path: (path / "memoria_data.tar.gz").unlink(),
            "寫到一半": lambda path: (path / "files.tar.gz").write_text("fi"),
            "沒有退回腳本": lambda path: (path / "restore.sh").unlink(),
            "沒有通過檢查": lambda path: (path / "manifest.json").unlink(),
            "清單壞掉": lambda path: (path / "manifest.json").write_text("[]"),
            "清單不是文字": lambda path: (path / "manifest.json").write_bytes(b"\xff\xfe"),
            "清單是空的": lambda path: (path / "manifest.json").write_text('{"files": {}}'),
        }
        for number, (name, damage) in enumerate(breakages.items()):
            path = self.make_backup(f"2026010{number}-080000-v2.44.0-to-v2.45.0" if number else "20260110-080000-v2.44.0-to-v2.45.0")
            damage(path)
            with self.subTest(name):
                self.assertFalse(next(backup for backup in list_backups(self.path) if backup.path == path).complete)

    @unittest.skipIf(os.geteuid() == 0, "root 讀得到所有檔案")
    def test_one_unreadable_backup_does_not_hide_the_others(self):
        locked = self.make_backup("20260301-080000-v2.45.0-to-v2.46.0")
        self.make_backup("20260101-080000-v2.44.0-to-v2.45.0")
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o700)
        self.assertEqual([(backup.size is None, backup.complete) for backup in list_backups(self.path)], [(True, False), (False, True)])
        locked.chmod(0o700)
        (locked / "manifest.json").chmod(0)  # 只有清單讀不到，也是讀不到內容，不是不完整
        self.assertEqual([(backup.size is None, backup.complete) for backup in list_backups(self.path)], [(True, False), (False, True)])

    @unittest.skipIf(os.geteuid() == 0, "root 讀得到所有檔案")
    def test_unreadable_backups_are_an_error(self):
        folder = self.path / "backups"
        folder.mkdir()
        folder.chmod(0)
        self.addCleanup(folder.chmod, 0o700)
        with self.assertRaises(OperationError):
            list_backups(self.path)

    def test_steps_record_their_time(self):
        before = time.time()
        self.assertTrue(worker.execute(self.path, "restart"))
        for step in progress.read_progress(self.path)["steps"]:
            self.assertTrue(before <= step["started"] <= step["finished"] <= time.time(), step)


STAMP = "2026-01-01T00:00:00.000000000Z"
KEY = "Ab1_" * 6
KEYS = {  # 只能靠格式辨認的金鑰，以及遮蔽後的樣子
    f"sk-{KEY}": "***", f"ghp_{KEY}": "***", "AI" + f"za{KEY}": "***", "AK" + "IAABCDEFGHIJKLMNOP": "***", f"xai-{'Ab1' * 8}": "***",
    f"eyJhbGciOiJI.{KEY}.{KEY}": "***", f"Bearer {KEY}": "Bearer ***", f"Basic {KEY}==": "Basic ***", "pass=correct-horse": "pass=***",
}  # fmt: skip


class LogsTest(DesktopCase):
    """issue 0037 SCN-007。"""

    def texts(self, service=None):
        return [line.text for line in read_logs(self.deployment, service).lines]

    def test_all_services_in_order_and_both_streams(self):
        self.set_state(logs={
            "telenexus": [["stdout", "2026-01-01T00:00:01.000000000Z 一"], ["stderr", "2026-01-01T00:00:03.000000000Z 三"]],
            "memoria": [["stderr", "2026-01-01T00:00:02.000000000Z 二"]], "agent-runner": [], "tunnel-manager": [],
        })  # fmt: skip
        logs = read_logs(self.deployment)
        self.assertEqual([(line.service, line.text) for line in logs.lines], [("主服務", "一"), ("長期記憶", "二"), ("主服務", "三")])
        self.assertRegex(logs.lines[1].show(with_service=True), r"^\d\d-\d\d \d\d:\d\d:02  \[長期記憶\] 二$")
        self.assertRegex(logs.lines[1].show(with_service=False), r"^\d\d-\d\d \d\d:\d\d:02  二$")
        self.assertEqual(self.texts("telenexus"), ["一", "三"])

    def test_secrets_never_leave(self):
        self.set_state(environment={"EXTRA_SECRET": "only-in-compose"})  # 寫在 Compose 檔，不在 .env
        half = "web-\x1b[31msecret\x1b[0m"
        long = "x" * (LINE_LIMIT - 3) + TOKEN  # 截斷的位置剛好在 token 中間
        self.set_state(logs={"telenexus": [
            ["stdout", f"2026-01-01T00:00:00.000000000Z {text}"] for text in (f"a {TOKEN}", half, "only-in-compose", long)
        ]})  # fmt: skip
        self.assertEqual(self.texts("telenexus")[:3], ["a ***", "***", "***"])
        shown = "".join(self.texts("telenexus"))
        self.assertNotIn(TOKEN[:6], shown)
        self.assertNotIn("\x1b", shown)

    def test_dollar_signs_in_compose_secrets(self):
        self.set_state(environment={"EXTRA_SECRET": "pa$$word-12", "PEM_KEY": "第一段密碼\n第二段密碼"})  # compose config 把 $ 寫成 $$
        self.set_state(logs={"telenexus": [["stdout", f"{STAMP} {text}"] for text in ("a pa$word-12 b", "第二段密碼")]})
        self.assertEqual(self.texts("telenexus"), ["a *** b", "***"])

    def test_error_in_the_middle_is_redacted_too(self):
        self.set_state(environment={"EXTRA_SECRET": "only-in-compose"}, logs_break=["telenexus"])
        self.set_state(logs={"telenexus": [["stdout", f"{STAMP} only-in-\x1b[1mcompose"]]})
        with self.assertRaises(OperationError) as caught:
            read_logs(self.deployment, "telenexus")
        self.assertIn("***\nError grabbing logs", caught.exception.detail)
        self.assertNotIn("compose", caught.exception.detail)

    def test_every_line_keeps_its_own_time(self):
        lines = ["Missing api_key:", "第二", "少了 Bearer", "第四", "\x1b]0;沒有結尾的標題", "第六"]
        self.set_state(logs={"telenexus": [["stdout", f"2026-01-01T00:00:0{n}.000000000Z {text}"] for n, text in enumerate(lines)]})
        logs = read_logs(self.deployment, "telenexus").lines
        self.assertEqual([line.stamp[17:19] for line in logs], ["00", "01", "02", "03", "04", "05"])
        self.assertEqual([line.text for line in logs], [*lines[:4], "0;沒有結尾的標題", "第六"])

    def test_carriage_returns_do_not_hide_secrets(self):
        self.set_state(environment={"EXTRA_SECRET": "only-in-compose"}, logs={
            "telenexus": [
                ["stdout", f"2026-01-01T00:00:01.000000000Z 進度 10%\r{TOKEN} 結尾"],
                ["stdout", "2026-01-01T00:00:02.000000000Z 連線\ronly-in-compose ok\r"],
            ],
            "memoria": [["stdout", "2026-01-01T00:00:03.000000000Z 最後"]], "agent-runner": [], "tunnel-manager": [],
        })  # fmt: skip
        lines = read_logs(self.deployment).lines
        self.assertEqual([line.text for line in lines], ["進度 10%", "*** 結尾", "連線", "*** ok", "最後"])
        self.assertEqual([line.stamp[17:19] for line in lines], ["01", "01", "02", "02", "03"])

    def test_line_separators_do_not_split_secrets(self):
        """issue 0038 AC-4。Python 的 splitlines() 也會在這些字元分行；接起來或分開看，認得出來的都要遮蔽。"""
        key = "sk-" + "Ab1_" * 6
        for mark in "\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029":
            self.set_state(environment={"EXTRA_SECRET": "only-in-compose", "ODD_SECRET": f"abc{mark}correct-horse"}, logs={"telenexus": [
                ["stdout", f"2026-01-01T00:00:01.000000000Z a only-in{mark}-compose b"],
                ["stdout", f"2026-01-01T00:00:02.000000000Z on{mark}ly-{mark}in-comp{mark}ose{mark}"],
                ["stdout", f"2026-01-01T00:00:03.000000000Z 前面abc{mark}{key} c"],  # 接起來就認不出開頭
                ["stdout", f"2026-01-01T00:00:04.000000000Z {key}{mark}{'x' * 20} d"],  # 分開看只認得前半
                ["stdout", f"2026-01-01T00:00:05.000000000Z abc{mark}correct-horse e"],  # 密碼本身就有這個字元
                ["stdout", f"2026-01-01T00:00:06.000000000Z 一{mark}2026-01-01T00:00:09.000000000Z 二"],
            ]})  # fmt: skip
            lines = read_logs(self.deployment, "telenexus").lines
            self.assertEqual(
                [line.text for line in lines],
                ["a *** b", "***", "前面abc*** c", "*** d", "*** e", "一2026-01-01T00:00:09.000000000Z 二"], repr(mark),
            )  # fmt: skip
            self.assertEqual([line.stamp[17:19] for line in lines], ["01", "02", "03", "04", "05", "06"], repr(mark))

    def test_line_separators_and_carriage_returns_together(self):
        self.set_state(environment={"EXTRA_SECRET": "only-in-compose"}, logs={"telenexus": [
            ["stdout", f"2026-01-01T00:00:01.000000000Z 進度\x0c 10%\ronly-in\x0c-compose 結尾\r{TOKEN[:20]}\x0c{TOKEN[20:]}"],
        ]})  # fmt: skip
        lines = read_logs(self.deployment, "telenexus").lines
        self.assertEqual([line.text for line in lines], ["進度 10%", "*** 結尾", "***"])
        self.assertEqual({line.stamp[17:19] for line in lines}, {"01"})

    def test_control_characters_before_a_key(self):
        """issue 0039 AC-2。看不見的字元前後不是同一個詞；拿掉之後，後面的金鑰仍要認得出來。"""
        gaps = ("\x1b[32m", "\x1b[0m", "\x1b[1;31m", "\x1b[K", "\x1b]0;標題\x07", "\x07", "\x00", "\x08", "\x7f", "\x1b[0m\x07\x1b[32m", "\x0c\x1b[32m")
        for front in ("abc", "123", "task-"):
            texts, expected = [], []
            for gap in gaps:
                for text, masked in KEYS.items():
                    texts.append(f"{front}{gap}{text}\x1b[0m 後面")
                    expected.append(f"{front}{masked} 後面")
            self.set_state(logs={"telenexus": [["stdout", f"{STAMP} {text}"] for text in texts]})
            self.assertEqual(self.texts("telenexus"), expected)

    def test_key_after_a_separator_with_a_color_inside(self):
        """金鑰在換頁後面，中間又夾著顏色碼：全部接起來認不出開頭，在每個縫隙分開又太短。"""
        self.set_state(logs={"telenexus": [["stdout", f"{STAMP} abc\x0csk-{KEY[:8]}\x1b[0m{KEY} 後面"]]})
        self.assertEqual(self.texts("telenexus"), ["abc*** 後面"])

    def test_line_separators_in_an_error_are_redacted_too(self):
        self.set_state(environment={"EXTRA_SECRET": "only-in-compose"}, logs_break=["telenexus"])
        self.set_state(logs={"telenexus": [["stdout", f"{STAMP} only-in-\x0ccompose"]]})
        with self.assertRaises(OperationError) as caught:
            read_logs(self.deployment, "telenexus")
        self.assertIn("***\nError grabbing logs", caught.exception.detail)
        self.assertNotIn("compose", caught.exception.detail)

    def test_lines_full_of_separators_do_not_stall(self):
        for text in ("a\x0c" * 40000, "sk-\x0c" * 20000, "\x0c" * 80000, "eyJa-\u2028" * 12000):
            self.set_state(logs={"telenexus": [["stdout", f"{STAMP} {text}"]]})
            before = time.perf_counter()
            read_logs(self.deployment, "telenexus")
            self.assertLess(time.perf_counter() - before, 1.5, repr(text[:5]))  # 含執行假的 docker

    def test_control_characters_long_lines_and_blank_lines(self):
        stamp = "2026-01-01T00:00:00.000000000Z"
        self.set_state(logs={"telenexus": [["stdout", f"{stamp} {text}"] for text in ("a\x07b\tc", "", "長" * 5000)]})
        first, second, third = self.texts("telenexus")
        self.assertEqual((first, second), ("ab\tc", ""))
        self.assertTrue(third.endswith("（以下省略）") and len(third) < LINE_LIMIT + 20)

    def test_only_recent_lines_are_read(self):
        self.set_state(logs={"telenexus": [["stdout", f"2026-01-01T00:00:00.000000000Z {n}"] for n in range(TAIL + 100)]})
        texts = self.texts("telenexus")
        self.assertEqual((len(texts), texts[0], texts[-1]), (TAIL, "100", str(TAIL + 99)))

    def test_stopped_services_still_have_logs(self):
        for name in SERVICES:
            self.set_box(name, state="exited")
        self.assertEqual(len(self.texts()), len(SERVICES))

    def test_unreadable_service_does_not_hide_the_others(self):
        self.set_state(fail={"logs memoria": "configured logging driver does not support reading"})
        logs = read_logs(self.deployment)
        self.assertEqual((len(logs.lines), logs.unreadable), (len(SERVICES) - 1, ["長期記憶"]))
        with self.assertRaisesRegex(OperationError, "讀不到執行紀錄"):
            read_logs(self.deployment, "memoria")
        self.set_state(fail={"version": "Cannot connect to the Docker daemon"})
        with self.assertRaises(Problem):
            read_logs(self.deployment)


class ConfigTest(DesktopCase):
    """issue 0037 SCN-008：外觀與管理的部署存在同一個檔案，不能互相蓋掉。"""

    def test_settings_do_not_replace_each_other(self):
        self.assertEqual((config.load_deployment(), config.load_appearance()), (None, "system"))
        config.save_appearance("dark")
        config.save_deployment(self.path)
        self.assertEqual((config.load_deployment(), config.load_appearance()), (self.path.resolve(), "dark"))
        config.save_appearance("light")
        self.assertEqual((config.load_deployment(), config.load_appearance()), (self.path.resolve(), "light"))

    def test_unreadable_file_is_not_emptied(self):
        config.save_deployment(self.path)
        file = config.config_path()
        file.chmod(0)
        with self.assertRaises(OSError):
            config.save_appearance("dark")
        file.chmod(0o600)
        self.assertEqual(config.load_deployment(), self.path.resolve())
        file.chmod(0)
        config.save_deployment(self.root)  # 安裝與更改部署仍要能完成
        self.assertEqual(config.load_deployment(), self.root.resolve())

    def test_the_real_settings_are_out_of_reach(self):
        for directory in (config.config_path(), installer.app_dir(), progress.state_root()):
            self.assertTrue(directory.is_relative_to(self.root), directory)

    def test_older_and_broken_files(self):
        config.save_deployment(self.path)
        file = config.config_path()
        file.write_text(json.dumps({"deployment": "/x"}))  # v2.48.0 以前只有這一項
        self.assertEqual((str(config.load_deployment()), config.load_appearance()), ("/x", "system"))
        for text in ("", "[]", "{", '{"deployment": 3, "appearance": "紫色"}', '{"appearance": ["dark"]}'):
            file.write_text(text)
            self.assertEqual((config.load_deployment(), config.load_appearance()), (None, "system"), text)


class LockTest(DesktopCase):
    def test_second_operation_is_refused_and_leaves_progress_alone(self):
        with progress.operation_lock(self.path):
            progress.Progress(self.path, "upgrade", [("check", "檢查")])
            before = progress.read_progress(self.path)
            self.assertEqual(before["status"], "running")
            # 從符號連結進來也是同一個部署
            (self.root / "link").symlink_to(self.path)
            for path in (self.path, self.root / "link"):
                with self.assertRaises(OperationError):
                    worker.execute(path, "stop")
            self.assertEqual(progress.read_progress(self.path), before)
        self.assertEqual(self.actions(), [])
        self.assertEqual(progress.read_progress(self.path)["status"], "interrupted")

    def test_progress_polling_never_blocks_an_operation(self):
        """視窗查詢進度時會短暫占用鎖，不能讓操作誤以為有另一個操作。"""
        with self.polled_by_window(), progress.operation_lock(self.path):
            pass

    def test_worker_survives_its_parent(self):
        """視窗開啟操作後就結束，操作照樣做完。"""
        env = {**os.environ, "PYTHONPATH": str(ROOT / "desktop")}
        code = (
            "from pathlib import Path; from telenexus_desktop.launch import start_worker; import sys;"
            "start_worker(Path(sys.argv[1]), 'stop')"
        )
        subprocess.run([sys.executable, "-c", code, str(self.path)], env=env, check=True, timeout=20)
        for _ in range(200):
            data = progress.read_progress(self.path)
            if data and data["status"] not in ("running", "interrupted"):
                break
            time.sleep(0.05)
        self.assertEqual(data["status"], "succeeded")
        self.assertEqual(self.running(), [])


class ReleaseTest(unittest.TestCase):
    def check(self, current, tag="v2.46.0", changelog=CHANGELOG, body=None):
        def read(url):
            if url == releases.LATEST_URL:
                return json.dumps({"tag_name": tag, "body": body})
            if changelog is None:
                raise OperationError("讀不到")
            return changelog

        with mock.patch.object(releases, "_read", read):
            return releases.check_update(current)

    def test_notes_cover_every_version_in_between(self):
        update = self.check("v2.45.0")
        self.assertTrue(update.available)
        self.assertIn("新的", update.notes)
        self.assertIn("中間", update.notes)
        self.assertNotIn("目前的", update.notes)

    def test_latest_or_newer_has_no_update(self):
        self.assertFalse(self.check("v2.46.0").available)
        self.assertFalse(self.check("v2.100.0").available)

    def test_notes_fall_back(self):
        self.assertEqual(self.check("v2.45.0", changelog=None, body="發布說明").notes, "發布說明")
        self.assertIn("沒有提供", self.check("v2.45.0", changelog=None).notes)

    def test_unusable_answers_are_errors(self):
        for tag in ("v2.46.0-rc.1", "v1; rm -rf /", None):
            with self.assertRaises(OperationError):
                self.check("v2.45.0", tag=tag)
        with mock.patch("urllib.request.urlopen", side_effect=OSError("offline")):
            with self.assertRaisesRegex(OperationError, "連不到 GitHub"):
                releases.check_update("v2.45.0")


class RedactorTest(DesktopCase):
    def test_masks_env_secrets_and_telegram_tokens(self):
        redact = Redactor(self.path / ".env")
        self.assertEqual(redact("a web-secret b 3030"), "a *** b 3030")
        (self.path / ".env").write_text("A_TOKEN=plain-secret # 註解\nB_KEY='quo ted' # 註解\nC_PASS=has#hash\n")
        redact = Redactor(self.path / ".env")
        self.assertEqual(redact("plain-secret, quo ted, has#hash"), "***, ***, ***")
        self.assertEqual(redact("987654321:" + "b" * 35), "***")

    def test_masks_what_looks_like_a_key(self):
        redact = Redactor(self.path / ".env")
        key = "Ab1_" * 6
        for text, expected in {
            f"用 sk-{key} 呼叫": "用 *** 呼叫",
            f"nvapi-{key}": "***",
            f"Authorization: Bearer {key}": "Authorization: Bearer ***",
            f'{{"apiKey":"{key}","model":"a/b"}}': '{"apiKey":"***","model":"a/b"}',
            f"password={key}, next": "password=***, next",
            f"GET https://me:{key}@host/path": "GET https://me:***@host/path",
            f"eyJhbGciOiJI.{key}.{key}": "***",
            "https://api.telegram.org/bot987654321:" + "b" * 35 + "/getMe": "https://api.telegram.org/bot***/getMe",
            '{\\"apiKey\\":\\"' + key + '\\",\\"model\\":\\"a/b\\"}': '{\\"apiKey\\":\\"***\\",\\"model\\":\\"a/b\\"}',
            "DB_PASS=correct-horse ok": "DB_PASS=*** ok",
            "credentials: correct-horse": "credentials: ***",
            f"x-tunnel-key: {key}": "x-tunnel-key: ***",
            f"Authorization: Token {key}": "Authorization: Token ***",
            f"authorization: {key}": "authorization: ***",
            f"GET /models?key={key}&page=2": "GET /models?key=***&page=2",
            "password=ab,cdefghijk": "password=***",
            "secretKey=correct-horse": "secretKey=***",
            '"encryptionKey":"correct-horse","a":1': '"encryptionKey":"***","a":1',
            "TELEGRAM_TOKEN_OLD=correct-horse": "TELEGRAM_TOKEN_OLD=***",
            "run --token correct-horse --api-key abcd1 --verbose": "run --token *** --api-key *** --verbose",
            "'token' => 'correct-horse'": "'token' => '***'",
            "authorization: [ 'Bearer correct-horse-battery' ]": "authorization: [ 'Bearer ***' ]",
            'password: "it is, a secret" 之後': 'password: "***" 之後',
            f"gsk_{key} xai-{'Ab1' * 8} hf_{key} AKIAABCDEFGHIJKLMNOP": "*** *** *** ***",
        }.items():
            self.assertEqual(redact(text), expected)
        for text in (
            "tokens: 128000 input", "maxTokens=4096", "token: 12", "[Telegram] editMessage chat=1 succeeded (430ms)",
            "http://127.0.0.1:3030/path", "nvidia/z-ai/glm-5.3-flash", "basic usage", "2026-01-01T00:00:00Z task-runner-service started",
            "skill-builtin-links-check", "ghost-writer-service-started", "basic authentication", "token=undefined", "api_key: null, next",
            "compass: north-east", "monkey: banana-split", "xai-grok-4-fast-reasoning-latest", "run --token --verbose", "Missing api_key:\n2026-01-01T00:00:00Z",
        ):  # fmt: skip
            self.assertEqual(redact(text), text)

    def test_escaped_line_breaks_before_a_key(self):
        """issue 0038 AC-3。紀錄裡的 JSON 把換行寫成 \\n，那個 n 不是金鑰前面的文字。"""
        redact = Redactor(self.path / ".env")
        key = "Ab1_" * 6
        for escape in ("\\n", "\\r", "\\t", "\\r\\n", "\\\\n"):
            for text, expected in {
                f"sk-{key}": "***", f"ghp_{key}": "***", "AI" + f"za{key}": "***", "AK" + "IAABCDEFGHIJKLMNOP": "***", f"xai-{'Ab1' * 8}": "***",
                f"eyJhbGciOiJI.{key}.{key}": "***", "987654321:" + "b" * 35: "***",
                f"Bearer {key}": "Bearer ***", f"Basic {key}==": "Basic ***", f"https://me:{key}@host": "https://me:***@host",
                "pass=correct-horse": "pass=***", "DB_PASS=correct-horse": "DB_PASS=***", f"--token {key}": "--token ***",
            }.items():  # fmt: skip
                self.assertEqual(redact(f'{{"text":"前面{escape}{text} 後面"}}'), f'{{"text":"前面{escape}{expected} 後面"}}')
        for text in (
            r"\ntask-runner-service-started", r"\ndisk-health-cleanup-finished", r"C:\task-runner-service-started", r"\tmonkey: banana-split",
            r"\ncompass: north-east", r"\nbasic authentication", "task-" + "a" * 30, "disk-" + "a" * 30, "foosk-" + "a" * 30, r"\nghost-writer-service-started",
        ):  # fmt: skip
            self.assertEqual(redact(text), text)

    def test_keys_right_after_text_in_other_languages(self):
        """issue 0039 AC-1，網址是 AC-7。"""
        redact = Redactor(self.path / ".env")
        for front in ("金鑰", "，請用", "キー", "clé", "ключ"):
            for text, expected in {**KEYS, "https://me:correct-horse@host": "https://me:***@host"}.items():
                self.assertEqual(redact(f"{front}{text} 後面"), f"{front}{expected} 後面")

    def test_masking_one_key_does_not_uncover_another(self):
        """issue 0039 AC-1、AC-5。Basic 會把 password= 當成自己的內容；遮掉它之後，後面真正的密碼仍要遮蔽。"""
        redact = Redactor(self.path / ".env")
        for text in ('請用Basic password="correct-horse"', '請用Bearer password-is="x" password="correct-horse"', "請用Basic token-1=a,password=correct-horse"):
            self.assertNotIn("correct", redact(text), text)
        # 操作的輸出原本就遮得到：接起來時，前一個金鑰會連 token 一起遮掉；分開時，會在顏色碼的地方斷掉
        self.assertEqual(redact(f"sk-{KEY}\x1b[0mtoken=correct\x1b[32m-horse 後面"), "***=*** 後面")
        self.assertEqual(redact(f"sk-{KEY}\x1b[0m--token correct\x07-horse 後面"), "*** *** 後面")
        # 顏色碼在最前面：拿掉之後 Basic 變成一個詞，會把 password= 當成自己的內容
        self.assertEqual(redact('\x1b[KBasic password="correct-horse"'), 'Basic ***"***"')

    def test_characters_used_internally_are_removed(self):
        redact = Redactor(self.path / ".env")
        self.assertEqual(redact("一\ufdd0二 web-\ufdd0secret \ufdd0"), "一二 *** ")

    def test_written_control_characters_before_a_key(self):
        """issue 0039 AC-3 與 AC-7。紀錄裡的 JSON 把控制字元寫成文字，它的最後一個字不是金鑰前面的文字。"""
        redact = Redactor(self.path / ".env")
        issue = ("\\f", "\\b", "\\v", "\\u0007", "\\u001b[32m", "\\u001B[0m", "\\u001b[1;31m", "\\u001b[K", "\\x1b[32m", "\\x1B[38;5;12m")
        similar = ("\\e[32m", "\\033[1;31m", "\\u{1b}[32m", "\\0", "\\x07", "\\u000a", "\\u000A", "\\u91d1", "\\\\u001b[32m", "\\\\f", "\\r\\u001b[0m")
        for escape in (*issue, *similar, "\\n", "\\r", "\\t"):
            for text, expected in {**KEYS, "https://me:correct-horse@host": "https://me:***@host"}.items():
                self.assertEqual(redact(f'{{"text":"abc{escape}{text} 後面"}}'), f'{{"text":"abc{escape}{expected} 後面"}}')

    def test_written_colors_between_a_name_and_its_value(self):
        """issue 0039 AC-7。"""
        redact = Redactor(self.path / ".env")
        for text, expected in {
            r"token=\u001b[32mcorrect-horse\u001b[39m": r"token=\u001b[32m***\u001b[39m",
            r"\u001b[36mtoken\u001b[39m=\u001b[32mcorrect-horse\u001b[39m": r"\u001b[36mtoken\u001b[39m=\u001b[32m***\u001b[39m",
            r"token: \x1b[32m'correct-horse'\x1b[39m": r"token: \x1b[32m'***'\x1b[39m",
            r"Bearer \u001b[32mcorrect-horse\u001b[0m ok": r"Bearer \u001b[32m***\u001b[0m ok",
            r"--token \e[32mcorrect-horse\e[0m ok": "--token *** ok",
        }.items():
            self.assertEqual(redact(text), expected)
        self.assertNotIn("correct", redact(r"Authorization: \u001b[32mBearer correct-horse"))

    def test_ordinary_text_around_gaps_stays(self):
        """issue 0039 AC-4。"""
        redact = Redactor(self.path / ".env")
        names = ("task-runner-service-started", "disk-health-cleanup-finished")
        for text in (
            r"C:\foo\bar", r"C:\bin\tool", r"C:\ask-questions-and-answers", r"C:\apk-mirror-downloads-2026", r"C:\ark-survival-evolved-save",
            r"C:\btask-runner-service-started", r"C:\fdisk-health-cleanup-finished", r"C:\foosk-runner-service-started",
            r"\bsk-[A-Za-z0-9]{16,}\b", r"\bBearer\s+\S+", r"\b(?:basic|bearer)\b", r"\bcompass: north-east", r"\u001b[32mmonkey: banana-split",
            "使用Basic authentication", "請帶Bearer 驗證", "使用Bearer token 驗證", "前往https://example.com/path", "聯絡https://user@example.com",
            r"Missing api_key:\n2026-01-01T00:00:00Z", r"token: \u001b[33mundefined\u001b[39m", r"tokens: \u001b[33m128000\u001b[39m",
            *(front + name for name in names for front in ("金鑰", r"\f", r"\b", r"\u0007", r"\u001b[32m", r"\x1b[0m", r"\e[1;31m")),
        ):  # fmt: skip
            self.assertEqual(redact(text), text)
        for name in names:
            for color in ("\x1b[32m", "\x1b[0m", "\x07"):
                self.assertEqual(redact.line(f"{color}{name}{color} 好"), f"{name} 好")
        for value in ("undefined", "12", "true"):
            self.assertEqual(redact.line(f"token: \x1b[33m{value}\x1b[39m 好"), f"token: {value} 好")

    def test_long_lines_do_not_stall(self):
        redact = Redactor(self.path / ".env")
        for text in ("a." * 40000, "a-b." * 20000, "eyJ" * 20000, "eyJa-" * 12000, "--key" * 12000, "token=" * 12000, "://" * 20000, "sk-" * 20000, "x" * 80000, "token:" + "," * 60000, "\\n" * 40000, "\\nsk-" * 16000, "\\neyJ" * 16000, "\\nbasic " * 10000, "\\npass" * 13000, *(
            part * (80000 // len(part)) for part in (
                "中Bearer ", "中a", "中", "\\", "\\b", "\\fsk-", "\\u0007sk-", "\\u001b[32m", "\\u001b[32msk-", "\\u001b[32mtoken=", "\\u001b[", "\\x1b[;;;;",
                "\x1b[32m", "\x1b[32msk-", "\x1b[32meyJa-", "\x07", "a\x07", "\x1b]", "\x0c\x1b[32m\\bsk-", '{"level":"info","msg":"done\\n","ms":12} ',
            )
        )):  # fmt: skip
            before = time.perf_counter()
            redact(text)
            self.assertLess(time.perf_counter() - before, 0.5, text[:10])

    def test_a_full_page_of_logs_does_not_stall(self):
        """issue 0039 AC-6。四個服務各 500 行。"""
        redact = Redactor(self.path / ".env")
        lines = ["[Telegram] editMessage chat=1 succeeded (430ms)", '{"level":"info","msg":"done\\nnext","ms":12}', "\x1b[32mINFO\x1b[0m started on port 3030", "一般的中文紀錄 " * 12]
        before = time.perf_counter()
        for line in lines * 500:
            redact.line(line)
        self.assertLess(time.perf_counter() - before, 0.5)

    def test_values_that_are_not_secrets_stay(self):
        (self.path / ".env").write_text("AUTH_ENABLED=true\nKEY=abc\n")
        self.assertEqual(Redactor(self.path / ".env")("true abc"), "true abc")

    def test_compose_text_fixture_matches_real_template(self):
        self.assertIn("image: ghcr.io/raybird/telenexus:latest", (ROOT / "docker-compose.release.yml").read_text())
        self.assertIn("image: ghcr.io/raybird/telenexus:v1", compose_text("v1"))


if __name__ == "__main__":
    unittest.main()
