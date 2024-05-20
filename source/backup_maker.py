import os
import sys
# Для того, чтобы можно было запускать из выше стоящей директории (Например, с помощью `python source/tg/run_tg.py "&"`)
sys.path.append(os.getcwd())

import source.general.packages as packages_py


packages = [
    "pytz==2024.1",
]

print("-" * 27, flush=True)
print("Checking required packages.", flush=True)
packages_py.check_req_packages(packages)
print("Required packages checked.", flush=True)
print("-" * 27, flush=True)

import zipfile
from source.general.tools import get_time, get_up_dir
import io
import traceback
import time
from datetime import datetime as dt


def is_zip_deletion_needed(ttl: int, date_to_check: str, form: str = "%d-%m-%Y"):
    """

    :param ttl: количество дней
    :param date_to_check: дата для проверки
    :param form: формат для получения strp из date_to_check
    :return: True если нужно удалить, False, если не нужно
    """
    # print(ttl)
    # print(date_to_check)
    date_to_check_strp = dt.strptime(f"{date_to_check} +0300", f"{form} %z")
    # print(date_to_check_strp)
    current_date = get_time(tz="Europe/Moscow", form="%d-%m-%Y", need_time_format="strp")
    # print(current_date)
    delta = current_date - date_to_check_strp
    # print(delta)
    # print(delta.days)

    if delta.days > ttl:
        return True
    else:
        return False


def zipdir_by_walk(path, ziph):
    # ziph - это zipfile handle
    # write_wait_time = 60
    write_wait_time = 60 * 2
    write_retry_number = 5

    for root, dirs, files in os.walk(path):
        for file in files:
            file_path = os.path.join(root, file)
            start_path = os.path.abspath(os.path.join(path, '..'))

            # print(file_path, flush=True)
            # print(start_path)

            # relative_path = os.path.relpath(str(file_path), start_path)
            relative_path = os.path.relpath(file_path, start_path)  # type: ignore

            # print(type(relative_path), relative_path)

            for i in range(1, write_retry_number + 1):
                try:
                    if os.path.exists(file_path):
                        ziph.write(file_path, relative_path)
                    break
                except PermissionError:
                    if i == write_retry_number:
                        raise PermissionError(f"[{get_time()}] Доступ к {file_path} ограничен. "
                                              f"(Попытки: ({i}/{write_retry_number}))")
                    else:
                        print("-" * 110, flush=True)
                        print(f"[{get_time()}] Доступ к {file_path} ограничен.\n"
                              f"Попробую ещё раз через {write_wait_time} секунд. "
                              f"(Попытки: ({i}/{write_retry_number}))",
                              flush=True)
                        print("-" * 110, flush=True)

                        time.sleep(write_wait_time)

            print(file_path, flush=True)


def zipdir_by_listdir(path, ziph, start_path=None):
    # ziph - это zipfile handle
    write_wait_time = 60 * 2
    write_retry_number = 5

    if start_path is None:
        start_path = os.path.abspath(os.path.join(path, '..'))

    entries = os.listdir(path)

    entries.sort()

    for entry in entries:
        # print(entry)

        new_path = os.path.join(path, entry)

        if os.path.isdir(new_path):
            # Если entry является директорией, рекурсивно обходим её содержимое
            zipdir_by_listdir(new_path, ziph, start_path)
        else:
            # relative_path = os.path.relpath(str(file_path), start_path)
            # Unexpected type(s): (LiteralString | str | bytes, str | Any)
            relative_path = os.path.relpath(new_path, start_path)  # type: ignore

            # print(type(relative_path), relative_path)

            for i in range(1, write_retry_number + 1):
                try:
                    if os.path.exists(new_path):
                        ziph.write(new_path, relative_path)
                    break
                except PermissionError:
                    if i == write_retry_number:
                        raise PermissionError(f"[{get_time()}] Доступ к {new_path} ограничен. "
                                              f"(Попытки: ({i}/{write_retry_number}))")
                    else:
                        print("-" * 110, flush=True)
                        print(f"[{get_time()}] Доступ к {new_path} ограничен.\n"
                              f"Попробую ещё раз через {write_wait_time} секунд. "
                              f"(Попытки: ({i}/{write_retry_number}))",
                              flush=True)
                        print("-" * 110, flush=True)

                        time.sleep(write_wait_time)

            print(new_path, flush=True)


time_to_zip_live = 1  # Дни TTZL
backup_place = r"E:\Backup"

work_dir = os.getcwd()
work_dir = get_up_dir(work_dir, ["source", ])

logs_dir_path = os.path.join(work_dir, "data", "logs")
logs_file_path = os.path.join(logs_dir_path, "exit_logs.txt")


for zip_file in os.listdir(backup_place):
    if zip_file[-4:] == ".zip":
        # print(zip_file)
        if is_zip_deletion_needed(time_to_zip_live, zip_file[:-4]):
            # print(f"Файл {zip_file} будет удалён.", flush=True)
            os.remove(os.path.join(backup_place, zip_file))

now_date = get_time()[:10]
# now_date = "10-05-2024"

zip_file_path = os.path.join(backup_place, f"{now_date}.zip")
# print(zip_file_path)

if os.path.exists(zip_file_path):
    sys.exit(0)

backup_start_time = get_time(need_time_format="strp")
# exit()
backup_paths = [
                [
                    "F:",
                    [
                        # r"F:\Games\Programming_Projects\Python\Zapzatron_Club\Data_Backup\local\tests\folder_1",
                        # r"F:\Games\Programming_Projects\Python\Zapzatron_Club\Data_Backup\local\tests\folder_2",
                        r"F:\Documents",
                        r"F:\Education",
                        r"F:\Games\Minecraft",
                        r"F:\Games\Programming_Projects",
                        r"F:\Installations",
                        r"F:\Photo",
                        r"F:\Video"
                    ]
                ],
                # [
                #     r"C:",
                #     [
                #         r""
                #     ]
                # ]
              ]


def kill_process(seconds, exit_status: int | str = 0):
    time.sleep(5)

    for i in range(seconds):
        print(f"Процесс будет завершён через {seconds - i} секунд.", flush=True)
        time.sleep(1)

    sys.exit(exit_status)


try:
    with zipfile.ZipFile(zip_file_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for a in range(len(backup_paths)):
            for b in range(len(backup_paths[a][1])):
                # print(a, b)
                # print(backup_paths[a][0])
                # print(backup_paths[a][1][b])
                # print(backup_paths[a][1][b][2:])

                # zipdir_by_walk(backup_paths[a][1][b], zipf)
                zipdir_by_listdir(backup_paths[a][1][b], zipf)
except Exception:
    string_manager = io.StringIO()
    traceback.print_exc(file=string_manager)
    error = string_manager.getvalue()
    print("-" * 110, flush=True)
    print(error, flush=True)
    delete_zip_text = f"[{get_time()}] Произошла ошибка при создании {zip_file_path}. Этот zip будет удалён."
    print(delete_zip_text, flush=True)
    print("-" * 110, flush=True)

    os.remove(os.path.join(backup_place, zip_file_path))

    kill_process(10)

backup_end_time = get_time(need_time_format="strp")

exit_logs = (f"Начало работы: {backup_start_time.strftime('%Y-%m-%d %H:%M:%S %z')}"
             f"\nОкончание работы: {backup_end_time.strftime('%Y-%m-%d %H:%M:%S %z')}"
             f"\nВремени прошло: {backup_end_time - backup_start_time}")

print(exit_logs, flush=True)

if not os.path.exists(logs_dir_path):
    os.makedirs(logs_dir_path)

with open(logs_file_path, "w", encoding="UTF-8") as file_write:
    file_write.write(exit_logs)

kill_process(10)
