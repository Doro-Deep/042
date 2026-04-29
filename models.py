#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能邮件批量发送与监控系统 - 数据模型模块
定义系统中使用的所有数据结构和枚举类型
"""

import json
import uuid
from datetime import datetime
from enum import Enum, auto
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field, asdict
from pathlib import Path


class SendStatus(Enum):
    """
    邮件发送状态枚举
    """
    PENDING = "待发送"
    SENDING = "发送中"
    SUCCESS = "发送成功"
    FAILED = "发送失败"
    RETRYING = "重试中"
    CANCELLED = "已取消"


class OpenStatus(Enum):
    """
    邮件打开状态枚举
    """
    NOT_TRACKED = "未追踪"
    NOT_OPENED = "未打开"
    OPENED = "已打开"
    CLICKED = "已点击"


@dataclass
class Recipient:
    """
    收件人数据类
    """
    email: str
    name: str = ""
    company: str = ""
    position: str = ""
    phone: str = ""
    group: str = ""
    custom_fields: Dict[str, Any] = field(default_factory=dict)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        """
        转换为字典格式
        
        Returns:
            包含所有字段的字典
        """
        data = asdict(self)
        data['created_at'] = self.created_at.isoformat()
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Recipient':
        """
        从字典创建收件人实例
        
        Args:
            data: 包含收件人数据的字典
            
        Returns:
            收件人实例
        """
        if 'created_at' in data and isinstance(data['created_at'], str):
            data['created_at'] = datetime.fromisoformat(data['created_at'])
        
        # 移除不在数据类字段中的键
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered_data = {k: v for k, v in data.items() if k in valid_fields}
        
        return cls(**filtered_data)
    
    def is_valid(self) -> bool:
        """
        验证收件人是否有效（至少需要邮箱地址）
        
        Returns:
            True如果有效，否则False
        """
        return bool(self.email and '@' in self.email)


@dataclass
class EmailTemplate:
    """
    邮件模板数据类
    """
    name: str
    subject: str
    html_content: str = ""
    plain_content: str = ""
    variables: List[str] = field(default_factory=list)
    attachments: List[str] = field(default_factory=list)
    enable_tracking: bool = True
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        """
        转换为字典格式
        
        Returns:
            包含所有字段的字典
        """
        data = asdict(self)
        data['created_at'] = self.created_at.isoformat()
        data['updated_at'] = self.updated_at.isoformat()
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'EmailTemplate':
        """
        从字典创建模板实例
        
        Args:
            data: 包含模板数据的字典
            
        Returns:
            模板实例
        """
        for field_name in ['created_at', 'updated_at']:
            if field_name in data and isinstance(data[field_name], str):
                data[field_name] = datetime.fromisoformat(data[field_name])
        
        # 移除不在数据类字段中的键
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered_data = {k: v for k, v in data.items() if k in valid_fields}
        
        return cls(**filtered_data)
    
    def is_valid(self) -> bool:
        """
        验证模板是否有效
        
        Returns:
            True如果有效，否则False
        """
        has_subject = bool(self.subject)
        has_content = bool(self.html_content or self.plain_content)
        return has_subject and has_content


@dataclass
class Attachment:
    """
    附件数据类
    """
    filename: str
    filepath: str
    content_type: str = "application/octet-stream"
    size: int = 0
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    
    def to_dict(self) -> Dict[str, Any]:
        """
        转换为字典格式
        
        Returns:
            包含所有字段的字典
        """
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Attachment':
        """
        从字典创建附件实例
        
        Args:
            data: 包含附件数据的字典
            
        Returns:
            附件实例
        """
        # 移除不在数据类字段中的键
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered_data = {k: v for k, v in data.items() if k in valid_fields}
        
        return cls(**filtered_data)
    
    def exists(self) -> bool:
        """
        检查附件文件是否存在
        
        Returns:
            True如果存在，否则False
        """
        return Path(self.filepath).exists()


@dataclass
class EmailTask:
    """
    邮件发送任务数据类
    """
    recipient: Recipient
    template: EmailTemplate
    attachments: List[Attachment] = field(default_factory=list)
    custom_variables: Dict[str, Any] = field(default_factory=dict)
    send_status: SendStatus = SendStatus.PENDING
    open_status: OpenStatus = OpenStatus.NOT_TRACKED
    retry_count: int = 0
    max_retries: int = 3
    error_message: str = ""
    sent_at: Optional[datetime] = None
    opened_at: Optional[datetime] = None
    tracking_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        """
        转换为字典格式
        
        Returns:
            包含所有字段的字典
        """
        data = {
            'id': self.id,
            'recipient': self.recipient.to_dict() if self.recipient else None,
            'template': self.template.to_dict() if self.template else None,
            'attachments': [a.to_dict() for a in self.attachments],
            'custom_variables': self.custom_variables,
            'send_status': self.send_status.value,
            'open_status': self.open_status.value,
            'retry_count': self.retry_count,
            'max_retries': self.max_retries,
            'error_message': self.error_message,
            'tracking_id': self.tracking_id,
            'created_at': self.created_at.isoformat(),
            'sent_at': self.sent_at.isoformat() if self.sent_at else None,
            'opened_at': self.opened_at.isoformat() if self.opened_at else None
        }
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'EmailTask':
        """
        从字典创建任务实例
        
        Args:
            data: 包含任务数据的字典
            
        Returns:
            任务实例
        """
        # 处理枚举类型
        if 'send_status' in data and isinstance(data['send_status'], str):
            try:
                data['send_status'] = SendStatus(data['send_status'])
            except ValueError:
                data['send_status'] = SendStatus.PENDING
        
        if 'open_status' in data and isinstance(data['open_status'], str):
            try:
                data['open_status'] = OpenStatus(data['open_status'])
            except ValueError:
                data['open_status'] = OpenStatus.NOT_TRACKED
        
        # 处理日期时间
        for field_name in ['created_at', 'sent_at', 'opened_at']:
            if field_name in data and data[field_name] and isinstance(data[field_name], str):
                data[field_name] = datetime.fromisoformat(data[field_name])
        
        # 处理关联对象
        if 'recipient' in data and isinstance(data['recipient'], dict):
            data['recipient'] = Recipient.from_dict(data['recipient'])
        
        if 'template' in data and isinstance(data['template'], dict):
            data['template'] = EmailTemplate.from_dict(data['template'])
        
        if 'attachments' in data and isinstance(data['attachments'], list):
            data['attachments'] = [Attachment.from_dict(a) for a in data['attachments']]
        
        # 移除不在数据类字段中的键
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered_data = {k: v for k, v in data.items() if k in valid_fields}
        
        return cls(**filtered_data)
    
    def can_retry(self) -> bool:
        """
        检查是否可以重试
        
        Returns:
            True如果可以重试，否则False
        """
        return self.retry_count < self.max_retries
    
    def mark_sent(self) -> None:
        """
        标记为已发送
        """
        self.send_status = SendStatus.SUCCESS
        self.sent_at = datetime.now()
        self.error_message = ""
    
    def mark_failed(self, error: str = "") -> None:
        """
        标记为发送失败
        
        Args:
            error: 错误消息
        """
        self.send_status = SendStatus.FAILED
        self.error_message = error
    
    def mark_retrying(self) -> None:
        """
        标记为重试中
        """
        self.send_status = SendStatus.RETRYING
        self.retry_count += 1


@dataclass
class SendBatch:
    """
    发送批次数据类
    用于将多个邮件任务分组管理
    """
    name: str = ""
    description: str = ""
    tasks: List[EmailTask] = field(default_factory=list)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    total_count: int = 0
    success_count: int = 0
    failed_count: int = 0
    pending_count: int = 0
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        """
        转换为字典格式
        
        Returns:
            包含所有字段的字典
        """
        data = {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'tasks': [t.to_dict() for t in self.tasks],
            'total_count': self.total_count,
            'success_count': self.success_count,
            'failed_count': self.failed_count,
            'pending_count': self.pending_count,
            'created_at': self.created_at.isoformat(),
            'start_time': self.start_time.isoformat() if self.start_time else None,
            'end_time': self.end_time.isoformat() if self.end_time else None
        }
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SendBatch':
        """
        从字典创建批次实例
        
        Args:
            data: 包含批次数据的字典
            
        Returns:
            批次实例
        """
        # 处理日期时间
        for field_name in ['created_at', 'start_time', 'end_time']:
            if field_name in data and data[field_name] and isinstance(data[field_name], str):
                data[field_name] = datetime.fromisoformat(data[field_name])
        
        # 处理任务列表
        if 'tasks' in data and isinstance(data['tasks'], list):
            data['tasks'] = [EmailTask.from_dict(t) for t in data['tasks']]
        
        # 移除不在数据类字段中的键
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered_data = {k: v for k, v in data.items() if k in valid_fields}
        
        return cls(**filtered_data)
    
    def update_counts(self) -> None:
        """
        更新统计计数
        """
        self.total_count = len(self.tasks)
        self.success_count = sum(1 for t in self.tasks if t.send_status == SendStatus.SUCCESS)
        self.failed_count = sum(1 for t in self.tasks if t.send_status == SendStatus.FAILED)
        self.pending_count = sum(
            1 for t in self.tasks 
            if t.send_status in (SendStatus.PENDING, SendStatus.SENDING, SendStatus.RETRYING)
        )
    
    def get_progress(self) -> float:
        """
        获取发送进度百分比
        
        Returns:
            进度百分比（0-100）
        """
        if self.total_count == 0:
            return 0.0
        
        completed = self.success_count + self.failed_count
        return (completed / self.total_count) * 100
    
    def get_open_rate(self) -> float:
        """
        获取打开率百分比
        
        Returns:
            打开率百分比（0-100）
        """
        if self.success_count == 0:
            return 0.0
        
        opened = sum(
            1 for t in self.tasks 
            if t.send_status == SendStatus.SUCCESS and t.open_status == OpenStatus.OPENED
        )
        return (opened / self.success_count) * 100


@dataclass
class LogEntry:
    """
    日志条目数据类
    """
    level: str
    message: str
    module: str = ""
    function: str = ""
    task_id: str = ""
    tracking_id: str = ""
    email: str = ""
    extra_data: Dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.now)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    
    def to_dict(self) -> Dict[str, Any]:
        """
        转换为字典格式
        
        Returns:
            包含所有字段的字典
        """
        data = asdict(self)
        data['timestamp'] = self.timestamp.isoformat()
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'LogEntry':
        """
        从字典创建日志实例
        
        Args:
            data: 包含日志数据的字典
            
        Returns:
            日志实例
        """
        if 'timestamp' in data and isinstance(data['timestamp'], str):
            data['timestamp'] = datetime.fromisoformat(data['timestamp'])
        
        # 移除不在数据类字段中的键
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered_data = {k: v for k, v in data.items() if k in valid_fields}
        
        return cls(**filtered_data)


if __name__ == "__main__":
    # 测试数据模型
    print("=== 测试收件人数据类 ===")
    recipient = Recipient(
        email="test@example.com",
        name="张三",
        company="示例公司",
        position="技术总监",
        custom_fields={"VIP": True, "source": "website"}
    )
    print(f"收件人: {recipient.name} <{recipient.email}>")
    print(f"有效: {recipient.is_valid()}")
    print(f"JSON: {json.dumps(recipient.to_dict(), ensure_ascii=False, indent=2)}")
    
    print("\n=== 测试邮件模板数据类 ===")
    template = EmailTemplate(
        name="欢迎邮件",
        subject="欢迎加入我们的平台",
        html_content="<html><body><h1>欢迎 {{name}}!</h1></body></html>",
        variables=["name", "company"],
        enable_tracking=True
    )
    print(f"模板名称: {template.name}")
    print(f"主题: {template.subject}")
    print(f"变量: {template.variables}")
    print(f"有效: {template.is_valid()}")
    
    print("\n=== 测试邮件任务数据类 ===")
    task = EmailTask(
        recipient=recipient,
        template=template,
        max_retries=3
    )
    print(f"任务ID: {task.id}")
    print(f"追踪ID: {task.tracking_id}")
    print(f"发送状态: {task.send_status.value}")
    print(f"打开状态: {task.open_status.value}")
    
    # 测试状态变更
    task.mark_retrying()
    print(f"重试后状态: {task.send_status.value}, 重试次数: {task.retry_count}")
    
    task.mark_sent()
    print(f"发送成功: {task.send_status.value}, 发送时间: {task.sent_at}")
    
    print("\n=== 测试发送批次数据类 ===")
    batch = SendBatch(
        name="测试批次",
        description="测试批量发送功能",
        tasks=[task]
    )
    batch.update_counts()
    print(f"批次名称: {batch.name}")
    print(f"总数量: {batch.total_count}")
    print(f"成功数量: {batch.success_count}")
    print(f"进度: {batch.get_progress():.1f}%")
    print(f"打开率: {batch.get_open_rate():.1f}%")
