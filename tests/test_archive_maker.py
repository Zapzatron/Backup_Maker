"""
Backup_Maker
Copyright (C) 2026-Present Klochay Alexander

This file is part of Backup_Maker.
It is licensed under the GNU General Public License v3.0 or later.
See the LICENSE file for details.
"""

from pathlib import Path
from unittest.mock import Mock

import pytest

from source.archive_maker import RarArchiver


class TestRarArchiver:
    """
    Проверяет создание RAR-архива через RarArchiver:
    формирование команды, передачу параметров и обработку ошибок.
    """

    def test_has_rar_extension(self):
        """
        Проверяет, что для RarArchiver задано расширение .rar.
        """
        assert RarArchiver.extension == ".rar"

    def test_builds_expected_command(self, tmp_path: Path):
        """
        Проверяет, что RarArchiver передаёт Rar.exe ожидаемую команду,
        рабочий каталог, кодировку и параметр отображения прогресса.
        """
        runner = Mock(return_value=(0, []))

        archiver = RarArchiver(rar_exe=r"C:\Program Files\WinRAR\Rar.exe", command_runner=runner)

        archive_path = tmp_path / "result.rar"
        working_dir = tmp_path / "working"
        working_dir.mkdir()

        archiver.create_archive(
            archive_path=archive_path, working_dir=working_dir,
            entries=[r".\Documents", r".\__export_log.txt"],
            password="test-password", compression_level=3,
        )

        runner.assert_called_once_with(
            cmd=[
                r"C:\Program Files\WinRAR\Rar.exe", "a", "-m3",
                "-idn", "-idc", "-hptest-password", str(archive_path),
                r".\Documents", r".\__export_log.txt",
            ],
            cwd=working_dir, encoding="cp866", rar_progress=True
        )

    def test_raises_when_rar_returns_error(self, tmp_path: Path):
        """
        Проверяет, что ненулевой код завершения Rar.exe приводит
        к RuntimeError с кодом ошибки.
        """
        runner = Mock(return_value=(2, ["RAR error"]))

        archiver = RarArchiver(rar_exe="Rar.exe", command_runner=runner)

        with pytest.raises(RuntimeError, match=r"Создание RAR завершилось с кодом 2"):
            archiver.create_archive(
                archive_path=tmp_path / "result.rar", working_dir=tmp_path,
                entries=[r".\file.txt"], password="secret", compression_level=1,
            )

    def test_rejects_empty_entries(self, tmp_path: Path):
        """
        Проверяет, что архиватор отклоняет пустой список элементов
        и не запускает Rar.exe.
        """
        runner = Mock()

        archiver = RarArchiver(rar_exe="Rar.exe", command_runner=runner)

        with pytest.raises(ValueError, match="Не переданы элементы"):
            archiver.create_archive(
                archive_path=tmp_path / "result.rar", working_dir=tmp_path,
                entries=[], password="secret", compression_level=1,
            )

        runner.assert_not_called()

    @pytest.mark.parametrize("compression_level", [-1, 6])
    def test_rejects_invalid_compression_level(self, tmp_path: Path, compression_level: int):
        """
        Проверяет, что уровни сжатия вне диапазона от 0 до 5
        отклоняются до запуска Rar.exe.
        """
        runner = Mock()

        archiver = RarArchiver(rar_exe="Rar.exe", command_runner=runner)

        with pytest.raises(ValueError, match="от 0 до 5"):
            archiver.create_archive(
                archive_path=tmp_path / "result.rar", working_dir=tmp_path,
                entries=[r".\file.txt"], password="secret", compression_level=compression_level,
            )

        runner.assert_not_called()

    def test_rejects_empty_password(self, tmp_path: Path):
        """
        Проверяет, что пустой пароль отклоняется до запуска Rar.exe.
        """
        runner = Mock()

        archiver = RarArchiver(rar_exe="Rar.exe", command_runner=runner)

        with pytest.raises(ValueError, match="Пароль архива не может быть пустым"):
            archiver.create_archive(
                archive_path=tmp_path / "result.rar", working_dir=tmp_path,
                entries=[r".\file.txt"], password="", compression_level=1,
            )

        runner.assert_not_called()

    def test_does_not_print_password(self, tmp_path: Path, capsys):
        """
        Проверяет, что RarArchiver сам не выводит пароль в stdout или stderr.
        """
        runner = Mock(return_value=(0, []))
        password = "very-secret-password"

        archiver = RarArchiver(rar_exe="Rar.exe", command_runner=runner)

        archiver.create_archive(
            archive_path=tmp_path / "result.rar", working_dir=tmp_path,
            entries=[r".\file.txt"], password=password, compression_level=1,
        )

        captured = capsys.readouterr()

        assert password not in captured.out
        assert password not in captured.err