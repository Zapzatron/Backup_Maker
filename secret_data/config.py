import sys


# Запустить производственный Backup или тестовый
if len(sys.argv) >= 2 and sys.argv[1] == "PRODUCTION_MODE":
    IS_PRODUCTION = True
else:
    IS_PRODUCTION = False

TEST_BACKUP_INFO = {
    "backup_location_path": r"F:\Games\Programming_Projects\Python\Zapzatron_Club\Data_Backup\local\tests\backup",
    "backup_paths": [
        r"F:\Games\Programming_Projects\Python\Zapzatron_Club\Data_Backup\local\tests\data_for_backup\folder_1",
        r"F:\Games\Programming_Projects\Python\Zapzatron_Club\Data_Backup\local\tests\data_for_backup\folder_2",
    ]
}
PROD_BACKUP_INFO = {
    # "backup_location_path": r"E:\Backup",
    "backup_location_path": r"D:\Backup",
    "backup_paths": [
        r"F:\Documents",
        r"F:\Education",
        # r"F:\Games\Minecraft",
        r"F:\Games\Programming_Projects",
        r"F:\Installations",
        r"F:\Photo",
        r"F:\Video",
    ]
}
BACKUP_INFO = PROD_BACKUP_INFO if IS_PRODUCTION else TEST_BACKUP_INFO
# Сколько дней не удалять старый бэкап
TIME_TO_ZIP_LIVE = 2  # Дни TTZL
