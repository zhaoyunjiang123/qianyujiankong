from trendradar.storage.manager import StorageManager
from trendradar.core.loader import load_config

storage_manager = None


def get_storage_manager():
    """
    获取 storage_manager 实例
    """
    global storage_manager
    
    if storage_manager is None:
        config = load_config()
        storage_manager = StorageManager(
            data_dir=config.get("STORAGE", {}).get("LOCAL", {}).get("DATA_DIR", "output"),
            enable_txt=config.get("STORAGE", {}).get("FORMATS", {}).get("TXT", True),
            enable_html=config.get("STORAGE", {}).get("FORMATS", {}).get("HTML", True),
            timezone=config.get("TIMEZONE", "Asia/Shanghai"),
        )
    
    return storage_manager


def initialize_storage_manager():
    """
    初始化 storage_manager
    """
    global storage_manager
    
    config = load_config()
    storage_manager = StorageManager(
        data_dir=config.get("STORAGE", {}).get("LOCAL", {}).get("DATA_DIR", "output"),
        enable_txt=config.get("STORAGE", {}).get("FORMATS", {}).get("TXT", True),
        enable_html=config.get("STORAGE", {}).get("FORMATS", {}).get("HTML", True),
        timezone=config.get("TIMEZONE", "Asia/Shanghai"),
    )
    
    return storage_manager
