from types import SimpleNamespace

import pytest
from pathlib import Path
import source.restic_backup_maker as restic_backup


class TestRestoreSelectionTests:
    """Проверяет интерактивный выбор файлов и папок из содержимого снимка."""

    def test_enter_selects_entire_snapshot(self, monkeypatch):
        """Пустой ввод означает восстановление всего снимка."""
        monkeypatch.setattr("builtins.input", lambda _: "")

        contents = [
            {"path": "/F/Documents/a.txt", "type": "file"},
            {"path": "/F/Documents/folder", "type": "dir"},
        ]

        assert restic_backup.choose_restore_paths(contents) == []

    def test_selects_file_and_folder(self, monkeypatch):
        """Пользователь может выбрать отдельный файл и отдельную папку."""
        monkeypatch.setattr("builtins.input", lambda _: "1,2")

        contents = [
            {"path": "/F/Documents/a.txt", "type": "file"},
            {"path": "/F/Documents/folder", "type": "dir"},
        ]

        assert restic_backup.choose_restore_paths(contents) == [
            "/F/Documents/a.txt",
            "/F/Documents/folder",
        ]

    def test_rejects_out_of_range_selection(self, monkeypatch):
        """Номер вне списка приводит к понятной ошибке."""
        monkeypatch.setattr("builtins.input", lambda _: "2")

        with pytest.raises(ValueError, match="Номера должны быть"):
            restic_backup.choose_restore_paths([
                {"path": "/F/Documents/a.txt", "type": "file"},
            ])


class TestRestoreFilesystemTests:
    """Проверяет перенос восстановленных данных и безопасное обращение с конфликтами."""

    def test_existing_file_is_not_overwritten_without_confirmation(self, tmp_path):
        """При запрете перезаписи старое содержимое остаётся нетронутым."""
        staging = tmp_path / "staging"
        destination = tmp_path / "destination"
        staging.mkdir()
        destination.mkdir()

        (staging / "file.txt").write_text("from snapshot", encoding="utf-8")
        (destination / "file.txt").write_text("existing data", encoding="utf-8")

        restic_backup._copy_restore_tree(staging, destination, overwrite=False)

        assert (destination / "file.txt").read_text(encoding="utf-8") == "existing data"

    def test_existing_file_is_overwritten_after_confirmation(self, tmp_path):
        """Подтверждённая перезапись заменяет существующий файл."""
        staging = tmp_path / "staging"
        destination = tmp_path / "destination"
        staging.mkdir()
        destination.mkdir()

        (staging / "file.txt").write_text("from snapshot", encoding="utf-8")
        (destination / "file.txt").write_text("existing data", encoding="utf-8")

        restic_backup._copy_restore_tree(staging, destination, overwrite=True)

        assert (destination / "file.txt").read_text(encoding="utf-8") == "from snapshot"

    def test_restored_file_is_placed_under_destination(self, tmp_path):
        """Файлы из staging переносятся в каталог назначения."""
        staging = tmp_path / "staging"
        destination = tmp_path / "destination"
        (staging / "F" / "Documents").mkdir(parents=True)
        (staging / "F" / "Documents" / "a.txt").write_text("data", encoding="utf-8")

        restic_backup._copy_restore_tree(staging, destination, overwrite=False)

        assert (destination / "F" / "Documents" / "a.txt").read_text(encoding="utf-8") == "data"


class TestRestoreCommandTests:
    """Проверяет взаимодействие восстановления с командой restic."""

    def test_restic_failure_is_reported(self, tmp_path, monkeypatch):
        """Ненулевой код restic приводит к ошибке восстановления."""
        settings = SimpleNamespace(
            RESTIC_REPO=str(tmp_path / "repo"),
            ENV={},
        )
        snapshot = {"short_id": "abc123"}
        monkeypatch.setattr(restic_backup, "ask_yes_no", lambda *args, **kwargs: True)
        monkeypatch.setattr(restic_backup, "stream_command", lambda *args, **kwargs: (1, ["failure"]))

        with pytest.raises(RuntimeError, match="restic restore завершился"):
            restic_backup.restore_snapshot(
                settings,
                snapshot=snapshot,
                selected_paths=["/F/Documents/a.txt"],
                destination_dir=tmp_path / "out"
            )

    def test_restore_is_cancelled_before_restic_call(self, tmp_path, monkeypatch):
        """
        Проверяет, что после отказа пользователя restic не запускается,
        а каталог назначения не изменяется.
        """
        settings = SimpleNamespace(
            RESTIC_REPO=str(tmp_path / "repo"),
            ENV={},
        )
        snapshot = {"short_id": "abc123"}

        called = False

        def fake_restore(*args, **kwargs):
            nonlocal called
            called = True

        monkeypatch.setattr(restic_backup, "ask_yes_no", lambda *args, **kwargs: False)
        monkeypatch.setattr(restic_backup, "restore_to_temp", fake_restore)

        restic_backup.restore_snapshot(
            settings,
            snapshot=snapshot,
            selected_paths=["/F/Documents/a.txt"],
            destination_dir=tmp_path / "out",
        )

        assert called is False
        assert not (tmp_path / "out").exists()

    def test_restore_does_not_overwrite_existing_file_after_declining(self, tmp_path, monkeypatch):
        """
        Проверяет, что существующий файл остаётся без изменений,
        если пользователь отказался от перезаписи.
        """
        settings = SimpleNamespace(
            RESTIC_REPO=str(tmp_path / "repo"),
            ENV={},
        )
        snapshot = {"short_id": "abc123"}

        destination = tmp_path / "out"
        destination.mkdir()
        existing_file = destination / "F" / "Documents" / "a.txt"
        existing_file.parent.mkdir(parents=True)
        existing_file.write_text("old", encoding="utf-8")

        def fake_restore(settings, snapshot_id, paths, temp_dir):
            restored_file = Path(temp_dir) / "F" / "Documents" / "a.txt"
            restored_file.parent.mkdir(parents=True)
            restored_file.write_text("new", encoding="utf-8")

        answers = iter([True, False])
        monkeypatch.setattr(
            restic_backup,
            "ask_yes_no",
            lambda *args, **kwargs: next(answers),
        )
        monkeypatch.setattr(restic_backup, "restore_to_temp", fake_restore)

        restic_backup.restore_snapshot(
            settings,
            snapshot=snapshot,
            selected_paths=["/F/Documents/a.txt"],
            destination_dir=destination,
        )

        assert existing_file.read_text(encoding="utf-8") == "old"