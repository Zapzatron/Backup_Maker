"""
Backup_Maker
Copyright (C) 2026-Present Klochay Alexander

This file is part of Backup_Maker.
It is licensed under the GNU General Public License v3.0 or later.
See the LICENSE file for details.
"""

from __future__ import annotations

import os
import shutil
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Callable


CommandRunner = Callable[..., tuple[int, list[str]]]


class Archiver(ABC):
    """Общий интерфейс архиватора."""

    extension: str

    @abstractmethod
    def create_archive(self, *, archive_path: Path, working_dir: Path, entries: list[str], password: str, compression_level: int) -> None:
        """
        Создать архив.

        archive_path:
            Путь к создаваемому архиву.

        working_dir:
            Рабочий каталог архиватора.

        entries:
            Относительные имена файлов и каталогов внутри working_dir.

        password:
            Пароль архива.

        compression_level:
            Уровень сжатия конкретного архиватора.
        """
        raise NotImplementedError


class RarArchiver(Archiver):
    """Архиватор на основе консольного Rar.exe."""

    extension = ".rar"

    def __init__(self, rar_exe: str, command_runner: CommandRunner):
        self.rar_exe = rar_exe
        self.command_runner = command_runner

    @staticmethod
    def find_executable(rar_exe: str) -> str:
        """
        Проверить наличие Rar.exe.

        Поддерживаются как абсолютные пути, так и имя из PATH.
        """
        if os.path.isfile(rar_exe):
            return rar_exe

        if shutil.which(rar_exe):
            return rar_exe

        raise RuntimeError("Не найден Rar.exe. Укажите путь к нему в config.RAR_EXE.")

    def create_archive(self, *, archive_path: Path, working_dir: Path, entries: list[str], password: str, compression_level: int) -> None:
        if not entries:
            raise ValueError("Не переданы элементы для архивации")

        if not 0 <= compression_level <= 5:
            raise ValueError("Уровень сжатия RAR должен быть целым числом от 0 до 5")

        if not password:
            raise ValueError("Пароль архива не может быть пустым")

        command = [
            self.rar_exe, "a", f"-m{compression_level}",
            "-idn", # Не выводить имена добавляемых файлов.
            "-idc", # Не выводить строку с copyright WinRAR.
            f"-hp{password}", # Пароль передаётся только архиватору. Его нельзя печатать или включать в лог.
            str(archive_path),
            *entries,
        ]

        return_code, _ = self.command_runner(cmd=command, cwd=working_dir, encoding="cp866", rar_progress=True)

        if return_code != 0:
            raise RuntimeError(f"Создание RAR завершилось с кодом {return_code}")