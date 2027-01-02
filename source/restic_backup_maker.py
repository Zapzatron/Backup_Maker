"""
Backup_Maker
Copyright (C) 2026-Present Klochay Alexander

This file is part of Backup_Maker.
It is licensed under the GNU General Public License v3.0 or later.
See the LICENSE file for details.
"""

import os
import sys
# Для того, чтобы можно было запускать из выше стоящей директории (Например, с помощью `python source/tg/run_tg.py "&"`)
sys.path.append(os.getcwd())


import codecs
import re
import subprocess
import json
import time
import os
import argparse
import shutil
from getpass import getpass
import stat
import tempfile
from pathlib import Path
from contextlib import contextmanager
from datetime import datetime
from source import config
from source.archive_maker import Archiver, RarArchiver


def ask_yes_no(prompt: str, *, default: bool) -> bool:
    """Запросить у пользователя ответ да/нет. При пустом вводе выдаётся значение по умолчанию."""
    while True:
        answer = input(prompt).strip().lower().rstrip(".")

        if not answer:
            return default
        if answer in ("да", "д", "yes", "y"):
            return True
        if answer in ("нет", "н", "no", "n"):
            return False

        print("Введите «да» или «нет».")


def load_command_state(settings: config.Settings) -> dict:
    state_path = Path(settings.COMMAND_STATE_FILE)

    if not state_path.exists():
        return {}

    try:
        with state_path.open("r", encoding="utf-8") as file:
            data = json.load(file)

        if not isinstance(data, dict):
            return {}

        return data

    except (OSError, json.JSONDecodeError) as exc:
        print(f"[!] Не удалось прочитать состояние команд: {exc}")
        return {}


def save_command_state(settings: config.Settings, state: dict):
    state_path = Path(settings.COMMAND_STATE_FILE)
    state_path.parent.mkdir(parents=True, exist_ok=True)

    temporary_path = state_path.with_suffix(".tmp")

    with temporary_path.open("w", encoding="utf-8") as file:
        json.dump(state, file, ensure_ascii=False, indent=2)

    temporary_path.replace(state_path)


def is_command_on_cooldown(settings: config.Settings, command_name: str) -> tuple[bool, float]:
    state = load_command_state(settings)

    last_time = state.get(command_name, {}).get("last_success")
    cooldown = settings.COMMANDS_COOLDOWN.get(command_name)

    if last_time is None or cooldown is None:
        return False, 0

    elapsed = time.time() - float(last_time)
    remaining = cooldown - elapsed

    return remaining > 0, max(0, remaining)


def mark_command_success(settings: config.Settings, command_name: str):
    state = load_command_state(settings)

    state[command_name] = {
        "last_success": time.time(),
        "last_success_text": datetime.now().isoformat(timespec="seconds"),
    }

    save_command_state(settings, state)


def stream_command(
        cmd: list[str], _env=None, cwd=None, encoding: str = "utf-8",
        rar_progress: bool = False, restic_progress: bool = False
) -> tuple[int, list[str]]:
    # \x08 — Backspace. Считаем его границей обновления только для RAR.
    separator = re.compile(r"[\r\n\x08]+" if rar_progress else r"[\r\n]+")
    restic_status = re.compile(r"^\[\d+(?::\d{2})+\]\s+\d+(?:\.\d+)?%")
    decoder = codecs.getincrementaldecoder(encoding)(errors="replace")
    lines: list[str] = []
    tail = ""

    last_percent = None
    progress_visible = False

    # У Tee из предыдущего примера streams[0] — исходная консоль.
    # Без Tee пишем напрямую в sys.stdout.
    console = getattr(sys.stdout, "streams", (sys.stdout,))[0]
    interactive = getattr(console, "isatty", lambda: False)()
    progress_width = 0

    def finish_progress() -> None:
        nonlocal progress_visible, progress_width
        if progress_visible:
            console.write("\n")
            console.flush()
            progress_visible = False
            progress_width = 0

    def emit(line: str) -> None:
        nonlocal last_percent, progress_visible, progress_width

        if not line or (rar_progress and not line.strip()):
            return

        if restic_progress and interactive:
            status = line.strip()
            if restic_status.match(status):
                # Стираем остаток предыдущей строки, если новая короче.
                progress_width = max(progress_width, len(status))
                console.write("\r" + status.ljust(progress_width))
                console.flush()
                progress_visible = True
                return

        if rar_progress:
            match = re.fullmatch(r"([0-9]{1,3})%", line.strip())
            if match:
                percent = int(match[1])
                if interactive and percent != last_percent:
                    console.write(f"\rRAR: {percent:3d}%")
                    console.flush()
                    last_percent = percent
                    progress_visible = True
                return

        # Обычные сообщения и ошибки идут на новую строку и попадают в лог.
        finish_progress()
        print(line, flush=True)
        lines.append(line)

    def feed(text: str) -> None:
        nonlocal tail
        parts = separator.split(tail + text)
        tail = parts.pop()
        for line in parts:
            emit(line)

        # Если пришло отдельное «42%», выводим его сразу,
        # не дожидаясь следующего Backspace или конца строки.
        if rar_progress and re.fullmatch(r"[ \t]*[0-9]{1,3}%", tail):
            emit(tail.strip())
            tail = ""

    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=_env, cwd=cwd) as proc:
        assert proc.stdout is not None
        while chunk := proc.stdout.read1(4096):
            feed(decoder.decode(chunk))
        feed(decoder.decode(b"", final=True))
        emit(tail)
        finish_progress()
        return proc.wait(), lines


def init_repo(settings: config.Settings):
    print(f"Инициализирую репозиторий: {settings.RESTIC_REPO}")
    rc, _ = stream_command(["restic", "-r", settings.RESTIC_REPO, "init"], settings.ENV)
    if rc != 0:
        raise RuntimeError(f"restic init завершился с кодом {rc}")


def forget_snapshots(settings: config.Settings, snapshot_ids: list[str] | None = None, dry_run: bool = False):
    if snapshot_ids:
        # Точечное удаление указанных снапшотов.
        cmd = ["restic", "-r", settings.RESTIC_REPO, "forget"]

        if dry_run:
            cmd.append("--dry-run")

        cmd.extend(snapshot_ids)
    else:
        # Автоматическая политика хранения.
        cmd = [
            "restic", "-r", settings.RESTIC_REPO, "forget",
            "--group-by", "host,paths,tags",
            "--keep-daily", str(settings.SNAPSHOT_LIMIT),
            "--keep-last", "1",
        ]

        if dry_run:
            cmd.append("--dry-run")

    print("Команда:", " ".join(cmd), flush=True)

    rc, _ = stream_command(cmd, settings.ENV)
    if rc != 0:
        raise RuntimeError(f"restic forget завершился с кодом {rc}")


def prune_repo(settings: config.Settings, dry_run: bool = False) -> None:
    cmd = ["restic", "-r", settings.RESTIC_REPO, "prune"]

    if dry_run:
        print("Проверяю сколько можно освободить места в репозитории Restic...")
        cmd += ["--dry-run"]
    else:
        print("Освобождаю место в репозитории Restic...")

    rc, _ = stream_command(cmd, settings.ENV)
    if rc != 0:
        raise RuntimeError(f"restic prune завершился с кодом {rc}")


def check_repo(settings: config.Settings, read_data=False) -> None:
    cmd = ["restic", "-r", settings.RESTIC_REPO, "check"]

    if read_data:
        cmd += ["--read-data"]
        print("Считываю все данные из хранилища, расшифровываю и сверяю хеши блоков...")
    else:
        print("Проверяю структуру репозитория Restic: индексы, деревья, метаданные и доступность ссылок на пакеты данных...")

    rc, _ = stream_command(cmd, settings.ENV)
    if rc != 0:
        raise RuntimeError(f"restic check завершился с кодом {rc}")


def run_command_if_due(settings: config.Settings, command_name: str, command_func, args=()):
    on_cooldown, remaining = is_command_on_cooldown(settings, command_name)

    if on_cooldown:
        remaining_days = remaining / 86400
        print(f"Команда {command_name} пока не требуется. Осталось примерно {remaining_days:.1f} дн.", flush=True)
        return False

    print(f"Cooldown {command_name} истёк. Запускаю команду {command_name}...", flush=True)

    command_func(settings, *args)

    mark_command_success(settings, command_name)
    return True


def run_backup(settings: config.Settings):
    print("Создаю бэкап...")
    try:
        os.makedirs(settings.RESTIC_REPO, exist_ok=True)
    except FileNotFoundError as e:
        raise RuntimeError(f"{str(e)}. Попробуйте поменять 'backup_location_path' или проверьте путь вручную.")

    # --skip-if-unchanged не создаёт снапшот, если ничего не изменилось
    # --verbose показывает прогресс и текущий файл
    cmd = (
            ["restic", "-r", settings.RESTIC_REPO, "backup", "--skip-if-unchanged", "--verbose=2"]
            + settings.BACKUP_INFO["backup_paths"]
            + settings.BACKUP_INFO.get("exclude_dirs_flags", [])
    )
    rc, lines = stream_command(cmd, settings.ENV)

    if rc != 0:
        combined = "\n".join(lines)

        if "repository does not exist: unable to open config file" in combined:
            init_repo(settings)
            run_backup(settings)
        else:
            raise RuntimeError(f"restic backup завершился с кодом {rc}")
    else:
        print("Удаляю лишние снапшоты...")
        forget_snapshots(settings)
        run_command_if_due(settings, "prune", prune_repo)

        read_data_ran = run_command_if_due(settings, "check_read_data", check_repo, (True,))

        if read_data_ran:
            mark_command_success(settings, "check")
        else:
            run_command_if_due(settings, "check", check_repo)


def get_snapshot_path_sizes(settings: config.Settings, snapshot_id: str, paths: list[str],) -> dict[str, int]:
    result = subprocess.run(
        ["restic", "-r", settings.RESTIC_REPO, "ls", "--json", snapshot_id],
        capture_output=True, encoding="utf-8", env=settings.ENV,
    )

    if result.returncode != 0:
        error = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(f"Не удалось получить содержимое снапшота {snapshot_id}:\n{error}")

    # Нормализуем корни:
    # F:\Documents -> /F/Documents
    roots = {
        to_internal_path(path).replace("\\", "/").rstrip("/").casefold(): path
        for path in paths
    }

    sizes = {path: 0 for path in paths}

    for line in result.stdout.splitlines():
        if not line.strip():
            continue

        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue

        # В JSON-выводе restic ls файл обычно имеет type == "file".
        if item.get("type") != "file":
            continue

        item_path = item.get("path")
        if not item_path:
            continue

        item_path = item_path.replace("\\", "/").rstrip("/")
        item_path_lower = item_path.casefold()

        for root_key, original_path in roots.items():
            if item_path_lower == root_key or item_path_lower.startswith(root_key + "/"):
                sizes[original_path] += int(item.get("size", 0))
                break
    return sizes


def format_size_gb(size_bytes: int) -> str:
    return f"{size_bytes / 1024**3:.2f} ГБ"


def get_snapshots(settings: config.Settings) -> list[dict]:
    result = subprocess.run(
        ["restic", "-r", settings.RESTIC_REPO, "snapshots", "--json"],
        capture_output=True, encoding="utf-8", env=settings.ENV,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())
    return json.loads(result.stdout)


def print_available_snapshots(settings: config.Settings, snapshots: list[dict], show_path_sizes: bool = False):
    print("\nДоступные снапшоты:")
    for i, snapshot in enumerate(snapshots, start=1):
        snapshot_time = datetime.fromisoformat(snapshot["time"]).strftime(settings.TIME_FORMAT)

        summary = snapshot.get("summary") or {}
        total_bytes = summary.get("total_bytes_processed", 0)
        data_added = summary.get("data_added", 0)

        size_str = format_size_gb(total_bytes)
        added_str = f"+{data_added / 1024**2:.1f} МБ новых" if data_added else ""
        print(f"[{i}] {snapshot_time}  id={snapshot['short_id']}  {size_str}  {added_str}")

        print("      Пути в снапшоте:")

        paths = snapshot.get("paths", [])

        if paths:
            path_sizes = {}

            if show_path_sizes:
                path_sizes = get_snapshot_path_sizes(settings=settings, snapshot_id=snapshot["id"], paths=paths)

            for path in paths:
                if show_path_sizes:
                    print(f"        - {path} {format_size_gb(path_sizes[path])}")
                else:
                    print(f"        - {path}")
        else:
            print("        - нет данных")

        print()


def choose_snapshot(settings: config.Settings, snapshots: list[dict]) -> dict:
    if not snapshots:
        raise ValueError("Нет доступных снапшотов")

    print_available_snapshots(settings, snapshots)
    raw = input("\nВыбери номер снапшота [Enter = последний]: ").strip()

    if not raw:
        return snapshots[-1]

    try:
        num = int(raw)
    except ValueError as exc:
        raise ValueError("Введите целый номер снапшота") from exc

    if not 1 <= num <= len(snapshots):
        raise ValueError(f"Номер снапшота должен быть от 1 до {len(snapshots)}")

    return snapshots[num - 1]


def choose_paths(snapshot: dict) -> tuple[list[str], list[int]]:
    backed_paths = snapshot["paths"]
    if not backed_paths:
        raise ValueError("В снапшоте нет путей для экспорта")

    print("\nДоступные пути в снапшоте:")
    for i, path in enumerate(backed_paths, start=1):
        print(f"  [{i}] {path}")

    raw = input("\nВведи номера через запятую (или Enter = все): ").strip()

    if not raw:
        path_nums = list(range(1, len(backed_paths) + 1))
    else:
        try:
            path_nums = sorted({int(part.strip()) for part in raw.split(",")})
        except ValueError as exc:
            raise ValueError("Введите целые номера через запятую, например: 1,3,5") from exc

        if any(not 1 <= num <= len(backed_paths) for num in path_nums):
            raise ValueError(f"Номера путей должны быть от 1 до {len(backed_paths)}")

    paths = [backed_paths[num - 1] for num in path_nums]
    return paths, path_nums


def to_internal_path(win_path: str) -> str:
    """F:\\Games\\X -> /f/Games/X (формат путей внутри снапшота restic)."""
    p = win_path.replace("\\", "/")
    drive, _, rest = p.partition(":/")
    if drive and rest:  # это абсолютный путь с диском
        return f"/{drive}/{rest}"
        # return f"/{drive.lower()}/{rest}"
    return p


def find_snapshot(snapshots: list[dict], ref: str) -> dict:
    if ref == "latest":
        return snapshots[-1]

    matches = [s for s in snapshots if s["id"].startswith(ref.lower())]
    if len(matches) != 1:
        raise ValueError(f"Снапшот {ref!r} не найден или ID неоднозначен")
    return matches[0]


def show_snapshot_changes(
        settings: config.Settings, snapshot_ref: str = "latest",
        base_ref: str | None = None, details: bool = False,
):
    snapshots = sorted(
        get_snapshots(settings),
        key=lambda s: datetime.fromisoformat(s["time"]),
    )
    if not snapshots:
        raise ValueError("Нет доступных снапшотов")

    target = find_snapshot(snapshots, snapshot_ref)

    if base_ref is not None:
        base = find_snapshot(snapshots, base_ref)
    else:
        # По возможности сравниваем с родителем, записанным в снапшоте.
        parent_id = target.get("parent")
        base = next((s for s in snapshots if s["id"] == parent_id), None)

        if base is None:
            # Родитель мог быть удалён политикой хранения или не задан.
            target_time = datetime.fromisoformat(target["time"])
            base = next(
                (
                    s for s in reversed(snapshots)
                    if s["hostname"] == target["hostname"]
                    and datetime.fromisoformat(s["time"]) < target_time
                ),
                None,
            )
            if base is None:
                raise ValueError(
                    "Нет более раннего снапшота этого хоста. "
                    "Укажите базу явно через --base ID."
                )
            print("Родитель недоступен: сравниваю с предыдущим "
                  "сохранившимся снапшотом этого хоста.")

    if base["id"] == target["id"]:
        raise ValueError("Выберите два разных снапшота")

    print(f"Сравнение: {base['short_id']} → {target['short_id']}")

    result = subprocess.run(
        [
            "restic", "-r", settings.RESTIC_REPO, "diff", "--json",
            base["id"], target["id"],
        ],
        capture_output=True,
        encoding="utf-8",
        env=settings.ENV,
    )
    if result.returncode != 0:
        error = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(f"restic diff: код {result.returncode}\n{error}")

    # Берём корни из обоих снапшотов: так видно и удалённые из бэкапа папки.
    roots = {}
    for snapshot in (base, target):
        for path in snapshot.get("paths", []):
            key = to_internal_path(path).rstrip("/").casefold()
            roots[key] = path

    # Если корни вложены друг в друга, запись относится к самому точному.
    root_keys = sorted(roots, key=len, reverse=True)
    counts: dict[str, list[int]] = {}

    for line in result.stdout.splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        if record.get("message_type") != "change":
            continue

        path = record["path"]
        modifier = record["modifier"]
        key = path.rstrip("/").casefold()

        root = next(
            (r for r in root_keys if key == r or key.startswith(r + "/")),
            None,
        )
        if root is None and any(r.startswith(key + "/") for r in root_keys):
            # Служебный предок корня, например /F/ или /F/Projects/.
            continue

        label = roots[root] if root is not None else "(вне известных корней)"
        row = counts.setdefault(label, [0, 0, 0])
        column = 0 if modifier == "+" else 1 if modifier == "-" else 2
        row[column] += 1

        if details:
            print(f"  {modifier:>3}  {path}")

    if not counts:
        print("Различий не найдено.")
        return

    print("\nИзменённые папки: + добавлено, − удалено, ~ изменено")
    for label, (added, removed, changed) in sorted(counts.items()):
        print(f"  {label}: +{added}  −{removed}  ~{changed}")


def _has_any_file(directory: str) -> bool:
    for _, _, files in os.walk(directory):
        if files:
            return True
    return False


def restore_to_temp(settings: config.Settings, snapshot_id: str, paths: list[str], temp_dir: str):
    include_flags = [f"--include={to_internal_path(p)}" for p in paths]
    cmd = ["restic", "-r", settings.RESTIC_REPO, "restore", snapshot_id, "--target", temp_dir] + include_flags

    restore_env = {**settings.ENV, "RESTIC_PROGRESS_FPS": "0.2"}
    rc, _ = stream_command(cmd, _env=restore_env, restic_progress=True)
    if rc != 0:
        raise RuntimeError(f"restic restore завершился с кодом {rc}")

    if not _has_any_file(temp_dir):
        raise RuntimeError(
            "Ничего не восстановлено — паттерн --include не совпал.\n"
            f"Проверь 'restic -r {settings.RESTIC_REPO} ls {snapshot_id}' и сравни формат путей."
        )


def get_snapshot_contents(settings: config.Settings, snapshot_id: str) -> list[dict]:
    """Получить список файлов и папок снимка через restic ls --json."""
    result = subprocess.run(
        ["restic", "-r", settings.RESTIC_REPO, "ls", "--json", snapshot_id],
        capture_output=True, encoding="utf-8", env=settings.ENV,
    )

    if result.returncode != 0:
        error = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(f"Не удалось прочитать содержимое снимка {snapshot_id}:\n{error}")

    contents = []
    for line in result.stdout.splitlines():
        if not line.strip():
            continue

        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Некорректный JSON в выводе restic ls: {line}") from exc

        # У restic ls --json встречаются служебные записи, пропускаем их.
        if item.get("message_type") == "node" or "path" in item:
            if item.get("path") and item.get("type") in ("file", "dir", "symlink"):
                contents.append(item)

    return contents


def display_snapshot_contents(contents: list[dict]) -> None:
    """Показать нумерованный список путей снимка."""
    print("\nСодержимое снимка:")
    for index, item in enumerate(contents, start=1):
        item_type = item.get("type", "unknown")
        size = item.get("size")
        size_text = f", {format_size_gb(int(size))}" if item_type == "file" and size is not None else ""
        print(f"  [{index}] [{item_type}] {item['path']}{size_text}")


def choose_restore_paths(contents: list[dict]) -> list[str]:
    """Выбрать отдельные файлы/папки или весь снимок."""
    if not contents:
        raise ValueError("В выбранном снимке нет доступных файлов или папок")

    display_snapshot_contents(contents)
    raw = input("\nНомера путей через запятую, Enter = весь снимок: ").strip()

    if not raw:
        return []

    try:
        numbers = sorted({int(part.strip()) for part in raw.split(",")})
    except ValueError as exc:
        raise ValueError("Введите номера через запятую, например: 1,3,5") from exc

    if any(number < 1 or number > len(contents) for number in numbers):
        raise ValueError(f"Номера должны быть от 1 до {len(contents)}")

    return [contents[number - 1]["path"] for number in numbers]


def _find_restore_conflicts(staging_dir: Path, destination_dir: Path) -> list[Path]:
    """Найти файлы назначения, которые будут затронуты восстановлением."""
    conflicts = []

    for source in staging_dir.rglob("*"):
        if not source.is_file() and not source.is_symlink():
            continue

        relative = source.relative_to(staging_dir)
        target = destination_dir / relative
        if target.exists() or target.is_symlink():
            conflicts.append(target)

    return conflicts


def _copy_restore_tree(staging_dir: Path, destination_dir: Path, *, overwrite: bool) -> None:
    """
    Перенести staging-содержимое в каталог назначения.

    При overwrite=False существующие файлы оставляются без изменений.
    """
    destination_dir.mkdir(parents=True, exist_ok=True)

    for source in staging_dir.rglob("*"):
        relative = source.relative_to(staging_dir)
        target = destination_dir / relative

        if source.is_dir() and not source.is_symlink():
            target.mkdir(parents=True, exist_ok=True)
            continue

        target.parent.mkdir(parents=True, exist_ok=True)

        if target.exists() or target.is_symlink():
            if not overwrite:
                continue
            if target.is_dir() and not target.is_symlink():
                raise RuntimeError(f"Нельзя заменить файл каталогом или каталог файлом: {target}")
            target.unlink()

        if source.is_symlink():
            target.symlink_to(os.readlink(source))
        else:
            shutil.copy2(source, target)


def restore_snapshot(settings: config.Settings, *, snapshot: dict, selected_paths: list[str], destination_dir: Path) -> None:
    """
    Восстановить весь снимок или выбранные пути в заданный каталог.

    Сначала restic записывает восстановленные данные во временный каталог.
    Данные из staging переносятся в назначение только после проверки конфликтов.
    """
    destination_dir = destination_dir.expanduser().resolve()

    print(f"\nСнимок: {snapshot['short_id']}")
    print(f"Каталог назначения: {destination_dir}")
    if selected_paths:
        print("Будут восстановлены:")
        for path in selected_paths:
            print(f"  - {path}")
    else:
        print("Будет восстановлен весь снимок.")

    if not ask_yes_no("Начать восстановление? [да/нет] (Enter = да): ", default=True):
        print("Восстановление отменено.")
        return

    destination_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="backup_maker_restore_") as temp:
        staging_dir = Path(temp) / "restore"
        staging_dir.mkdir()

        print(f"Восстанавливаю во временную папку: {staging_dir}")
        restore_to_temp(settings, snapshot["short_id"], selected_paths, str(staging_dir))

        restored_files = [path for path in staging_dir.rglob("*") if path.is_file() or path.is_symlink()]
        if not restored_files:
            raise RuntimeError("Restic завершился без ошибки, но файлов для восстановления не найдено")

        conflicts = _find_restore_conflicts(staging_dir, destination_dir)
        overwrite = False

        if conflicts:
            print(f"\nНайдено существующих файлов: {len(conflicts)}")
            for path in conflicts[:20]:
                print(f"  - {path}")
            if len(conflicts) > 20:
                print(f"  ... и ещё {len(conflicts) - 20}")

            overwrite = ask_yes_no(
                "Перезаписать перечисленные существующие файлы? [да/нет] (Enter = нет): ",
                default=False,
            )

        _copy_restore_tree(staging_dir, destination_dir, overwrite=overwrite)

        if conflicts and not overwrite:
            print(f"Восстановление завершено. Новые файлы перенесены; существующие файлы оставлены без изменений ({len(conflicts)}).")
        else:
            print(f"Восстановление завершено. Восстановлено файлов: {len(restored_files)}")


def restore_backup(settings: config.Settings, destination: str | None = None) -> None:
    snapshots = get_snapshots(settings)
    snapshot = choose_snapshot(settings, snapshots)

    contents = get_snapshot_contents(settings, snapshot["short_id"])
    selected_paths = choose_restore_paths(contents)

    if destination:
        destination_dir = Path(destination)
    else:
        raw_destination = input("\nКаталог для восстановления: ").strip().strip('"')
        if not raw_destination:
            raise ValueError("Каталог назначения не может быть пустым")
        destination_dir = Path(raw_destination)

    selected_description = "весь снимок" if not selected_paths else ", ".join(selected_paths)
    print("\nПредварительная информация:")
    print(f"  Снимок: {snapshot['short_id']}")
    print(f"  Данные: {selected_description}")
    print(f"  Назначение: {destination_dir.expanduser().resolve()}")

    restore_snapshot(settings, snapshot=snapshot, selected_paths=selected_paths, destination_dir=destination_dir)


def remove_readonly(func, path, exc_info):
    """
    Обработчик ошибок shutil.rmtree для Windows.
    Restic или сторонняя программа иногда могут оставить read-only-файлы.
    """
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except Exception as e:
        print(f"[!] Не удалось удалить {path}: {e}")


def remove_directory(path: str):
    if not os.path.exists(path):
        return

    shutil.rmtree(path, ignore_errors=False, onerror=remove_readonly)


def get_export_password(settings: config.Settings) -> str:
    password = settings.EXPORT_ARCHIVE_PASSWORD

    if password:
        return password

    password = getpass("Введите пароль для архива: ")

    if not password:
        raise RuntimeError("Пароль не может быть пустым")

    return password


def get_rar_executable(settings: config.Settings) -> str:
    rar_exe = settings.RAR_EXE

    if os.path.isfile(rar_exe):
        return rar_exe

    if shutil.which(rar_exe):
        return rar_exe

    raise RuntimeError("Не найден Rar.exe. Укажите путь к нему в config.RAR_EXE.")


def prepare_archive_entries(restored_dir: Path, archive_dir: Path, paths: list[str]) -> list[str]:
    archive_dir.mkdir()

    moves: list[tuple[Path, Path]] = []
    names: set[str] = set()

    for original in paths:
        # То же преобразование, что используется для --include:
        # F:\Games\folder_1 -> /F/Games/folder_1
        internal = to_internal_path(original).lstrip("/")
        source = restored_dir / internal
        name = Path(original.rstrip("\\/")).name or source.name

        if not source.exists():
            raise RuntimeError(f"Restic не восстановил выбранный путь: {original}")

        if name.casefold() in names:
            raise RuntimeError(f"Совпадают имена в корне архива: {name}")

        names.add(name.casefold())
        moves.append((source, archive_dir / name))

    # Если в снапшоте выбраны и родительская папка, и её подпапка,
    # перенос подпапки изменил бы содержимое родительской. Не делаем это молча.
    sources = [source.resolve() for source, _ in moves]
    for i, source in enumerate(sources):
        if any(
            other in source.parents
            for j, other in enumerate(sources)
            if i != j
        ):
            raise RuntimeError("Выбраны вложенные пути. Для экспорта выберите родительскую папку или её подпапку, но не обе.")

    for source, destination in moves:
        source.rename(destination)  # В отличие от shutil.move, не копирует.

    # .\ защищает от интерпретации имени, начинающегося на "-", как флага.
    return [f".\\{destination.name}" for _, destination in moves]


def get_export_compression_level(settings: config.Settings, paths: list[str]) -> int:
    def path_key(path: str) -> str:
        return os.path.normcase(os.path.normpath(path))

    levels_by_path = {}
    for path, level in settings.BACKUP_INFO.get("export_compression_levels", {}).items():
        if type(level) is not int or not 0 <= level <= 5:
            raise ValueError(f"Для {path!r} уровень сжатия должен быть целым числом от 0 до 5")
        levels_by_path[path_key(path)] = level

    default_level = levels_by_path.get("default", 1)
    selected = [
        (path, levels_by_path.get(path_key(path), default_level))
        for path in paths
    ]
    if not selected:
        raise ValueError("Не выбрано ни одного пути для экспорта")

    levels = {level for _, level in selected}
    if len(levels) > 1:
        details = "\n".join(f"  {path}: -m{level}" for path, level in selected)
        raise ValueError(
            "Для одного RAR нужен один уровень сжатия. "
            "Экспортируйте пути с разными уровнями отдельно:\n"
            f"{details}"
        )

    return levels.pop()


def export_one_archive(
        settings: config.Settings, *, snapshot: dict, paths: list[str], path_nums: list[int],
        compression_level: int, output_dir: Path, temp_base: Path | None,
        archiver: Archiver, password: str, log_path: Path
) -> None:
    date_str = datetime.fromisoformat(snapshot["time"]).strftime("%d-%m-%Y")

    if len(paths) == 1:
        p = Path(paths[0])
        # p.anchor; Windows: `<Буква диска>:\`; Linux: `/`
        parts = p.parts[1:] if p.anchor else p.parts
        label = "__".join(parts) or p.drive.rstrip(":") or "root"
    else:
        # print(paths)
        # print(path_nums)
        # 1,2,4,5,8          3,6,7
        label = "_".join(map(str, path_nums))

    output_archive = output_dir / f"export___{label}___{date_str}_{snapshot['short_id']}{archiver.extension}"
    # print(output_archive)
    # sys.exit(0)

    if output_archive.exists():
        raise FileExistsError(f"Архив уже существует: '{output_archive}'")

    with tempfile.TemporaryDirectory(prefix=".archive_build_", dir=output_dir) as build:
        draft = Path(build) / output_archive.name
        with tempfile.TemporaryDirectory(prefix="restic_export_temp_", dir=temp_base) as work:
            restored_dir = Path(work) / "restore"
            archive_dir = Path(work) / "archive"
            restored_dir.mkdir()

            print(f"Восстанавливаю во временную папку: {restored_dir}")
            restore_to_temp(settings, snapshot["short_id"], paths, str(restored_dir))
            entries = prepare_archive_entries(restored_dir, archive_dir, paths)

            log_name = "__export_log.txt"
            log_copy = archive_dir / log_name
            if log_copy.exists():
                raise FileExistsError(f"Имя {log_name} зарезервировано для лога")

            print("Выбранные пути для экспорта:")
            for num, path in zip(path_nums, paths):
                print(f"  [{num}] {path}")

            print(f"Уровень сжатия RAR: -m{compression_level}")

            packing_started_at = datetime.now()
            print(f"Создаю защищённый временный архив: {draft}")
            print(f"Время начала упаковки: {packing_started_at.strftime(settings.PRINT_TIME_FORMAT)}")
            print("В архив войдёт копия лога на момент начала упаковки.")

            sys.stdout.flush()
            sys.stderr.flush()
            shutil.copyfile(log_path, log_copy)

            entries.append(rf".\{log_name}")

            archiver.create_archive(
                archive_path=draft, working_dir=archive_dir, entries=entries,
                password=password, compression_level=compression_level
            )

            packing_ended_at = datetime.now()
            print(f"Время окончания упаковки: {packing_ended_at.strftime(settings.PRINT_TIME_FORMAT)}")
            print(f"Упаковка длилась: {packing_ended_at - packing_started_at}")

        draft.rename(output_archive)

    size_gb = os.path.getsize(output_archive) / 1024 ** 3
    print(f"Архив готов: '{output_archive}' ({size_gb:.2f} ГБ)")


def export_backup(settings: config.Settings, log_path: Path, export_dir=None):
    snapshot = choose_snapshot(settings, get_snapshots(settings))
    paths, path_nums = choose_paths(snapshot)

    separate = len(paths) > 1 and ask_yes_no(
        "Сохранить каждый путь отдельным архивом? [да / нет] (Enter = да): ",
        default=True,
    )
    print() # Нужен, чтобы вывод выбора путей снапшота не соединялся со следующим выводом

    if separate:
        groups = [([path], [num]) for path, num in zip(paths, path_nums)]
    else:
        groups = [(paths, path_nums)]

    # Проверяем уровни сжатия до начала восстановления.
    jobs = [
        (group_paths, group_nums, get_export_compression_level(settings, group_paths))
        for group_paths, group_nums in groups
    ]

    backup_location = Path(settings.BACKUP_INFO["backup_location_path"])
    output_dir = Path(export_dir or backup_location).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    if settings.EXPORT_TEMP_LOCATION == "backup":
        backup_location.mkdir(parents=True, exist_ok=True)
        temp_base = backup_location
    elif settings.EXPORT_TEMP_LOCATION == "system":
        temp_base = None  # tempfile сам выберет системную папку.
    else:
        raise ValueError("EXPORT_TEMP_LOCATION должен быть 'backup' или 'system'")

    rar_exe = RarArchiver.find_executable(settings.RAR_EXE)

    archiver = RarArchiver(rar_exe=rar_exe, command_runner=stream_command)

    password = get_export_password(settings)

    for index, (group_paths, group_nums, compression_level) in enumerate(jobs, start=1):
        if separate:
            print(f"\nАрхив {index}/{len(jobs)}: {group_paths[0]}")

        export_one_archive(
            settings, snapshot=snapshot, paths=group_paths, path_nums=group_nums,
            compression_level=compression_level, output_dir=output_dir, temp_base=temp_base,
            archiver=archiver, password=password, log_path=log_path
        )


class Tee:
    def __init__(self, *streams):
        self.streams = streams

    def write(self, data):
        for stream in self.streams:
            stream.write(data)
            stream.flush()

    def flush(self):
        for stream in self.streams:
            stream.flush()


def cleanup_old_logs(settings: config.Settings, prefix: str):
    log_dir = settings.LOG_DIR
    os.makedirs(log_dir, exist_ok=True)

    logs = sorted(
        Path(log_dir).glob(f"{prefix}_*.txt"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )

    for old_log in logs[settings.LOG_LIMIT:]:
        try:
            old_log.unlink()
        except Exception as e:
            print(f"[!] Не удалось удалить лог {old_log}: {e}")


@contextmanager
def operation_log(settings: config.Settings, prefix: str):
    os.makedirs(settings.LOG_DIR, exist_ok=True)

    timestamp = datetime.now().strftime(settings.TIME_FORMAT)

    log_path = os.path.join(settings.LOG_DIR, f"{prefix}_{timestamp}.txt")

    old_stdout = sys.stdout
    old_stderr = sys.stderr

    with open(log_path, "w", encoding="utf-8", errors="replace") as log_file:
        sys.stdout = Tee(old_stdout, log_file)
        sys.stderr = Tee(old_stderr, log_file)

        try:
            print(f"Лог операции: {log_path}")
            start_time = datetime.now()
            print(f"Время начала: {start_time.strftime(settings.PRINT_TIME_FORMAT)}")
            yield Path(log_path), start_time
        finally:
            end_time = datetime.now()
            print(f"Время окончания: {end_time.strftime(settings.PRINT_TIME_FORMAT)}")
            print(f"{start_time} --> {end_time} = {end_time - start_time}")

            sys.stdout = old_stdout
            sys.stderr = old_stderr

    cleanup_old_logs(settings, prefix)


EXIT_MODE = "none"


def main():
    global EXIT_MODE

    parser = argparse.ArgumentParser(description='Restic Backup Maker')

    parser.add_argument(
        "--exit_mode", choices=["none", "wait_10_seconds", "wait_any_key"], default="none",
        help="Режим завершения работы: none (выход сразу), wait_10_seconds (ждать 10 сек), wait_any_key (ждать нажатие клавиши)"
    )

    subparsers = parser.add_subparsers(dest='command', help='Доступные команды')

    mode_choices = ['production', 'test']

    # Команда backup - ежедневный бэкап
    backup_parser = subparsers.add_parser('backup', help='Запустить бэкап')
    backup_parser.add_argument('type', choices=mode_choices, help='Тип запускаемого приложения')

    # Команда snapshots - список снапшотов
    snapshots_parser = subparsers.add_parser('snapshots', help='Получить список снапшотов')
    snapshots_parser.add_argument('type', choices=mode_choices, help='Тип запускаемого приложения')
    snapshots_parser.add_argument("--snapshot", default=None, help="Показать только указанный снапшот")
    snapshots_parser.add_argument("--sizes", action="store_true", help="Показать размер каждого пути")

    restore_parser = subparsers.add_parser("restore", help="Восстановить файлы или папки из снимка")
    restore_parser.add_argument("type", choices=mode_choices, help="Тип запускаемого приложения")
    restore_parser.add_argument("destination", nargs="?", default=None, help="Каталог назначения. Если не указан, будет запрошен интерактивно.")

    # Команда export - интерактивный выбор --> .rar с паролем с шифрованием имён
    export_parser = subparsers.add_parser('export', help='Экспортировать бэкап в RAR')
    export_parser.add_argument('type', choices=mode_choices, help='Тип запускаемого приложения')
    export_parser.add_argument('export_dir', nargs='?', default=None, help='Путь куда экспортировать. По умолчанию используется backup_location_path.')

    changes_parser = subparsers.add_parser("changes", help="Показать изменения между снапшотами")
    changes_parser.add_argument("type", choices=mode_choices)
    changes_parser.add_argument("snapshot", nargs="?", default="latest")
    changes_parser.add_argument("--base", metavar="ID")
    changes_parser.add_argument("--details", action="store_true")

    forget_parser = subparsers.add_parser("forget", help="Удалить снапшоты или применить политику хранения")
    forget_parser.add_argument("type", choices=mode_choices)
    forget_parser.add_argument("run_mode", nargs="?", choices=["dry", "real"], default="dry")
    forget_parser.add_argument("snapshot_ids", nargs="*", help="ID снапшотов для точечного удаления")

    prune_parser = subparsers.add_parser("prune", help="Освободить место в репозитории")
    prune_parser.add_argument("type", choices=mode_choices)
    prune_parser.add_argument("run_mode", choices=["real", "dry", "scheduled"], default="real")


    args = parser.parse_args()

    # print(f"Полная команда: {' '.join(sys.argv)}")
    # print(args)

    EXIT_MODE = args.exit_mode

    if not args.command:
        parser.print_help()
        return 0

    settings = config.Settings(args.type)
    # print(settings)

    def run_command(log_path: Path):
        try:
            print(f"Полная команда: {' '.join(sys.argv)}")

            if args.command == 'backup':
                run_backup(settings)
            elif args.command == 'snapshots':
                snapshots = get_snapshots(settings)

                if args.snapshot:
                    snapshots = [snapshot for snapshot in snapshots if snapshot["id"].startswith(args.snapshot)]

                    if not snapshots:
                        raise ValueError(f"Снапшот не найден: {args.snapshot}")

                print_available_snapshots(settings, snapshots, show_path_sizes=args.sizes)
            elif args.command == "restore":
                restore_backup(settings, destination=args.destination)
            elif args.command == 'export':
                export_backup(settings, log_path=log_path, export_dir=args.export_dir)
            elif args.command == "changes":
                show_snapshot_changes(settings, args.snapshot, args.base, args.details)
            elif args.command == "forget":
                forget_snapshots(settings, snapshot_ids=args.snapshot_ids, dry_run=args.run_mode == "dry")
            elif args.command == "prune":
                if args.run_mode == "scheduled":
                    run_command_if_due(settings, "prune", prune_repo)
                else:
                    prune_repo(settings, args.run_mode == "dry")
            else:
                parser.print_help()
            return 0
        except Exception as e:
            print(f"Ошибка в main().run_command()! {e.__class__}: {e}")
            return 1

    with operation_log(settings, args.command) as (log_path, log_started_at):
        return run_command(log_path)



def kill_process(seconds, exit_status: int | str = 0):
    time.sleep(1)

    for i in range(seconds):
        print(f"Процесс будет завершён через {seconds - i} секунд.", flush=True)
        time.sleep(1)

    sys.exit(exit_status)


if __name__ == "__main__":
    try:
        exit_code = main()
        if exit_code != 0:
            sys.exit(exit_code)
    except Exception as e:
        print(f"Ошибка при вызове main()! <{e.__class__}>: {e}")
        sys.exit(1)

    if EXIT_MODE == "wait_10_seconds":
        kill_process(10)
    elif EXIT_MODE == "wait_any_key":
        input("Для продолжения нажмите любую клавишу ...: ")
