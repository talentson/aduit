"""
版本管理模块
集中管理整个项目的版本号
"""

# 主版本号 - 更新此文件将统一更新整个项目的版本
VERSION = "5.1.0"
VERSION_MAJOR = 5
VERSION_MINOR = 1
VERSION_PATCH = 0

# 版本名称
VERSION_NAME = "v5.1.0"


# 完整版本信息
def get_version_info() -> dict:
    """获取完整的版本信息"""
    return {
        "version": VERSION,
        "major": VERSION_MAJOR,
        "minor": VERSION_MINOR,
        "patch": VERSION_PATCH,
        "name": VERSION_NAME,
    }


def get_version() -> str:
    """获取版本号字符串"""
    return VERSION
