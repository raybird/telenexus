"""issue 0035 SCN-006～009：升級的順序、備份、失敗處理與紀錄。"""

import json
import tarfile
import unittest
from unittest import mock

from support import NEW, OLD, SERVICES, TOKEN, DesktopCase
from telenexus_desktop import progress, upgrade, worker


class UpgradeCase(DesktopCase):
    def upgrade(self, interrupt=False) -> dict:
        ok = worker.execute(self.path, "upgrade", NEW, interrupt)
        data = progress.read_progress(self.path)
        self.assertEqual(data["status"], "succeeded" if ok else "failed")
        return data

    def backups(self):
        return sorted((self.path / "backups").glob("*")) if (self.path / "backups").exists() else []

    def assert_untouched(self, data):
        """沒有升級，而且原本在執行的服務都還在執行。"""
        self.assertEqual(data["status"], "failed")
        self.assertIn(f":{OLD}", (self.path / "docker-compose.yml").read_text())
        self.assertEqual(self.running(), sorted(SERVICES))
        self.assertNotIn("up", self.actions())
        self.assertNotIn("restore", data)


class SuccessTest(UpgradeCase):
    def test_backs_up_after_stop_and_before_installing(self):
        old = self.path / "backups" / "既有備份.tgz"
        old.parent.mkdir()
        old.write_text("keep")

        data = self.upgrade()

        self.assertEqual(self.actions(), ["pull", "stop", "backup", "up"])
        self.assertEqual([step["state"] for step in data["steps"]], ["done"] * len(upgrade.STEPS))
        self.assertIn(NEW, data["message"])
        self.assertEqual({box["image"].rpartition(":")[2] for box in self.state["boxes"].values()}, {NEW})
        self.assertEqual(old.read_text(), "keep")

        backup = next(path for path in self.backups() if path.is_dir())
        self.assertEqual(backup.stat().st_mode & 0o777, 0o700)
        names = {path.name for path in backup.iterdir()}
        self.assertEqual(
            names,
            {"files.tar.gz", "memoria_data.tar.gz", "opencode_auth.tar.gz", "opencode_config.tar.gz",
             "manifest.json", "restore.sh", "upgrade.log"},
        )  # fmt: skip
        for path in backup.iterdir():
            self.assertEqual(path.stat().st_mode & 0o777, 0o600, path.name)
        with tarfile.open(backup / "files.tar.gz") as tar:
            self.assertEqual(tar.extractfile("data/moltbot.db").read(), b"history")
            self.assertIn(TOKEN, tar.extractfile(".env").read().decode())
            self.assertIn(f":{OLD}", tar.extractfile("docker-compose.yml").read().decode())
        for key in ("memoria_data", "opencode_auth", "opencode_config"):
            with tarfile.open(backup / f"{key}.tar.gz") as tar:
                self.assertEqual(tar.extractfile("./content").read(), key.encode())
        self.assertEqual(json.loads((backup / "manifest.json").read_text())["from"], OLD)

    def test_log_and_progress_have_no_secrets(self):
        self.upgrade()
        backup = self.backups()[0]
        log = (backup / "upgrade.log").read_text()
        self.assertIn("部署完成 TELEGRAM_TOKEN=***", log)
        for text in (log, (backup / "manifest.json").read_text(), (backup / "restore.sh").read_text()):
            self.assertNotIn(TOKEN, text)
        self.assertNotIn(TOKEN, (progress.state_dir(self.path) / "progress.json").read_text())

    def test_optional_service_moves_to_the_new_version_too(self):
        self.set_box("memoria-ui")
        self.upgrade()
        self.assertTrue(self.state["boxes"]["memoria-ui"]["image"].endswith(NEW))
        self.assertIn("memoria-ui", self.running())


class FailureBeforeInstallTest(UpgradeCase):
    def test_download_failure_never_stops_services(self):
        self.set_state(fail={"pull": "no space left on device"})
        data = self.upgrade()
        self.assert_untouched(data)
        self.assertNotIn("stop", self.actions())
        self.assertIn("no space left", data["detail"])
        self.assertEqual(self.backups(), [])

    def test_not_enough_space_never_stops_services(self):
        self.set_state(size=10**16)
        data = self.upgrade()
        self.assert_untouched(data)
        self.assertEqual(self.actions(), [])
        self.assertIn("磁碟空間不足", data["message"])

    def test_backup_failure_resumes_only_what_was_running(self):
        self.set_box("tunnel-manager", state="exited")
        self.set_state(fail={"tar": "read error"})
        data = self.upgrade()
        self.assertEqual(self.actions(), ["pull", "stop", "backup", "start"])
        self.assertEqual(self.running(), ["agent-runner", "memoria", "telenexus"])
        self.assertIn(f":{OLD}", (self.path / "docker-compose.yml").read_text())
        self.assertIn("已恢復成升級前的狀態", data["message"])

    def test_unreadable_backup_is_not_trusted(self):
        self.set_state(truncate_tar=True)
        data = self.upgrade()
        self.assert_untouched(data)
        self.assertIn("無法讀取", data["message"])

    def test_readable_but_incomplete_backup_is_not_trusted(self):
        self.set_state(partial_tar=True)
        data = self.upgrade()
        self.assert_untouched(data)
        self.assertIn("備份 files.tar.gz 失敗", data["message"])

    def test_backup_without_data_is_not_trusted(self):
        with mock.patch.object(upgrade, "REQUIRED_FILES", (*upgrade.REQUIRED_FILES, "data2")):
            self.patch(mock.patch.object(upgrade.Upgrade, "_check_files"))
            self.assert_untouched(self.upgrade())

    def test_stop_failure_resumes_services(self):
        self.set_state(fail={"stop": "timeout"})
        self.assert_untouched(self.upgrade())

    def test_installer_failing_before_any_change_resumes_services(self):
        self.installer = "echo 無法下載 bundle; exit 1\n"
        data = self.upgrade()
        self.assert_untouched(data)
        self.assertIn("無法下載", data["detail"])

    def test_symlinked_data_is_refused(self):
        (self.path / "data").rename(self.root / "elsewhere")
        (self.path / "data").symlink_to(self.root / "elsewhere")
        data = self.upgrade()
        self.assert_untouched(data)
        self.assertEqual(self.actions(), [])

    def test_volume_other_than_the_mounted_one_is_refused(self):
        self.set_state(mounted_project="other")
        data = self.upgrade()
        self.assert_untouched(data)
        self.assertEqual(self.actions(), [])

    def test_missing_volume_is_refused_instead_of_created(self):
        (self.bin / "volumes" / "tn_memoria_data" / "content").unlink()
        (self.bin / "volumes" / "tn_memoria_data").rmdir()
        data = self.upgrade()
        self.assert_untouched(data)
        self.assertEqual(self.actions(), [])

    def test_same_or_older_version_is_refused(self):
        self.assertFalse(worker.execute(self.path, "upgrade", OLD))
        self.assertEqual(self.actions(), [])

    def test_unexpected_error_still_resumes_and_reports(self):
        self.patch(mock.patch.object(upgrade.Upgrade, "_verify_backup", side_effect=RuntimeError("bug")))
        self.assert_untouched(self.upgrade())


class FailureAfterInstallTest(UpgradeCase):
    def assert_not_rolled_back(self, data):
        self.assertEqual(data["status"], "failed")
        self.assertNotIn("start", self.actions())
        backup = self.backups()[0]
        self.assertEqual(data["backup"], str(backup))
        self.assertIn(str(backup / "restore.sh"), data["restore"])
        self.assertIn(OLD, data["message"])
        self.assertIn("沒有自動退回", data["message"])

    def test_unhealthy_service_is_not_success(self):
        self.set_state(health_after_up={"memoria": "unhealthy"})
        data = self.upgrade()
        self.assert_not_rolled_back(data)
        self.assertIn("長期記憶：異常", data["message"])
        self.assertIn("啟動失敗 token=***", data["detail"])
        self.assertNotIn(TOKEN, json.dumps(data))

    def test_service_reporting_another_version_is_not_success(self):
        self.set_state(reported=OLD)
        self.assert_not_rolled_back(self.upgrade())

    def test_installer_failing_after_changing_files(self):
        self.installer = f"sed -i 's/:{OLD}/:{NEW}/' docker-compose.yml; exit 1\n"
        self.assert_not_rolled_back(self.upgrade())


class WorkTest(UpgradeCase):
    def test_waits_for_work_started_during_download(self):
        self.set_state(work={"telenexus": [[1, 2], [1, 0], [0, 0]], "agent-runner": [[0, 0]]})
        self.upgrade()
        calls = self.state["calls"]
        stop = next(i for i, call in enumerate(calls) if "stop" in call)
        self.assertEqual(sum("exec" in call and "telenexus" in call for call in calls[:stop]), 3)

    def test_busy_or_unknown_never_stops_services(self):
        self.patch(mock.patch.object(upgrade, "IDLE_TIMEOUT", 0.05))
        for work in ([1, 0], None):
            self.set_state(work={"telenexus": [work], "agent-runner": [[0, 0]]}, calls=[])
            data = self.upgrade()
            self.assert_untouched(data)
            self.assertNotIn("stop", self.actions())

    def test_continues_when_user_agreed_to_interrupt(self):
        self.set_state(work={"telenexus": [[1, 0]], "agent-runner": [None]})
        self.assertEqual(self.upgrade(interrupt=True)["status"], "succeeded")


if __name__ == "__main__":
    unittest.main()
