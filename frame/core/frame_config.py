import json
import os
import importlib.util
from typing import Any

from project_config import CONFIG_DICT

class ConfigManager:
    user_config = {}
    default_config = {}

    @classmethod
    def init_class(cls):
        from frame.core.frame_log import get_logger
        logger = get_logger()
        # 获取测试床
        cls.user_config = {}
        cls.default_config = CONFIG_DICT
        # 读取用户自定义配置文件
        logger.info(' =========================================== ')
        self_conf = None
        logger.info('自定义配置文件格式应为 : {"user_conf": {},"frame_conf": {}}')
        if os.path.exists('self_conf.json'):
            logger.info('根目录存在自定义配置文件 : self_conf.json')
            with open('self_conf.json', encoding='utf-8') as f:
                self_conf = json.load(f)
            for k in self_conf['frame_conf']:
                cls.default_config[k] = self_conf['frame_conf'][k]
        else:
            logger.info('根目录不存在自定义配置文件 : self_conf.json')
        # 桌面客户端 / CI 可以通过环境变量覆盖项目、测试床和测试计划，便于切换执行范围
        frame_overrides = self_conf.get('frame_conf', {}) if self_conf else {}
        env_project = os.environ.get('FRAME_PROJECT_NAME')
        env_root = os.environ.get('FRAME_PROJECT_ROOT')
        env_test_bed = os.environ.get('FRAME_TEST_BED')
        env_task = os.environ.get('FRAME_TASK')
        if env_project:
            cls.default_config['PROJECT_NAME'] = env_project
            if 'LOG_DIR' not in frame_overrides:
                cls.default_config['LOG_DIR'] = os.path.join(env_project, 'case_log')
            if 'REPORT_DIR' not in frame_overrides:
                cls.default_config['REPORT_DIR'] = os.path.join(env_project, 'report')
        if env_root:
            cls.default_config['PROJECT_ROOT'] = env_root
        if env_test_bed:
            cls.default_config['TEST_BED'] = env_test_bed
        if env_task:
            cls.default_config['TASK'] = env_task
        logger.info(f"当前测试床为 : {cls.default_config['TEST_BED']}")
        task_bed_path = os.path.join(os.path.join(cls.default_config['PROJECT_NAME'], 'config'), cls.default_config['TEST_BED'] + '.json')
        logger.info(f'测试床路径为 : {task_bed_path}')
        with open(task_bed_path, encoding='utf-8') as f:
            cls.user_config = json.load(f)
        if self_conf is not None:
            for k in self_conf['user_conf']:
                cls.user_config[k] = self_conf['user_conf'][k]
        logger.info(' =========================================== ')

    @classmethod
    def get(cls, key: str, default_value=None) -> Any:
        if key in ConfigManager.user_config:
            return ConfigManager.user_config[key]
        if key in ConfigManager.default_config:
            return ConfigManager.default_config[key]
        if default_value is not None:
            return default_value
        raise KeyError(f"配置项 '{key}' 不存在")
