import os
from datetime import datetime as dt
from io import BufferedReader, BytesIO
import pytz as ptz


# def convert_time(time_data, need_time_format, tz: str | None = 'Europe/Moscow', form: str = '%d-%m-%Y %H:%M:%S'):
#     """
#     time_data - strp/string/timestamp
#     need_time_format - strp/string/timestamp
#     """
#     print(type(time_data), time_data, need_time_format)
#     # datetime.fromtimestamp(timestamp, tz=time_zone)
#     time_data =
#     if tz:
#
#
#     if need_time_format


# print(convert_time(1713185226))
# print(convert_time(1713185226))
# print(convert_time("16-04-2024 10:35:41", "strp"))


def get_time(tz: str | None = 'Europe/Moscow', form: str = '%d-%m-%Y %H:%M:%S', need_time_format="string"):
    """
    need_time_format - strp/string/timestamp
    """
    # if strp:
    #     if tz:
    #         return dt.strptime(dt.now(ptz.timezone(tz)).strftime(form), form)
    #     else:
    #         return dt.strptime(dt.now().strftime(form), form)
    # else:
    #     if tz:
    #         return dt.now(ptz.timezone(tz)).strftime(form)
    #     else:
    #         return dt.now().strftime(form)
    if need_time_format == "strp":
        if tz:
            form += " %z"
            return dt.strptime(dt.now(ptz.timezone(tz)).strftime(form), form)
        else:
            return dt.strptime(dt.now().strftime(form), form)
    elif need_time_format == "string":
        if tz:
            form += " %z"
            return dt.now(ptz.timezone(tz)).strftime(form)
        else:
            return dt.now().strftime(form)
    elif need_time_format == "timestamp":
        if tz:
            form += " %z"
            time_datetime = dt.strptime(dt.now(ptz.timezone(tz)).strftime(form), form)
            return int(time_datetime.timestamp())
        else:
            time_datetime = dt.strptime(dt.now().strftime(form), form)
            return int(time_datetime.timestamp())


# print(get_time("UTC"))


def convert_timestamp_str(time_data: int | str, tz: str | None = 'Europe/Moscow', form: str = '%d-%m-%Y %H:%M:%S'):
    if isinstance(time_data, int):
        if tz:
            form += " %z"
            return dt.fromtimestamp(time_data, tz=ptz.timezone(tz)).strftime(form)
        else:
            return dt.fromtimestamp(time_data).strftime(form)
    elif isinstance(time_data, str):
        if tz:
            form += " %z"
            return int(dt.strptime(time_data, form).timestamp())
        else:
            return int(dt.strptime(time_data, form).timestamp())


# print(convert_timestamp_str(1713185226))
# print(convert_timestamp_str("15-04-2024 15:47:06"))
# now_time = get_time()
# print(now_time)
# timestamp = convert_timestamp_str(now_time)
# print(timestamp)
# now_time = convert_timestamp_str(timestamp, "Europe/Moscow")
# print(now_time)
# now_time = convert_timestamp_str(timestamp, "UTC")
# print(now_time)
# now_time = convert_timestamp_str(timestamp, None)
# print(now_time)


class CustomBytesIO(BytesIO):
    """
    Класс `CustomBytesIO` является подклассом встроенного класса `BytesIO` в Python.
    Он добавляет атрибут `name` к классу `BytesIO`, который представляет имя файла.
    Метод `__init__` принимает аргумент `filename`, присваивает его атрибуту `name`,
    а затем вызывает метод `__init__` родительского класса с любыми оставшимися аргументами
    и аргументами ключевых слов.
    """

    def __init__(self, *args, filename, **kwargs):
        self.name = filename
        super().__init__(*args, **kwargs)


def make_bytes_io_file(file_data, file_name="result.txt"):
    if isinstance(file_data, str):
        file_data = file_data.encode('utf-8')

    return BufferedReader(CustomBytesIO(file_data, filename=file_name))


def custom_dumps(obj, indent=3, dump_all_values=False, nested_obj=False, start_indent=3):
    # print(type(obj), obj)
    if isinstance(obj, dict):
        if obj:
            items = []
            for k, v in obj.items():
                if dump_all_values:
                    # formatted_value = custom_dumps(v, indent * 2, dump_all_values=dump_all_values, nested_obj=True)
                    formatted_value = custom_dumps(v, indent + start_indent,
                                                   dump_all_values=dump_all_values,
                                                   nested_obj=True)
                else:
                    formatted_value = v

                # print(formatted_value)
                # items.append(f'{" " * indent}"{k}": "{formatted_value}"')

                if isinstance(formatted_value, str):
                    if isinstance(v, (dict, list)):
                        items.append(f'{" " * indent}"{k}": {formatted_value}')
                    else:
                        items.append(f'{" " * indent}"{k}": "{formatted_value}"')
                else:
                    # Для нестроковых значений, где кавычки не нужны
                    items.append(f'{" " * indent}"{k}": {formatted_value}')

            inner = ",\n".join(items)
            if nested_obj:
                # return f'{{\n{inner}\n{" " * (indent // 2)}}}'
                return f'{{\n{inner}\n{" " * (indent - start_indent)}}}'
            else:
                return f'{{\n{inner}\n}}'
        else:
            return obj
    elif isinstance(obj, list):
        if obj:
            items = []
            for v in obj:
                if dump_all_values:
                    formatted_value = custom_dumps(v, indent + start_indent,
                                                   dump_all_values=dump_all_values,
                                                   nested_obj=True)
                else:
                    formatted_value = v

                # print(formatted_value)

                if isinstance(formatted_value, str):
                    if isinstance(v, (dict, list)):
                        items.append(f'{" " * indent}{formatted_value}')
                    else:
                        items.append(f'{" " * indent}"{formatted_value}"')
                else:
                    items.append(f'{" " * indent}{formatted_value}')

            inner = ",\n".join(items)
            if nested_obj:
                return f'[\n{inner}\n{" " * (indent - start_indent)}]'
            else:
                return f'[\n{inner}\n]'
        else:
            return obj
    else:
        return obj


def get_pretty_format_dict(cur_dict: dict, dump_all_values=False):
    # print(type(cur_dict), cur_dict)
    nice_dict = custom_dumps(cur_dict, dump_all_values=dump_all_values)
    # print(nice_dict)
    return nice_dict


def get_up_dir(cur_path, up_paths):
    cur_folder = os.path.basename(cur_path)
    # print(cur_folder)

    if cur_folder in up_paths:
        cur_path = os.path.dirname(cur_path)
        # print(cur_path)
        return get_up_dir(cur_path, up_paths)
    else:
        return cur_path


def srm():
    """
    system resource monitoring
    """
    import psutil
    print(f"CPU: {psutil.cpu_percent()}", flush=True)
    virtual_memory = psutil.virtual_memory()
    print(f"USED RAM: {round(virtual_memory.used / 1024 / 1024)} MB; "
          f"{virtual_memory.percent} %", flush=True)
    print(f"AVAILABLE RAM: {round(virtual_memory.available / 1024 / 1024)} MB; "
          f"{round(virtual_memory.available * 100 / virtual_memory.total, 1)} %", flush=True)
