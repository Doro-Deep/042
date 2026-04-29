#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能邮件批量发送与监控系统 - 监控和日志模块
负责日志记录、发送进度监控、打开率追踪和统计分析
"""

import json
import logging
import threading
import time
from datetime import datetime
from typing import Dict, Any, List, Optional, Callable
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

from models import SendBatch, EmailTask, LogEntry, SendStatus, OpenStatus
from config import get_system_config, SystemConfig


class Logger:
    """
    系统日志记录器类
    提供结构化日志记录功能
    """
    
    LOG_LEVELS = {
        'DEBUG': logging.DEBUG,
        'INFO': logging.INFO,
        'WARNING': logging.WARNING,
        'ERROR': logging.ERROR,
        'CRITICAL': logging.CRITICAL
    }
    
    def __init__(self, log_file: str = "./logs/email_system.log",
                 level: str = "INFO",
                 send_logs_file: str = "./logs/send_logs.json"):
        """
        初始化日志记录器
        
        Args:
            log_file: 日志文件路径
            level: 日志级别
            send_logs_file: 发送记录JSON文件路径
        """
        self.log_file = Path(log_file)
        self.send_logs_file = Path(send_logs_file)
        self.level = level.upper()
        
        # 确保目录存在
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        self.send_logs_file.parent.mkdir(parents=True, exist_ok=True)
        
        # 配置标准logging
        self._setup_logging()
        
        # 发送记录缓冲区
        self._send_logs_buffer: List[Dict[str, Any]] = []
        self._buffer_lock = threading.Lock()
    
    def _setup_logging(self) -> None:
        """
        设置Python标准logging
        """
        level = self.LOG_LEVELS.get(self.level, logging.INFO)
        
        # 创建logger
        self.logger = logging.getLogger('email_system')
        self.logger.setLevel(level)
        self.logger.handlers = []  # 清空现有处理器
        
        # 避免重复添加处理器
        if self.logger.handlers:
            return
        
        # 格式
        formatter = logging.Formatter(
            '%(asctime)s - %(levelname)s - %(module)s - %(funcName)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        
        # 文件处理器
        file_handler = logging.FileHandler(
            self.log_file,
            mode='a',
            encoding='utf-8'
        )
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        
        # 控制台处理器
        console_handler = logging.StreamHandler()
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        
        self.logger.addHandler(file_handler)
        self.logger.addHandler(console_handler)
    
    def debug(self, message: str, module: str = "", function: str = "", **kwargs) -> None:
        """
        记录DEBUG级别日志
        
        Args:
            message: 日志消息
            module: 模块名
            function: 函数名
            **kwargs: 额外数据
        """
        extra = {'module': module, 'function': function}
        self.logger.debug(message, extra=extra)
        self._log_to_entry('DEBUG', message, module, function, **kwargs)
    
    def info(self, message: str, module: str = "", function: str = "", **kwargs) -> None:
        """
        记录INFO级别日志
        """
        self.logger.info(message)
        self._log_to_entry('INFO', message, module, function, **kwargs)
    
    def warning(self, message: str, module: str = "", function: str = "", **kwargs) -> None:
        """
        记录WARNING级别日志
        """
        self.logger.warning(message)
        self._log_to_entry('WARNING', message, module, function, **kwargs)
    
    def error(self, message: str, module: str = "", function: str = "", **kwargs) -> None:
        """
        记录ERROR级别日志
        """
        self.logger.error(message)
        self._log_to_entry('ERROR', message, module, function, **kwargs)
    
    def critical(self, message: str, module: str = "", function: str = "", **kwargs) -> None:
        """
        记录CRITICAL级别日志
        """
        self.logger.critical(message)
        self._log_to_entry('CRITICAL', message, module, function, **kwargs)
    
    def _log_to_entry(self, level: str, message: str, module: str,
                      function: str, **kwargs) -> None:
        """
        转换为结构化日志条目（但不立即保存，用于高性能场景）
        
        Args:
            level: 日志级别
            message: 消息
            module: 模块
            function: 函数
            **kwargs: 额外数据
        """
        entry = LogEntry(
            level=level,
            message=message,
            module=module,
            function=function,
            task_id=kwargs.get('task_id', ''),
            tracking_id=kwargs.get('tracking_id', ''),
            email=kwargs.get('email', ''),
            extra_data={k: v for k, v in kwargs.items() 
                       if k not in ['task_id', 'tracking_id', 'email']}
        )
        # 这里可以选择保存到数据库或文件
        # 目前主要使用标准logging
    
    def log_send_task(self, task: EmailTask) -> None:
        """
        记录发送任务（用于后续分析）
        
        Args:
            task: 邮件任务
        """
        log_data = {
            'id': task.id,
            'tracking_id': task.tracking_id,
            'email': task.recipient.email,
            'name': task.recipient.name,
            'template_id': task.template.id,
            'template_name': task.template.name,
            'send_status': task.send_status.value,
            'open_status': task.open_status.value,
            'retry_count': task.retry_count,
            'error_message': task.error_message,
            'created_at': task.created_at.isoformat(),
            'sent_at': task.sent_at.isoformat() if task.sent_at else None,
            'opened_at': task.opened_at.isoformat() if task.opened_at else None
        }
        
        with self._buffer_lock:
            self._send_logs_buffer.append(log_data)
    
    def flush_send_logs(self) -> bool:
        """
        将缓冲区的发送日志写入文件
        
        Returns:
            True如果成功
        """
        with self._buffer_lock:
            if not self._send_logs_buffer:
                return True
            
            try:
                # 读取现有日志
                existing_logs = []
                if self.send_logs_file.exists():
                    try:
                        with open(self.send_logs_file, 'r', encoding='utf-8') as f:
                            existing_logs = json.load(f)
                    except json.JSONDecodeError:
                        existing_logs = []
                
                # 合并并写入
                all_logs = existing_logs + self._send_logs_buffer
                
                with open(self.send_logs_file, 'w', encoding='utf-8') as f:
                    json.dump(all_logs, f, ensure_ascii=False, indent=2)
                
                self._send_logs_buffer = []
                return True
                
            except Exception as e:
                self.error(f"刷新发送日志失败: {e}")
                return False


class ProgressMonitor:
    """
    进度监控器类
    实时监控发送进度，支持回调通知
    """
    
    def __init__(self):
        """
        初始化进度监控器
        """
        self._current_batch: Optional[SendBatch] = None
        self._progress: float = 0.0
        self._start_time: Optional[datetime] = None
        self._end_time: Optional[datetime] = None
        self._is_running: bool = False
        
        # 回调函数列表
        self._progress_callbacks: List[Callable] = []
        self._status_callbacks: List[Callable] = []
        self._complete_callbacks: List[Callable] = []
        
        # 锁
        self._lock = threading.Lock()
    
    def start_monitoring(self, batch: SendBatch) -> None:
        """
        开始监控批次
        
        Args:
            batch: 发送批次
        """
        with self._lock:
            self._current_batch = batch
            self._progress = 0.0
            self._start_time = datetime.now()
            self._end_time = None
            self._is_running = True
        
        self._notify_status_change("started", batch)
    
    def update_progress(self, progress: float, batch: SendBatch) -> None:
        """
        更新进度
        
        Args:
            progress: 进度百分比（0-100）
            batch: 发送批次
        """
        with self._lock:
            self._progress = progress
            self._current_batch = batch
        
        self._notify_progress(progress, batch)
    
    def complete_monitoring(self, batch: SendBatch) -> None:
        """
        完成监控
        
        Args:
            batch: 发送批次
        """
        with self._lock:
            self._progress = 100.0
            self._end_time = datetime.now()
            self._is_running = False
        
        self._notify_status_change("completed", batch)
        self._notify_complete(batch)
    
    def cancel_monitoring(self) -> None:
        """
        取消监控
        """
        with self._lock:
            self._is_running = False
        
        if self._current_batch:
            self._notify_status_change("cancelled", self._current_batch)
    
    def add_progress_callback(self, callback: Callable) -> None:
        """
        添加进度回调
        
        Args:
            callback: 回调函数，参数：(progress: float, batch: SendBatch)
        """
        self._progress_callbacks.append(callback)
    
    def add_status_callback(self, callback: Callable) -> None:
        """
        添加状态回调
        
        Args:
            callback: 回调函数，参数：(status: str, batch: SendBatch)
                     status: "started", "completed", "cancelled"
        """
        self._status_callbacks.append(callback)
    
    def add_complete_callback(self, callback: Callable) -> None:
        """
        添加完成回调
        
        Args:
            callback: 回调函数，参数：(batch: SendBatch)
        """
        self._complete_callbacks.append(callback)
    
    def _notify_progress(self, progress: float, batch: SendBatch) -> None:
        """
        通知进度更新
        """
        for callback in self._progress_callbacks:
            try:
                callback(progress, batch)
            except Exception as e:
                print(f"进度回调执行失败: {e}")
    
    def _notify_status_change(self, status: str, batch: SendBatch) -> None:
        """
        通知状态变更
        """
        for callback in self._status_callbacks:
            try:
                callback(status, batch)
            except Exception as e:
                print(f"状态回调执行失败: {e}")
    
    def _notify_complete(self, batch: SendBatch) -> None:
        """
        通知完成
        """
        for callback in self._complete_callbacks:
            try:
                callback(batch)
            except Exception as e:
                print(f"完成回调执行失败: {e}")
    
    def get_status(self) -> Dict[str, Any]:
        """
        获取当前状态
        
        Returns:
            状态字典
        """
        with self._lock:
            status = {
                'is_running': self._is_running,
                'progress': self._progress,
                'start_time': self._start_time.isoformat() if self._start_time else None,
                'end_time': self._end_time.isoformat() if self._end_time else None
            }
            
            if self._current_batch:
                status.update({
                    'batch_name': self._current_batch.name,
                    'batch_id': self._current_batch.id,
                    'total': self._current_batch.total_count,
                    'success': self._current_batch.success_count,
                    'failed': self._current_batch.failed_count,
                    'pending': self._current_batch.pending_count,
                    'open_rate': self._current_batch.get_open_rate()
                })
            
            # 计算耗时和预计剩余时间
            if self._start_time and self._is_running and self._progress > 0:
                elapsed = (datetime.now() - self._start_time).total_seconds()
                status['elapsed_seconds'] = elapsed
                
                if self._progress > 0:
                    estimated_total = elapsed / (self._progress / 100)
                    status['estimated_remaining_seconds'] = estimated_total - elapsed
            
            return status


class TrackingRequestHandler(BaseHTTPRequestHandler):
    """
    打开率追踪HTTP请求处理器
    """
    
    # 类级别的存储，用于持久化追踪数据
    tracking_data: Dict[str, Dict[str, Any]] = {}
    tracking_lock = threading.Lock()
    
    def do_GET(self):
        """
        处理GET请求
        """
        parsed = urlparse(self.path)
        path = parsed.path
        
        # 处理追踪请求：/track/{tracking_id}
        if path.startswith('/track/'):
            tracking_id = path[len('/track/'):]
            self._handle_tracking(tracking_id)
            return
        
        # 健康检查
        if path == '/health' or path == '/':
            self._send_json_response({
                'status': 'ok',
                'tracking_server': 'running',
                'tracked_count': len(self.tracking_data)
            })
            return
        
        # 统计信息
        if path == '/stats':
            self._send_json_response({
                'total_tracked': len(self.tracking_data),
                'opened_count': sum(1 for v in self.tracking_data.values() if v.get('opened')),
                'tracking_data': self.tracking_data
            })
            return
        
        # 404
        self._send_error(404, "Not Found")
    
    def _handle_tracking(self, tracking_id: str):
        """
        处理追踪请求
        
        Args:
            tracking_id: 追踪ID
        """
        # 记录访问
        with self.tracking_lock:
            if tracking_id not in self.tracking_data:
                self.tracking_data[tracking_id] = {
                    'tracking_id': tracking_id,
                    'opened': False,
                    'first_opened_at': None,
                    'open_count': 0,
                    'ip_addresses': [],
                    'user_agents': []
                }
            
            data = self.tracking_data[tracking_id]
            data['opened'] = True
            data['open_count'] += 1
            
            if not data['first_opened_at']:
                data['first_opened_at'] = datetime.now().isoformat()
            
            # 记录客户端信息
            client_ip = self.client_address[0]
            if client_ip not in data['ip_addresses']:
                data['ip_addresses'].append(client_ip)
            
            user_agent = self.headers.get('User-Agent', '')
            if user_agent and user_agent not in data['user_agents']:
                data['user_agents'].append(user_agent)
        
        # 返回透明的1x1像素GIF
        self._send_tracking_pixel()
    
    def _send_tracking_pixel(self):
        """
        发送透明追踪像素
        """
        # 1x1透明GIF的二进制数据
        pixel = (
            b'GIF89a\x01\x00\x01\x00\x80\x00\x00\xff\xff\xff'
            b'\x00\x00\x00!\xf9\x04\x01\x00\x00\x00\x00,'
            b'\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02'
            b'D\x01\x00;'
        )
        
        self.send_response(200)
        self.send_header('Content-Type', 'image/gif')
        self.send_header('Content-Length', len(pixel))
        self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate')
        self.send_header('Pragma', 'no-cache')
        self.send_header('Expires', '0')
        self.end_headers()
        self.wfile.write(pixel)
    
    def _send_json_response(self, data: Dict[str, Any]):
        """
        发送JSON响应
        
        Args:
            data: 要发送的数据
        """
        json_data = json.dumps(data, ensure_ascii=False, indent=2).encode('utf-8')
        
        self.send_response(200)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', len(json_data))
        self.end_headers()
        self.wfile.write(json_data)
    
    def _send_error(self, code: int, message: str):
        """
        发送错误响应
        
        Args:
            code: HTTP状态码
            message: 错误消息
        """
        self.send_response(code)
        self.send_header('Content-Type', 'text/plain; charset=utf-8')
        self.end_headers()
        self.wfile.write(message.encode('utf-8'))
    
    def log_message(self, format, *args):
        """
        自定义日志（避免输出太多）
        """
        # 可以在这里控制日志输出
        pass


class OpenTrackingServer:
    """
    打开率追踪服务器类
    启动HTTP服务器来追踪邮件打开情况
    """
    
    def __init__(self, host: str = "0.0.0.0", port: int = 8080):
        """
        初始化追踪服务器
        
        Args:
            host: 监听地址
            port: 监听端口
        """
        self.host = host
        self.port = port
        self.server: Optional[HTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self._is_running = False
    
    def start(self) -> bool:
        """
        启动服务器
        
        Returns:
            True如果启动成功
        """
        if self._is_running:
            return True
        
        try:
            self.server = HTTPServer((self.host, self.port), TrackingRequestHandler)
            self._is_running = True
            
            # 在新线程中运行
            self._thread = threading.Thread(target=self._run_server, daemon=True)
            self._thread.start()
            
            print(f"打开率追踪服务器已启动: http://{self.host}:{self.port}")
            return True
            
        except Exception as e:
            print(f"启动追踪服务器失败: {e}")
            return False
    
    def _run_server(self):
        """
        服务器运行循环
        """
        if self.server:
            self.server.serve_forever()
    
    def stop(self) -> None:
        """
        停止服务器
        """
        self._is_running = False
        
        if self.server:
            self.server.shutdown()
            self.server = None
        
        if self._thread:
            self._thread.join(timeout=5)
            self._thread = None
        
        print("打开率追踪服务器已停止")
    
    def get_tracking_data(self, tracking_id: str = None) -> Dict[str, Any]:
        """
        获取追踪数据
        
        Args:
            tracking_id: 可选的追踪ID，如果不提供则返回所有数据
            
        Returns:
            追踪数据字典
        """
        with TrackingRequestHandler.tracking_lock:
            if tracking_id:
                return TrackingRequestHandler.tracking_data.get(tracking_id, {})
            return dict(TrackingRequestHandler.tracking_data)
    
    def is_opened(self, tracking_id: str) -> bool:
        """
        检查邮件是否被打开
        
        Args:
            tracking_id: 追踪ID
            
        Returns:
            True如果已被打开
        """
        data = self.get_tracking_data(tracking_id)
        return data.get('opened', False)


class StatisticsAnalyzer:
    """
    统计分析器类
    提供发送统计和打开率分析功能
    """
    
    def __init__(self, send_logs_file: str = "./logs/send_logs.json"):
        """
        初始化统计分析器
        
        Args:
            send_logs_file: 发送日志文件路径
        """
        self.send_logs_file = Path(send_logs_file)
    
    def _load_logs(self) -> List[Dict[str, Any]]:
        """
        加载日志数据
        
        Returns:
            日志记录列表
        """
        if not self.send_logs_file.exists():
            return []
        
        try:
            with open(self.send_logs_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return []
    
    def get_overall_stats(self) -> Dict[str, Any]:
        """
        获取整体统计
        
        Returns:
            统计数据字典
        """
        logs = self._load_logs()
        
        if not logs:
            return {
                'total_emails': 0,
                'success_rate': 0,
                'open_rate': 0,
                'by_status': {},
                'by_template': {}
            }
        
        total = len(logs)
        success_count = sum(1 for l in logs if l.get('send_status') == '发送成功')
        opened_count = sum(1 for l in logs if l.get('open_status') == '已打开')
        
        # 按状态统计
        by_status = {}
        for log in logs:
            status = log.get('send_status', '未知')
            if status not in by_status:
                by_status[status] = 0
            by_status[status] += 1
        
        # 按模板统计
        by_template = {}
        for log in logs:
            template_name = log.get('template_name', '未命名模板')
            if template_name not in by_template:
                by_template[template_name] = {
                    'total': 0,
                    'success': 0,
                    'opened': 0
                }
            
            by_template[template_name]['total'] += 1
            if log.get('send_status') == '发送成功':
                by_template[template_name]['success'] += 1
            if log.get('open_status') == '已打开':
                by_template[template_name]['opened'] += 1
        
        # 计算成功率
        for template_name, stats in by_template.items():
            stats['success_rate'] = (stats['success'] / stats['total'] * 100) if stats['total'] > 0 else 0
            stats['open_rate'] = (stats['opened'] / stats['success'] * 100) if stats['success'] > 0 else 0
        
        return {
            'total_emails': total,
            'success_count': success_count,
            'failed_count': total - success_count,
            'success_rate': (success_count / total * 100) if total > 0 else 0,
            'opened_count': opened_count,
            'open_rate': (opened_count / success_count * 100) if success_count > 0 else 0,
            'by_status': by_status,
            'by_template': by_template
        }
    
    def get_batch_stats(self, batch: SendBatch) -> Dict[str, Any]:
        """
        获取单个批次的统计
        
        Args:
            batch: 发送批次
            
        Returns:
            统计数据字典
        """
        batch.update_counts()
        
        # 计算耗时
        elapsed_seconds = 0
        if batch.start_time and batch.end_time:
            elapsed_seconds = (batch.end_time - batch.start_time).total_seconds()
        elif batch.start_time:
            elapsed_seconds = (datetime.now() - batch.start_time).total_seconds()
        
        # 平均发送速度
        avg_speed = 0
        if elapsed_seconds > 0 and (batch.success_count + batch.failed_count) > 0:
            avg_speed = (batch.success_count + batch.failed_count) / elapsed_seconds
        
        return {
            'batch_id': batch.id,
            'batch_name': batch.name,
            'total': batch.total_count,
            'success': batch.success_count,
            'failed': batch.failed_count,
            'pending': batch.pending_count,
            'progress': batch.get_progress(),
            'open_rate': batch.get_open_rate(),
            'elapsed_seconds': elapsed_seconds,
            'average_speed_per_second': avg_speed,
            'start_time': batch.start_time.isoformat() if batch.start_time else None,
            'end_time': batch.end_time.isoformat() if batch.end_time else None
        }


# 全局实例
_logger: Optional[Logger] = None
_progress_monitor: Optional[ProgressMonitor] = None
_tracking_server: Optional[OpenTrackingServer] = None


def get_logger() -> Logger:
    """
    获取全局日志记录器（单例）
    
    Returns:
        日志记录器实例
    """
    global _logger
    if _logger is None:
        sys_config = get_system_config()
        _logger = Logger(
            log_file=sys_config.logs_file,
            level=sys_config.log_level,
            send_logs_file=sys_config.send_logs_file
        )
    return _logger


def get_progress_monitor() -> ProgressMonitor:
    """
    获取全局进度监控器（单例）
    
    Returns:
        进度监控器实例
    """
    global _progress_monitor
    if _progress_monitor is None:
        _progress_monitor = ProgressMonitor()
    return _progress_monitor


def get_tracking_server() -> OpenTrackingServer:
    """
    获取全局追踪服务器（单例）
    
    Returns:
        追踪服务器实例
    """
    global _tracking_server
    if _tracking_server is None:
        sys_config = get_system_config()
        _tracking_server = OpenTrackingServer(
            host=sys_config.tracking_server_host,
            port=sys_config.tracking_server_port
        )
    return _tracking_server


if __name__ == "__main__":
    # 测试代码
    print("=== 测试日志模块 ===")
    logger = Logger("./logs/test.log", level="DEBUG")
    
    logger.debug("这是一条调试消息", module="test", function="main")
    logger.info("这是一条信息消息")
    logger.warning("这是一条警告消息")
    logger.error("这是一条错误消息", email="test@example.com")
    
    print(f"\n日志已写入: {logger.log_file}")
    
    print("\n=== 测试进度监控器 ===")
    monitor = ProgressMonitor()
    
    # 添加回调
    def on_progress(progress, batch):
        print(f"  进度回调: {progress:.1f}% ({batch.success_count}/{batch.total_count})")
    
    def on_status(status, batch):
        print(f"  状态回调: {status} - {batch.name}")
    
    monitor.add_progress_callback(on_progress)
    monitor.add_status_callback(on_status)
    
    # 创建模拟批次
    from models import Recipient, EmailTemplate, EmailTask, SendBatch
    
    recipient = Recipient(email="test@example.com", name="测试用户")
    template = EmailTemplate(name="测试模板", subject="测试邮件")
    tasks = [EmailTask(recipient=recipient, template=template) for _ in range(5)]
    
    batch = SendBatch(name="测试批次", tasks=tasks)
    batch.update_counts()
    
    # 开始监控
    monitor.start_monitoring(batch)
    
    # 模拟进度更新
    for i in range(1, 6):
        batch.success_count = i
        batch.pending_count = 5 - i
        monitor.update_progress(i * 20, batch)
        time.sleep(0.1)
    
    # 完成
    batch.end_time = datetime.now()
    monitor.complete_monitoring(batch)
    
    # 获取状态
    status = monitor.get_status()
    print(f"\n最终状态:")
    print(f"  是否运行中: {status['is_running']}")
    print(f"  最终进度: {status['progress']:.1f}%")
    
    print("\n=== 测试统计分析器 ===")
    analyzer = StatisticsAnalyzer("./logs/send_logs.json")
    stats = analyzer.get_overall_stats()
    
    print(f"整体统计:")
    print(f"  总邮件数: {stats['total_emails']}")
    print(f"  成功率: {stats['success_rate']:.1f}%")
    print(f"  打开率: {stats['open_rate']:.1f}%")
    
    print("\n=== 测试追踪服务器 ===")
    print("提示：追踪服务器需要在实际使用时启动")
    print("启动命令示例：")
    print("  server = get_tracking_server()")
    print("  server.start()")
    print("\n然后访问 http://localhost:8080/track/{tracking_id} 来模拟打开")
