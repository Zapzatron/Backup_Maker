from secret_data import secret_config
import os


TEST_BACKUP_INFO = {
    "backup_location_path": r"F:\Projects\workspaces\Backup_Maker\local\tests\backup",
    "backup_paths": [
        r"F:\Projects\workspaces\Backup_Maker\local\tests\data_for_backup\folder_1",
        r"F:\Projects\workspaces\Backup_Maker\local\tests\data_for_backup\folder_2",
    ],
    "exclude_dirs_flags": [
        r"--exclude=F:\Projects\workspaces\Backup_Maker\local\tests\data_for_backup\folder_to_exclude",
        r"--exclude=F:\Projects\workspaces\Backup_Maker\local\tests\data_for_backup\folder_to_exclude_2",
        r"--exclude=F:\Projects\workspaces\Backup_Maker\local\tests\data_for_backup\folder_to_exclude_3",
    ],
    "export_compression_levels": {
        # "путь к папке": "уровень сжатия в winrar -m<указанная цифра>"
        "default": 1, # Для всех неуказанных путей по умолчанию 1.
        r"F:\Projects\workspaces\Backup_Maker\local\tests\data_for_backup\folder_1": 1,
        r"F:\Projects\workspaces\Backup_Maker\local\tests\data_for_backup\folder_2": 1,
    },
}
PROD_BACKUP_INFO = {
    # "backup_location_path": r"C:\Users\vipkl\AppData\Local\Temp\Backup_Maker\new_backup_maker",
    # "backup_location_path": r"E:\Backup",
    # "backup_location_path": r"D:\Backup",
    "backup_location_path": r"D:\Backup\Backup_Maker",
    "backup_paths": [
        r"F:\Documents",
        r"F:\Education",
        r"F:\Projects\models_training_data",
        r"F:\Projects\workspaces",
        r"F:\Installations",
        r"F:\Photo",
        r"F:\Video",
    ],
    "exclude_dirs_flags": [
        r"--exclude=node_modules",
        r"--exclude=venv",
        r"--exclude=.venv",
        r"--exclude=__pycache__",
        r"--exclude=*.pyc",
        r"--exclude=.mypy_cache",
        r"--exclude=.pytest_cache",
    ],
    "export_compression_levels": {
        # "путь к папке": `уровень сжатия в winrar -m<указанная цифра>`
        "default": 1,  # Для всех неуказанных путей по умолчанию 1.
        r"F:\Documents": 1,
        r"F:\Education": 1,
        r"F:\Projects\models_training_data": 3,
        r"F:\Projects\workspaces": 3,
        r"F:\Installations": 1,
        r"F:\Photo": 1,
        r"F:\Video": 1,
    },
}


class Settings:
    def __init__(self, app_type="test"):
        # Тип приложения production или test
        self.APP_TYPE = app_type
        self.BACKUP_INFO = PROD_BACKUP_INFO if app_type == "production" else TEST_BACKUP_INFO

        # настройки логирования всего вывода в txt
        self.LOG_DIR = os.path.join(self.BACKUP_INFO["backup_location_path"], "logs")
        # лимит количества файлов на каждый режим
        self.LOG_LIMIT = 10

        self.TIME_FORMAT = "%d-%m-%Y_%H-%M-%S"
        self.PRINT_TIME_FORMAT = "%d-%m-%Y %H:%M:%S"

        # где будет находиться временная папка для экспорта; "backup" — рядом с репозиторием restic, "system" — системная папка TEMP.
        self.EXPORT_TEMP_LOCATION = "system"
        # Путь до Rar.exe
        self.RAR_EXE = r"C:\Program Files\WinRAR\Rar.exe"
        # Пароль для RAR архива с данными из экспорта
        self.EXPORT_ARCHIVE_PASSWORD = secret_config.EXPORT_ARCHIVE_PASSWORD

        # Пароль для Restic бэкапа
        self.RESTIC_PASSWORD = secret_config.RESTIC_PASSWORD
        # Сколько дней не удалять старый снапшот
        self.SNAPSHOT_LIMIT = 10
        self.RESTIC_REPO = os.path.join(self.BACKUP_INFO["backup_location_path"], "restic")
        self.ENV = {**os.environ, "RESTIC_PASSWORD": self.RESTIC_PASSWORD}

        self.COMMAND_STATE_FILE = os.path.join(self.BACKUP_INFO["backup_location_path"], "command_state.json")
        self.COMMANDS_COOLDOWN = {
            "prune": 14 * 24 * 60 * 60,  # 14 дней
            "check": 14 * 24 * 60 * 60,  # 14 дней
            "check_read_data": 30 * 24 * 60 * 60,  # 30 дней
        }

    def __repr__(self):
        return f"<Settings app_type={self.APP_TYPE}>"
