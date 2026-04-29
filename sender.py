#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能邮件批量发送与监控系统 - 邮件发送核心模块
负责SMTP连接管理、邮件构建、发送和自动重发机制
"""

import smtplib
import time
import mimetypes
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email.mime.image import MIMEImage
from email import encoders
from email.header import Header
from email.utils import formataddr, parseaddr
from typing import Dict, Any, List, Optional, Callable
from pathlib import Path
from datetime import datetime
from threading import Lock
import queue
import threading

from models import (
    EmailTask, Recipient, EmailTemplate, Attachment,
    SendStatus, SendBatch
)
from config import EmailConfig, get_email_config
from template import get_template_manager


class SMTPConnection:
    """
    SMTP连接封装类
    管理单个SMTP连接的生命周期
    """
    
    def __init__(self, config: EmailConfig):
        """
        初始化SMTP连接
        
        Args:
            config: 邮件服务器配置
        """
        self.config = config
        self.connection: Optional[smtplib.SMTP] = None
        self._connected = False
        self._lock = Lock()
    
    def connect(self) -> bool:
        """
        建立SMTP连接并登录
        
        Returns:
            True如果连接成功
        """
        with self._lock:
            if self._connected and self.connection:
                try:
                    self.connection.noop()
                    return True
                except Exception:
                    self._connected = False
            
            try:
                if self.config.smtp_ssl:
                    self.connection = smtplib.SMTP_SSL(
                        host=self.config.smtp_server,
                        port=self.config.smtp_port,
                        timeout=self.config.timeout
                    )
                else:
                    self.connection = smtplib.SMTP(
                        host=self.config.smtp_server,
                        port=self.config.smtp_port,
                        timeout=self.config.timeout
                    )
                
                if self.config.smtp_tls and not self.config.smtp_ssl:
                    self.connection.ehlo()
                    self.connection.starttls()
                    self.connection.ehlo()
                
                self.connection.login(
                    self.config.email_address,
                    self.config.email_password
                )
                
                self._connected = True
                return True
                
            except smtplib.SMTPAuthenticationError:
                self._connected = False
                raise Exception("SMTP认证失败，请检查邮箱和密码")
            except smtplib.SMTPConnectError:
                self._connected = False
                raise Exception("无法连接到SMTP服务器")
            except Exception as e:
                self._connected = False
                raise Exception(f"连接失败: {str(e)}")
    
    def disconnect(self) -> None:
        """
        断开SMTP连接
        """
        with self._lock:
            if self.connection:
                try:
                    self.connection.quit()
                except Exception:
                    pass
                self.connection = None
            self._connected = False
    
    def sendmail(self, from_addr: str, to_addrs: List[str], msg: str) -> Dict[str, Any]:
        """
        发送邮件
        
        Args:
            from_addr: 发件人地址
            to_addrs: 收件人地址列表
            msg: 邮件原始内容
            
        Returns:
            发送结果字典
        """
        if not self._connected or not self.connection:
            self.connect()
        
        try:
            with self._lock:
                self.connection.sendmail(from_addr, to_addrs, msg)
            return {'success': True, 'error': None}
        except smtplib.SMTPRecipientsRefused as e:
            return {'success': False, 'error': f"收件人被拒绝: {e.recipients}"}
        except smtplib.SMTPHeloError:
            self._connected = False
            return {'success': False, 'error': "SMTP握手失败"}
        except smtplib.SMTPSenderRefused:
            return {'success': False, 'error': "发件人被拒绝"}
        except smtplib.SMTPDataError as e:
            return {'success': False, 'error': f"数据发送错误: {e}"}
        except Exception as e:
            self._connected = False
            return {'success': False, 'error': str(e)}
    
    def __enter__(self):
        self.connect()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.disconnect()


class EmailBuilder:
    """
    邮件构建器类
    负责构建MIME格式的邮件消息
    """
    
    def __init__(self, config: EmailConfig):
        """
        初始化邮件构建器
        
        Args:
            config: 邮件配置
        """
        self.config = config
    
    def _format_address(self, name: str, email: str) -> str:
        """
        格式化邮件地址（处理中文编码）
        
        Args:
            name: 显示名称
            email: 邮箱地址
            
        Returns:
            格式化后的地址字符串
        """
        if name:
            return formataddr((Header(name, 'utf-8').encode(), email))
        return email
    
    def build_message(self, task: EmailTask,
                      rendered_subject: str,
                      rendered_html: str = "",
                      rendered_plain: str = "",
                      tracking_pixel_url: str = None) -> MIMEMultipart:
        """
        构建完整的邮件消息
        
        Args:
            task: 邮件任务
            rendered_subject: 渲染后的主题
            rendered_html: 渲染后的HTML内容
            rendered_plain: 渲染后的纯文本内容
            tracking_pixel_url: 追踪像素URL
            
        Returns:
            MIMEMultipart消息对象
        """
        recipient = task.recipient
        template = task.template
        
        # 创建多部分消息
        msg = MIMEMultipart('related')
        
        # 设置基本头信息
        msg['From'] = self._format_address(
            self.config.sender_name or self.config.email_address,
            self.config.email_address
        )
        
        msg['To'] = self._format_address(recipient.name, recipient.email)
        
        msg['Subject'] = Header(rendered_subject, 'utf-8')
        
        # 设置回复地址
        if self.config.reply_to:
            msg['Reply-To'] = self.config.reply_to
        
        # 添加Message-ID用于追踪
        msg['Message-ID'] = f"<{task.tracking_id}@{self.config.email_address.split('@')[1]}>"
        
        # 创建替代部分（HTML和纯文本）
        alt_part = MIMEMultipart('alternative')
        
        # 添加纯文本版本
        if rendered_plain:
            plain_part = MIMEText(rendered_plain, 'plain', 'utf-8')
            alt_part.attach(plain_part)
        
        # 添加HTML版本
        if rendered_html:
            html_part = MIMEText(rendered_html, 'html', 'utf-8')
            alt_part.attach(html_part)
        
        msg.attach(alt_part)
        
        # 添加附件
        if task.attachments:
            for attachment in task.attachments:
                self._add_attachment(msg, attachment)
        
        # 也添加模板中定义的附件
        if template.attachments:
            for attachment_path in template.attachments:
                if attachment_path:
                    attachment = Attachment(
                        filename=Path(attachment_path).name,
                        filepath=attachment_path
                    )
                    self._add_attachment(msg, attachment)
        
        return msg
    
    def _add_attachment(self, msg: MIMEMultipart, attachment: Attachment) -> None:
        """
        添加附件到邮件消息
        
        Args:
            msg: MIME消息对象
            attachment: 附件对象
        """
        filepath = Path(attachment.filepath)
        if not filepath.exists():
            return
        
        # 猜测MIME类型
        content_type, encoding = mimetypes.guess_type(str(filepath))
        if content_type is None:
            content_type = 'application/octet-stream'
        
        main_type, sub_type = content_type.split('/', 1)
        
        try:
            with open(filepath, 'rb') as f:
                file_data = f.read()
            
            if main_type == 'text':
                # 文本文件
                part = MIMEText(file_data.decode('utf-8', errors='ignore'), sub_type, 'utf-8')
            elif main_type == 'image':
                # 图片文件
                part = MIMEImage(file_data, sub_type)
            else:
                # 其他类型文件
                part = MIMEBase(main_type, sub_type)
                part.set_payload(file_data)
                encoders.encode_base64(part)
            
            # 设置文件名
            filename = attachment.filename or filepath.name
            part.add_header(
                'Content-Disposition',
                'attachment',
                filename=('utf-8', '', filename)
            )
            
            msg.attach(part)
            
        except Exception as e:
            print(f"添加附件失败 {filepath}: {e}")


class EmailSender:
    """
    邮件发送器类
    负责邮件的发送、重试和状态管理
    """
    
    def __init__(self, config: EmailConfig = None):
        """
        初始化邮件发送器
        
        Args:
            config: 邮件配置（默认使用全局配置）
        """
        self.config = config or get_email_config()
        self.connection = SMTPConnection(self.config)
        self.builder = EmailBuilder(self.config)
        self.template_manager = get_template_manager()
    
    def _get_tracking_url(self, tracking_id: str) -> Optional[str]:
        """
        构建追踪像素URL
        
        Args:
            tracking_id: 追踪ID
            
        Returns:
            追踪URL，如果不启用追踪则返回None
        """
        from config import get_system_config
        sys_config = get_system_config()
        
        if not sys_config.enable_open_tracking:
            return None
        
        # 这里返回一个占位URL，实际部署时需要配置公网域名
        # 例如：http://your-domain.com/track/{tracking_id}
        # 或者本地测试：http://localhost:8080/track/{tracking_id}
        return f"http://localhost:{sys_config.tracking_server_port}/track/{tracking_id}"
    
    def send_task(self, task: EmailTask) -> EmailTask:
        """
        发送单个邮件任务
        
        Args:
            task: 邮件任务
            
        Returns:
            更新后的任务对象
        """
        # 更新状态为发送中
        task.send_status = SendStatus.SENDING
        
        try:
            # 获取追踪URL
            tracking_url = self._get_tracking_url(task.tracking_id)
            
            # 渲染模板
            rendered = self.template_manager.render_template(
                template=task.template,
                recipient=task.recipient,
                custom_variables=task.custom_variables,
                tracking_pixel_url=tracking_url
            )
            
            # 构建邮件
            msg = self.builder.build_message(
                task=task,
                rendered_subject=rendered['subject'],
                rendered_html=rendered['html_content'],
                rendered_plain=rendered['plain_content'],
                tracking_pixel_url=tracking_url
            )
            
            # 确保连接
            self.connection.connect()
            
            # 发送邮件
            result = self.connection.sendmail(
                from_addr=self.config.email_address,
                to_addrs=[task.recipient.email],
                msg=msg.as_string()
            )
            
            if result['success']:
                task.mark_sent()
            else:
                task.mark_failed(result['error'])
                
        except Exception as e:
            task.mark_failed(str(e))
        
        return task
    
    def send_task_with_retry(self, task: EmailTask) -> EmailTask:
        """
        发送邮件任务，带有自动重试机制
        
        Args:
            task: 邮件任务
            
        Returns:
            更新后的任务对象
        """
        max_retries = task.max_retries or self.config.max_retries
        
        while True:
            task = self.send_task(task)
            
            if task.send_status == SendStatus.SUCCESS:
                return task
            
            if not task.can_retry() or task.retry_count >= max_retries:
                return task
            
            # 标记为重试中并等待
            task.mark_retrying()
            time.sleep(self.config.retry_delay)
    
    def test_connection(self) -> Dict[str, Any]:
        """
        测试SMTP连接
        
        Returns:
            测试结果字典
        """
        try:
            self.connection.connect()
            self.connection.disconnect()
            return {
                'success': True,
                'message': f"成功连接到 {self.config.smtp_server}:{self.config.smtp_port}"
            }
        except Exception as e:
            return {
                'success': False,
                'message': f"连接失败: {str(e)}"
            }


class BatchEmailSender:
    """
    批量邮件发送器类
    支持批量发送、进度监控、并发控制
    """
    
    def __init__(self, config: EmailConfig = None,
                 send_interval: float = 1.0,
                 batch_size: int = 50,
                 batch_delay: float = 5.0):
        """
        初始化批量发送器
        
        Args:
            config: 邮件配置
            send_interval: 邮件发送间隔（秒）
            batch_size: 每批发送数量
            batch_delay: 批处理间隔（秒）
        """
        self.config = config or get_email_config()
        self.send_interval = send_interval
        self.batch_size = batch_size
        self.batch_delay = batch_delay
        
        # 回调函数
        self.on_task_start: Optional[Callable] = None
        self.on_task_complete: Optional[Callable] = None
        self.on_batch_complete: Optional[Callable] = None
        self.on_progress: Optional[Callable] = None
        
        # 运行状态
        self._is_running = False
        self._should_stop = False
        self._lock = Lock()
    
    def send_batch(self, batch: SendBatch) -> SendBatch:
        """
        发送整个批次
        
        Args:
            batch: 发送批次
            
        Returns:
            更新后的批次
        """
        self._is_running = True
        self._should_stop = False
        
        tasks = batch.tasks
        total_tasks = len(tasks)
        
        batch.start_time = datetime.now()
        
        for index, task in enumerate(tasks):
            if self._should_stop:
                break
            
            # 触发任务开始回调
            if self.on_task_start:
                self.on_task_start(task, index, total_tasks)
            
            # 发送邮件
            sender = EmailSender(self.config)
            task = sender.send_task_with_retry(task)
            
            # 更新批次统计
            batch.update_counts()
            
            # 触发任务完成回调
            if self.on_task_complete:
                self.on_task_complete(task, index, total_tasks)
            
            # 触发进度回调
            if self.on_progress:
                progress = (index + 1) / total_tasks * 100
                self.on_progress(progress, batch)
            
            # 发送间隔（除了最后一个）
            if index < total_tasks - 1 and not self._should_stop:
                # 检查是否需要批处理延迟
                if (index + 1) % self.batch_size == 0:
                    if self.on_batch_complete:
                        self.on_batch_complete((index + 1) // self.batch_size, batch)
                    time.sleep(self.batch_delay)
                else:
                    time.sleep(self.send_interval)
        
        batch.end_time = datetime.now()
        batch.update_counts()
        self._is_running = False
        
        return batch
    
    def send_batch_async(self, batch: SendBatch,
                         callback: Callable = None) -> threading.Thread:
        """
        异步发送批次（在新线程中运行）
        
        Args:
            batch: 发送批次
            callback: 完成回调函数
            
        Returns:
            线程对象
        """
        def run():
            try:
                result = self.send_batch(batch)
                if callback:
                    callback(result)
            except Exception as e:
                if callback:
                    callback(None, e)
        
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        return thread
    
    def stop(self) -> None:
        """
        停止发送
        """
        with self._lock:
            self._should_stop = True
    
    def is_running(self) -> bool:
        """
        检查是否正在发送
        
        Returns:
            True如果正在发送
        """
        return self._is_running


# 便捷函数
def create_email_task(recipient: Recipient,
                      template: EmailTemplate,
                      attachments: List[Attachment] = None,
                      custom_variables: Dict[str, Any] = None,
                      max_retries: int = 3) -> EmailTask:
    """
    便捷函数：创建邮件任务
    
    Args:
        recipient: 收件人
        template: 邮件模板
        attachments: 附件列表
        custom_variables: 自定义变量
        max_retries: 最大重试次数
        
    Returns:
        邮件任务对象
    """
    return EmailTask(
        recipient=recipient,
        template=template,
        attachments=attachments or [],
        custom_variables=custom_variables or {},
        max_retries=max_retries
    )


def create_send_batch(tasks: List[EmailTask],
                      name: str = "",
                      description: str = "") -> SendBatch:
    """
    便捷函数：创建发送批次
    
    Args:
        tasks: 邮件任务列表
        name: 批次名称
        description: 批次描述
        
    Returns:
        发送批次对象
    """
    batch = SendBatch(
        name=name,
        description=description,
        tasks=tasks
    )
    batch.update_counts()
    return batch


if __name__ == "__main__":
    # 测试代码
    print("=== 测试邮件发送模块 ===")
    
    # 测试连接（需要配置有效的SMTP信息）
    from config import get_config_manager
    config_manager = get_config_manager()
    
    if config_manager.is_email_config_valid():
        print("\n测试SMTP连接...")
        sender = EmailSender()
        result = sender.test_connection()
        print(f"连接测试: {'成功' if result['success'] else '失败'}")
        print(f"消息: {result['message']}")
    else:
        print("\n提示：请先配置有效的SMTP服务器信息")
        print("配置验证结果：")
        validation = config_manager.validate_email_config()
        for key, valid in validation.items():
            status = "✓" if valid else "✗"
            print(f"  {status} {key}")
    
    # 测试任务创建
    print("\n=== 测试任务创建 ===")
    
    recipient = Recipient(
        email="test@example.com",
        name="测试用户",
        company="示例公司"
    )
    
    template = EmailTemplate(
        name="测试模板",
        subject="欢迎 {{name}} 加入 {{company}}",
        html_content="<h1>欢迎 {{name}}！</h1><p>您的邮箱是 {{email}}</p>",
        variables=["name", "company", "email"]
    )
    
    task = create_email_task(
        recipient=recipient,
        template=template,
        custom_variables={'extra_info': '测试数据'}
    )
    
    print(f"任务ID: {task.id}")
    print(f"追踪ID: {task.tracking_id}")
    print(f"初始状态: {task.send_status.value}")
    print(f"最大重试: {task.max_retries}")
    
    # 测试批次创建
    print("\n=== 测试批次创建 ===")
    
    tasks = [task]
    for i in range(3):
        r = Recipient(email=f"user{i}@example.com", name=f"用户{i}")
        t = create_email_task(r, template)
        tasks.append(t)
    
    batch = create_send_batch(
        tasks=tasks,
        name="测试批次",
        description="这是一个测试批次"
    )
    
    print(f"批次名称: {batch.name}")
    print(f"总任务数: {batch.total_count}")
    print(f"进度: {batch.get_progress():.1f}%")
    
    # 定义回调函数示例
    def on_progress(progress, batch):
        print(f"  进度: {progress:.1f}% ({batch.success_count}成功, {batch.failed_count}失败)")
    
    def on_task_start(task, index, total):
        print(f"  开始发送 [{index+1}/{total}]: {task.recipient.email}")
    
    def on_task_complete(task, index, total):
        status = "✓" if task.send_status == SendStatus.SUCCESS else "✗"
        print(f"  完成发送 [{index+1}/{total}]: {status} {task.recipient.email}")
    
    print("\n批量发送器已准备就绪，可以设置回调函数：")
    print("  - on_task_start: 任务开始时调用")
    print("  - on_task_complete: 任务完成时调用")
    print("  - on_progress: 进度更新时调用")
    print("  - on_batch_complete: 每批完成时调用")
