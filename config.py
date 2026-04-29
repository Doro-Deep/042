#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能邮件批量发送与监控系统 - 配置管理模块
负责加载和管理系统配置，支持配置文件和环境变量
"""

import os
import json
from typing import Dict, Any, Optional
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class EmailConfig:
    """
    邮件服务器配置数据类
    """
    smtp_server: str = ""
    smtp_port: int = 587
    smtp_ssl: bool = True
    smtp_tls: bool = True
    email_address: str = ""
    email_password: str = ""
    sender_name: str = ""
    reply_to: str = ""
    max_retries: int = 3
    retry_delay: int = 5  # 重试延迟（秒）
    timeout: int = 30  # 连接超时（秒）
    max_connections: int = 10  # 最大并发连接数
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "smtp_server": self.smtp_server,
            "smtp_port": self.smtp_port,
            "smtp_ssl": self.smtp_ssl,
            "smtp_tls": self.smtp_tls,
            "email_address": self.email_address,
            "email_password": self.email_password,
            "sender_name": self.sender_name,
            "reply_to": self.reply_to,
            "max_retries": self.max_retries,
            "retry_delay": self.retry_delay,
            "timeout": self.timeout,
            "max_connections": self.max_connections
        }


@dataclass
class SystemConfig:
    """
    系统配置数据类
    """
    data_dir: str = "./data"
    templates_dir: str = "./templates"
    logs_dir: str = "./logs"
    attachments_dir: str = "./attachments"
    recipients_file: str = "./data/recipients.csv"
    templates_file: str = "./data/templates.json"
    logs_file: str = "./logs/email_system.log"
    send_logs_file: str = "./logs/send_logs.json"
    
    # 发送配置
    send_interval: float = 1.0  # 发送间隔（秒）
    batch_size: int = 50  # 每批发送数量
    batch_delay: float = 5.0  # 批处理间隔（秒）
    
    # 打开率追踪
    enable_open_tracking: bool = True
    tracking_server_host: str = "0.0.0.0"
    tracking_server_port: int = 8080
    
    # 日志级别
    log_level: str = "INFO"
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "data_dir": self.data_dir,
            "templates_dir": self.templates_dir,
            "logs_dir": self.logs_dir,
            "attachments_dir": self.attachments_dir,
            "recipients_file": self.recipients_file,
            "templates_file": self.templates_file,
            "logs_file": self.logs_file,
            "send_logs_file": self.send_logs_file,
            "send_interval": self.send_interval,
            "batch_size": self.batch_size,
            "batch_delay": self.batch_delay,
            "enable_open_tracking": self.enable_open_tracking,
            "tracking_server_host": self.tracking_server_host,
            "tracking_server_port": self.tracking_server_port,
            "log_level": self.log_level
        }


class ConfigManager:
    """
    配置管理器类
    负责加载、保存和管理系统配置
    """
    
    # 默认配置文件路径
    DEFAULT_CONFIG_PATH = "./config.json"
    DEFAULT_CONFIG_EXAMPLE_PATH = "./config.example.json"
    
    def __init__(self, config_path: Optional[str] = None):
        """
        初始化配置管理器
        
        Args:
            config_path: 配置文件路径，如果不提供则使用默认路径
        """
        self.config_path = config_path or self.DEFAULT_CONFIG_PATH
        self.email_config = EmailConfig()
        self.system_config = SystemConfig()
        self._load_config()
    
    def _load_config(self) -> None:
        """
        加载配置文件
        如果配置文件不存在，则创建默认配置
        """
        config_file = Path(self.config_path)
        
        if config_file.exists():
            try:
                with open(config_file, 'r', encoding='utf-8') as f:
                    config_data = json.load(f)
                
                # 加载邮件配置
                if 'email' in config_data:
                    email_data = config_data['email']
                    self.email_config.smtp_server = email_data.get('smtp_server', '')
                    self.email_config.smtp_port = email_data.get('smtp_port', 587)
                    self.email_config.smtp_ssl = email_data.get('smtp_ssl', True)
                    self.email_config.smtp_tls = email_data.get('smtp_tls', True)
                    self.email_config.email_address = email_data.get('email_address', '')
                    self.email_config.email_password = email_data.get('email_password', '')
                    self.email_config.sender_name = email_data.get('sender_name', '')
                    self.email_config.reply_to = email_data.get('reply_to', '')
                    self.email_config.max_retries = email_data.get('max_retries', 3)
                    self.email_config.retry_delay = email_data.get('retry_delay', 5)
                    self.email_config.timeout = email_data.get('timeout', 30)
                    self.email_config.max_connections = email_data.get('max_connections', 10)
                
                # 加载系统配置
                if 'system' in config_data:
                    system_data = config_data['system']
                    self.system_config.data_dir = system_data.get('data_dir', './data')
                    self.system_config.templates_dir = system_data.get('templates_dir', './templates')
                    self.system_config.logs_dir = system_data.get('logs_dir', './logs')
                    self.system_config.attachments_dir = system_data.get('attachments_dir', './attachments')
                    self.system_config.recipients_file = system_data.get('recipients_file', './data/recipients.csv')
                    self.system_config.templates_file = system_data.get('templates_file', './data/templates.json')
                    self.system_config.logs_file = system_data.get('logs_file', './logs/email_system.log')
                    self.system_config.send_logs_file = system_data.get('send_logs_file', './logs/send_logs.json')
                    self.system_config.send_interval = system_data.get('send_interval', 1.0)
                    self.system_config.batch_size = system_data.get('batch_size', 50)
                    self.system_config.batch_delay = system_data.get('batch_delay', 5.0)
                    self.system_config.enable_open_tracking = system_data.get('enable_open_tracking', True)
                    self.system_config.tracking_server_host = system_data.get('tracking_server_host', '0.0.0.0')
                    self.system_config.tracking_server_port = system_data.get('tracking_server_port', 8080)
                    self.system_config.log_level = system_data.get('log_level', 'INFO')
            
            except json.JSONDecodeError as e:
                print(f"配置文件格式错误，使用默认配置: {e}")
            except Exception as e:
                print(f"加载配置文件失败，使用默认配置: {e}")
        
        # 从环境变量覆盖配置
        self._load_from_env()
        
        # 确保必要的目录存在
        self._ensure_directories()
    
    def _load_from_env(self) -> None:
        """
        从环境变量加载配置（优先级更高）
        环境变量格式：EMAIL_* 和 SYSTEM_*
        """
        # 邮件配置
        env_smtp_server = os.environ.get('EMAIL_SMTP_SERVER')
        if env_smtp_server:
            self.email_config.smtp_server = env_smtp_server
        
        env_smtp_port = os.environ.get('EMAIL_SMTP_PORT')
        if env_smtp_port:
            self.email_config.smtp_port = int(env_smtp_port)
        
        env_ssl = os.environ.get('EMAIL_SMTP_SSL')
        if env_ssl is not None:
            self.email_config.smtp_ssl = env_ssl.lower() in ('true', '1', 'yes')
        
        env_tls = os.environ.get('EMAIL_SMTP_TLS')
        if env_tls is not None:
            self.email_config.smtp_tls = env_tls.lower() in ('true', '1', 'yes')
        
        env_email = os.environ.get('EMAIL_ADDRESS')
        if env_email:
            self.email_config.email_address = env_email
        
        env_password = os.environ.get('EMAIL_PASSWORD')
        if env_password:
            self.email_config.email_password = env_password
        
        env_sender_name = os.environ.get('EMAIL_SENDER_NAME')
        if env_sender_name:
            self.email_config.sender_name = env_sender_name
        
        env_reply_to = os.environ.get('EMAIL_REPLY_TO')
        if env_reply_to:
            self.email_config.reply_to = env_reply_to
        
        # 系统配置
        env_log_level = os.environ.get('SYSTEM_LOG_LEVEL')
        if env_log_level:
            self.system_config.log_level = env_log_level.upper()
        
        env_tracking_port = os.environ.get('SYSTEM_TRACKING_PORT')
        if env_tracking_port:
            self.system_config.tracking_server_port = int(env_tracking_port)
    
    def _ensure_directories(self) -> None:
        """
        确保必要的目录存在
        """
        directories = [
            self.system_config.data_dir,
            self.system_config.templates_dir,
            self.system_config.logs_dir,
            self.system_config.attachments_dir
        ]
        
        for directory in directories:
            Path(directory).mkdir(parents=True, exist_ok=True)
    
    def save_config(self) -> None:
        """
        保存当前配置到配置文件
        """
        config_data = {
            'email': self.email_config.to_dict(),
            'system': self.system_config.to_dict()
        }
        
        config_file = Path(self.config_path)
        config_file.parent.mkdir(parents=True, exist_ok=True)
        
        with open(config_file, 'w', encoding='utf-8') as f:
            json.dump(config_data, f, ensure_ascii=False, indent=4)
        
        print(f"配置已保存到: {config_file}")
    
    def create_example_config(self) -> None:
        """
        创建示例配置文件
        """
        example_config = {
            'email': {
                'smtp_server': 'smtp.example.com',
                'smtp_port': 587,
                'smtp_ssl': True,
                'smtp_tls': True,
                'email_address': 'your_email@example.com',
                'email_password': 'your_password_or_app_token',
                'sender_name': '智能邮件系统',
                'reply_to': 'support@example.com',
                'max_retries': 3,
                'retry_delay': 5,
                'timeout': 30,
                'max_connections': 10
            },
            'system': {
                'data_dir': './data',
                'templates_dir': './templates',
                'logs_dir': './logs',
                'attachments_dir': './attachments',
                'recipients_file': './data/recipients.csv',
                'templates_file': './data/templates.json',
                'logs_file': './logs/email_system.log',
                'send_logs_file': './logs/send_logs.json',
                'send_interval': 1.0,
                'batch_size': 50,
                'batch_delay': 5.0,
                'enable_open_tracking': True,
                'tracking_server_host': '0.0.0.0',
                'tracking_server_port': 8080,
                'log_level': 'INFO'
            }
        }
        
        example_path = Path(self.DEFAULT_CONFIG_EXAMPLE_PATH)
        with open(example_path, 'w', encoding='utf-8') as f:
            json.dump(example_config, f, ensure_ascii=False, indent=4)
        
        print(f"示例配置文件已创建: {example_path}")
    
    def validate_email_config(self) -> Dict[str, bool]:
        """
        验证邮件配置是否完整
        
        Returns:
            包含验证结果的字典，key为配置项，value为是否有效
        """
        validation = {
            'smtp_server': bool(self.email_config.smtp_server),
            'smtp_port': self.email_config.smtp_port > 0,
            'email_address': bool(self.email_config.email_address and '@' in self.email_config.email_address),
            'email_password': bool(self.email_config.email_password)
        }
        return validation
    
    def is_email_config_valid(self) -> bool:
        """
        检查邮件配置是否完整有效
        
        Returns:
            True如果配置有效，否则False
        """
        validation = self.validate_email_config()
        return all(validation.values())


# 创建全局配置管理器实例
_config_manager: Optional[ConfigManager] = None


def get_config_manager() -> ConfigManager:
    """
    获取全局配置管理器实例（单例模式）
    
    Returns:
        配置管理器实例
    """
    global _config_manager
    if _config_manager is None:
        _config_manager = ConfigManager()
    return _config_manager


def get_email_config() -> EmailConfig:
    """
    获取邮件配置（便捷方法）
    
    Returns:
        邮件配置实例
    """
    return get_config_manager().email_config


def get_system_config() -> SystemConfig:
    """
    获取系统配置（便捷方法）
    
    Returns:
        系统配置实例
    """
    return get_config_manager().system_config


if __name__ == "__main__":
    # 测试配置管理
    config_manager = get_config_manager()
    
    print("=== 当前邮件配置 ===")
    print(f"SMTP服务器: {config_manager.email_config.smtp_server}")
    print(f"SMTP端口: {config_manager.email_config.smtp_port}")
    print(f"邮箱地址: {config_manager.email_config.email_address}")
    print(f"配置有效性: {'有效' if config_manager.is_email_config_valid() else '无效'}")
    
    print("\n=== 当前系统配置 ===")
    print(f"数据目录: {config_manager.system_config.data_dir}")
    print(f"日志目录: {config_manager.system_config.logs_dir}")
    print(f"打开率追踪: {'启用' if config_manager.system_config.enable_open_tracking else '禁用'}")
    print(f"追踪端口: {config_manager.system_config.tracking_server_port}")
    
    # 创建示例配置
    config_manager.create_example_config()
    
    print("\n=== 配置验证 ===")
    validation = config_manager.validate_email_config()
    for key, value in validation.items():
        print(f"  {key}: {'✓' if value else '✗'}")
