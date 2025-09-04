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

# sys.exit()

import tkinter as tk
import zipfile
from source.general.tools import get_time, get_up_dir
import io
import traceback
import time
from secret_data import config
from datetime import datetime as dt
# import threading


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


extra_exit_logs = ""


def zipdir_by_listdir(path, ziph, start_path=None):
    global extra_exit_logs

    # ziph - это zipfile handle
    # microsoft_office_file_extensions = [".pptx", ".xlsx", ".docx", ]
    write_wait_time = 60 * 2
    write_retry_number = 5

    if start_path is None:
        start_path = os.path.abspath(os.path.join(path, '..'))

    entries = os.listdir(path)

    entries.sort()

    for entry in entries:
        # print(entry)

        new_path = os.path.join(path, entry)

        if entry.startswith("~$"):
            # временный файл, просто пропускаем (скорее всего его сгенерировал Microsoft Office)
            # extra_exit_logs += f"[{get_time()}] Файл '{new_path}' не будет добавлен в бэкап. Скорее всего он временный."
            extra_exit_logs += f"[{get_time()}] Пропущен временный файл: '{new_path}'\n"
            continue

        if os.path.isdir(new_path):
            # Если entry является директорией, рекурсивно обходим её содержимое
            zipdir_by_listdir(new_path, ziph, start_path)
        else:
            # Unexpected type(s): (LiteralString | str | bytes, str | Any)
            relative_path = os.path.relpath(new_path, start_path)  # type: ignore

            # print(type(relative_path), relative_path)
            # need_backup_file = True

            for i in range(1, write_retry_number + 1):
                try:
                    # if need_backup_file and os.path.exists(new_path):
                    #     ziph.write(new_path, relative_path)
                    if os.path.exists(new_path):
                        ziph.write(new_path, relative_path)
                    break
                except PermissionError:
                    # print(entry)
                    # for file_extension in microsoft_office_file_extensions:
                    #     if entry.endswith(file_extension):
                    #         if entry.startswith("~$"):
                    #             # временный office файл, просто пропускаем
                    #             need_backup_file = False
                    #             break
                    #
                    #         # иначе — это обычный office-файл, показываем ошибки
                    #
                    #         temp_error_message = (f"[{get_time()}] Microsoft Office блокирует доступ к '{new_path}'.\n"
                    #                               f"Файл будет пропущен и бэкап других файлов продолжится.")
                    #
                    #         print("-" * 110, flush=True)
                    #         print(temp_error_message, flush=True)
                    #         print("-" * 110, flush=True)
                    #         extra_exit_logs += temp_error_message
                    #         show_error_message_async(error_message=temp_error_message)
                    #
                    #         need_backup_file = False
                    #         break
                    #
                    # if not need_backup_file:
                    #     break

                    if i == write_retry_number:
                        raise PermissionError(f"[{get_time()}] Доступ к '{new_path}' ограничен. "
                                              f"(Попытки: ({i}/{write_retry_number}))")
                    else:
                        print("-" * 110, flush=True)
                        print(f"[{get_time()}] Доступ к '{new_path}' ограничен.\n"
                              f"Попробую ещё раз через {write_wait_time} секунд. "
                              f"(Попытки: ({i}/{write_retry_number}))",
                              flush=True)
                        print("-" * 110, flush=True)

                        time.sleep(write_wait_time)

            print(new_path, flush=True)


time_to_zip_live = config.TIME_TO_ZIP_LIVE
backup_start_time = get_time(need_time_format="strp")

backup_info = config.BACKUP_INFO
# print(backup_info)
# exit()


now_date = get_time()[:10]
# now_date = "10-05-2024"

backup_location_path = backup_info["backup_location_path"]

if not os.path.exists(backup_location_path):
    os.makedirs(backup_location_path)

zip_file_path = os.path.join(backup_location_path, f"{now_date}.zip")
# print(zip_file_path)

if os.path.exists(zip_file_path):
    sys.exit(0)

work_dir = os.getcwd()
work_dir = get_up_dir(work_dir, ["source", ])

if config.IS_PRODUCTION:
    logs_dir_path = os.path.join(work_dir, "data", "logs")
else:
    logs_dir_path = os.path.join(work_dir, "local", "tests", "data", "logs")

exit_logs_file_name = "exit_logs.txt"
logs_file_path = os.path.join(logs_dir_path, exit_logs_file_name)
zip_files_list = [
    zip_file for zip_file in os.listdir(backup_location_path)
    if zip_file.endswith(".zip")
]
# print(zip_files_list)


def extract_date(zip_filename):
    # Извлечение даты из формата "дд-мм-гггг.zip"
    date_str = zip_filename[:-4]  # Удаление расширения ".zip"
    return dt.strptime(date_str, "%d-%m-%Y")


zip_files_list = sorted(zip_files_list, key=extract_date)
# print(zip_files_list)

# используется for i in range и берётся по 0-му индексу вместо for zip_file in zip_files_list,
# потому что при удалении имени из списка индекс не меняется
# Например, ['14-07-2024.zip', '15-07-2024.zip', '16-07-2024.zip']
# '14-07-2024.zip' (0-ой индекс) удаляется, получается ['15-07-2024.zip', '16-07-2024.zip'],
# далее ищется по 1-му индексу, но индексация в zip_files_list сдвинулась
# и из-за этого удаляется '16-07-2024.zip', а не '15-07-2024.zip'.
for i in range(len(zip_files_list)):
    zip_file_name = zip_files_list[0]

    # print(zip_files_list)
    # print(zip_file_name)
    # print(is_zip_deletion_needed(time_to_zip_live, zip_file_name[:-4]))

    if is_zip_deletion_needed(time_to_zip_live, zip_file_name[:-4]):
        remaining_files = len(zip_files_list)
        # print(remaining_files)
        # print(time_to_zip_live)

        if remaining_files > 1:  # Нужно, чтобы хотя бы один файл бэкапа оставался в наличии
            print(f"Файл {zip_file_name} будет удалён.", flush=True)
            os.remove(os.path.join(backup_location_path, zip_file_name))
            zip_files_list.remove(zip_file_name)

# exit()


def show_error_message(error_message):
    root = tk.Tk()
    root.title("Error")

    root.bell()

    # Создание текстового виджета для отображения ошибки
    text_widget = tk.Text(root, wrap='none')  # Отключить перенос слов
    text_widget.insert(tk.END, error_message)
    text_widget.config(state=tk.DISABLED)  # Запретить редактирование текста
    text_widget.pack(expand=True, fill='both')

    # Обновить задачи для расчета размера окна
    root.update_idletasks()

    # Получить размер текста в символах
    num_lines = int(text_widget.index('end-1c').split('.')[0])
    num_chars = max(len(line) for line in error_message.split('\n'))

    # Установить размер окна на основе размера текста
    char_width = 9  # Средняя ширина символа в пикселях
    line_height = 20  # Высота строки в пикселях
    # max_width, max_height = 1000, 800
    max_width, max_height = 2000, 800
    # calculated_width, calculated_height = char_width * num_chars + 40, line_height * num_lines + 40
    calculated_width, calculated_height = char_width * num_chars, line_height * num_lines + 20
    # print(calculated_width, calculated_height)
    width, height = min(max_width, calculated_width), min(max_height, calculated_height)
    # print(width, height)
    root.geometry(f"{width}x{height}")

    # Кнопка для закрытия окна
    button = tk.Button(root, text="Закрыть", command=root.destroy)
    button.pack()

    # Запуск главного цикла окна
    root.mainloop()


# threads = []
#
#
# def show_error_message_async(error_message):
#     temp_thread = threading.Thread(target=show_error_message, args=(error_message,), daemon=True)
#
#     threads.append(temp_thread)
#
#     temp_thread.start()


def kill_process(seconds, exit_status: int | str = 0):
    time.sleep(1)

    for i in range(seconds):
        print(f"Процесс будет завершён через {seconds - i} секунд.", flush=True)
        time.sleep(1)

    sys.exit(exit_status)


def handle_exception(error_text=None):
    if os.path.exists(zip_file_path):
        os.remove(zip_file_path)

    if not error_text:
        string_manager = io.StringIO()
        traceback.print_exc(file=string_manager)
        error = string_manager.getvalue()
        error_text = (f"[{get_time()}] Произошла ошибка при создании {zip_file_path}. Этот zip удалён.\n"
                      f"{error.strip()}")

    print("-" * 110, flush=True)
    print(error_text, flush=True)
    print("-" * 110, flush=True)

    show_error_message(error_text)

    kill_process(10, 1)


try:
    with zipfile.ZipFile(zip_file_path, 'w', compression=zipfile.ZIP_DEFLATED) as zipf:
        for backup_path in backup_info["backup_paths"]:
            zipdir_by_listdir(backup_path, zipf)
except Exception:
    handle_exception()
except KeyboardInterrupt:
    handle_exception(f"[{get_time()}] KeyboardInterrupt. {zip_file_path} будет удалён.")

backup_end_time = get_time(need_time_format="strp")

extra_exit_logs = f"\nДополнительная информация:\n{extra_exit_logs}" if extra_exit_logs else ""
exit_logs = (f"Начало работы: {backup_start_time.strftime('%Y-%m-%d %H:%M:%S %z')}\n"
             f"Окончание работы: {backup_end_time.strftime('%Y-%m-%d %H:%M:%S %z')}\n"
             f"Времени прошло: {backup_end_time - backup_start_time}{extra_exit_logs}")

print(exit_logs, flush=True)

if not os.path.exists(logs_dir_path):
    os.makedirs(logs_dir_path)

with open(logs_file_path, "w", encoding="UTF-8") as file_write:
    file_write.write(exit_logs)

with zipfile.ZipFile(zip_file_path, "a", compression=zipfile.ZIP_DEFLATED) as zipf:
    zipf.write(logs_file_path, exit_logs_file_name)

# for thread in threads:
#     thread.join()

kill_process(10)
