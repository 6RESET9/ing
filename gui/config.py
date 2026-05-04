# -*- coding: utf-8 -*-
"""GUI 配置管理：读写 cfg.local.json，兼容打包路径。"""

import json
import os
import sys

def get_app_dir():
    """返回应用所在目录，兼容 PyInstaller 打包。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


DEFAULT_CONFIG = {
    "review_api": {
        "api_key": "",
        "api_key_env": "",
        "api_format": "openai",
        "base_url": "",
        "model": "",
    },
    "consistency_api": {
        "api_key": "",
        "api_key_env": "",
        "api_format": "openai",
        "base_url": "",
        "model": "",
    },
    "review_policy": "",
    "consistency_policy": "",
    "background_drafts": {},
    "MAX_WORKERS": 2,
    "BATCH_SIZE": 5,
    "default_directory": "",
}


def get_config_path(config_name="cfg.local.json"):
    """返回配置文件完整路径。"""
    return os.path.join(get_app_dir(), config_name)


def load_gui_config(path=None):
    """读取配置文件，文件不存在则返回默认配置。"""
    path = path or get_config_path()
    if not os.path.exists(path):
        return dict(DEFAULT_CONFIG)
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data


def save_gui_config(data, path=None):
    """将配置写回文件。"""
    path = path or get_config_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
