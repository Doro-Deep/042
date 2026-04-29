#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能邮件批量发送与监控系统 - 主程序入口
提供命令行交互界面，集成所有模块功能

功能列表：
1. 用户登录认证
2. 系统配置管理
3. 收件人管理（导入、导出、增删改查）
4. 邮件模板管理
5. 邮件发送（单封、批量）
6. 发送进度监控
7. 统计分析
8. 打开率追踪
"""

import sys
import os
import time
from typing import Optional, List, Dict, Any
from datetime import datetime

# 添加当前目录到Python路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import get_config_manager, ConfigManager, EmailConfig
from models import Recipient, EmailTemplate, EmailTask, SendBatch, SendStatus, Attachment
from recipient import RecipientManager, get_recipient_manager
from template import TemplateManager, get_template_manager
from sender import EmailSender, BatchEmailSender, create_email_task, create_send_batch
from monitor import (
    get_logger, get_progress_monitor, get_tracking_server,
    StatisticsAnalyzer, Logger, ProgressMonitor, OpenTrackingServer
)
from auth import (
    get_user_manager, UserManager, User, Role, Permission,
    require_permission
)


class EmailSystemCLI:
    """
    邮件系统命令行界面类
    """
    
    def __init__(self):
        """
        初始化CLI
        """
        self.current_user: Optional[User] = None
        self.config_manager: ConfigManager = get_config_manager()
        self.recipient_manager: RecipientManager = get_recipient_manager()
        self.template_manager: TemplateManager = get_template_manager()
        self.logger: Logger = get_logger()
        self.progress_monitor: ProgressMonitor = get_progress_monitor()
        self.tracking_server: OpenTrackingServer = get_tracking_server()
        self.user_manager: UserManager = get_user_manager()
        self.batch_sender: Optional[BatchEmailSender] = None
        self.is_running = True
        
        # 注册进度回调
        self._setup_callbacks()
    
    def _setup_callbacks(self) -> None:
        """
        设置回调函数
        """
        def on_progress(progress: float, batch: SendBatch):
            bar_length = 40
            filled = int(bar_length * progress / 100)
            bar = '█' * filled + '░' * (bar_length - filled)
            print(f"\r[{bar}] {progress:.1f}% | 成功: {batch.success_count} | 失败: {batch.failed_count}", end="")
        
        def on_task_complete(task: EmailTask, index: int, total: int):
            status = "✓" if task.send_status == SendStatus.SUCCESS else "✗"
            self.logger.info(
                f"[{status}] {task.recipient.email}",
                task_id=task.id,
                tracking_id=task.tracking_id
            )
        
        self.progress_monitor.add_progress_callback(on_progress)
    
    def clear_screen(self) -> None:
        """
        清屏
        """
        os.system('cls' if os.name == 'nt' else 'clear')
    
    def print_header(self, title: str) -> None:
        """
        打印标题头
        
        Args:
            title: 标题文本
        """
        print("=" * 60)
        print(f"  {title}")
        print("=" * 60)
        if self.current_user:
            print(f"当前用户: {self.current_user.display_name} ({self.current_user.role.value})")
            print("-" * 60)
    
    def wait_enter(self) -> None:
        """
        等待用户按回车
        """
        input("\n按回车键继续...")
    
    def print_menu(self, items: List[tuple]) -> None:
        """
        打印菜单
        
        Args:
            items: 菜单项列表 [(序号, 描述), ...]
        """
        for num, desc in items:
            print(f"  {num}. {desc}")
        print("-" * 60)
    
    def get_choice(self, prompt: str, valid_choices: List[str]) -> str:
        """
        获取用户选择
        
        Args:
            prompt: 提示文本
            valid_choices: 有效选项列表
            
        Returns:
            用户选择
        """
        while True:
            choice = input(prompt).strip().lower()
            if choice in valid_choices:
                return choice
            print(f"无效输入，请选择: {', '.join(valid_choices)}")
    
    def get_input(self, prompt: str, default: str = "", required: bool = False) -> str:
        """
        获取用户输入
        
        Args:
            prompt: 提示文本
            default: 默认值
            required: 是否必填
            
        Returns:
            用户输入值
        """
        while True:
            if default:
                value = input(f"{prompt} [{default}]: ").strip()
                value = value or default
            else:
                value = input(f"{prompt}: ").strip()
            
            if required and not value:
                print("此项为必填项，请输入值")
                continue
            
            return value
    
    def confirm(self, message: str) -> bool:
        """
        确认对话框
        
        Args:
            message: 确认消息
            
        Returns:
            True如果确认
        """
        choice = self.get_choice(
            f"{message} (y/n): ",
            ['y', 'yes', 'n', 'no']
        )
        return choice in ['y', 'yes']
    
    # ==================== 认证相关 ====================
    
    def login(self) -> bool:
        """
        用户登录
        
        Returns:
            True如果登录成功
        """
        self.clear_screen()
        self.print_header("用户登录")
        
        username = self.get_input("用户名", required=True)
        password = self.get_input("密码", required=True)
        
        user = self.user_manager.authenticate(username, password)
        
        if user:
            self.current_user = user
            self.logger.info(f"用户登录成功: {username}")
            print(f"\n✓ 登录成功！欢迎，{user.display_name}")
            self.wait_enter()
            return True
        else:
            self.logger.warning(f"用户登录失败: {username}")
            print("\n✗ 用户名或密码错误")
            self.wait_enter()
            return False
    
    def logout(self) -> None:
        """
        用户登出
        """
        if self.current_user:
            self.logger.info(f"用户登出: {self.current_user.username}")
            self.current_user = None
            print("\n✓ 已成功登出")
    
    def change_password(self) -> None:
        """
        修改密码
        """
        if not self.current_user:
            return
        
        self.clear_screen()
        self.print_header("修改密码")
        
        old_password = self.get_input("当前密码", required=True)
        new_password = self.get_input("新密码 (至少6位)", required=True)
        
        if len(new_password) < 6:
            print("\n✗ 新密码长度至少6位")
            self.wait_enter()
            return
        
        confirm_password = self.get_input("确认新密码", required=True)
        
        if new_password != confirm_password:
            print("\n✗ 两次输入的新密码不一致")
            self.wait_enter()
            return
        
        success = self.user_manager.change_password(
            self.current_user.id,
            old_password,
            new_password
        )
        
        if success:
            self.logger.info(f"用户修改密码: {self.current_user.username}")
            print("\n✓ 密码修改成功")
        else:
            print("\n✗ 密码修改失败，请检查当前密码是否正确")
        
        self.wait_enter()
    
    # ==================== 配置管理 ====================
    
    def manage_config(self) -> None:
        """
        配置管理菜单
        """
        if not self.current_user or not self.current_user.has_permission(Permission.CONFIG_VIEW):
            print("✗ 您没有权限查看配置")
            self.wait_enter()
            return
        
        while True:
            self.clear_screen()
            self.print_header("配置管理")
            
            # 显示当前配置
            email_config = self.config_manager.email_config
            sys_config = self.config_manager.system_config
            
            print("【邮件服务器配置】")
            print(f"  SMTP服务器: {email_config.smtp_server or '(未设置)'}")
            print(f"  SMTP端口: {email_config.smtp_port}")
            print(f"  邮箱地址: {email_config.email_address or '(未设置)'}")
            print(f"  发件人名称: {email_config.sender_name or '(未设置)'}")
            print(f"  最大重试: {email_config.max_retries}次")
            print(f"  连接超时: {email_config.timeout}秒")
            
            print("\n【系统配置】")
            print(f"  数据目录: {sys_config.data_dir}")
            print(f"  日志目录: {sys_config.logs_dir}")
            print(f"  发送间隔: {sys_config.send_interval}秒")
            print(f"  批次大小: {sys_config.batch_size}")
            print(f"  打开率追踪: {'启用' if sys_config.enable_open_tracking else '禁用'}")
            print(f"  追踪端口: {sys_config.tracking_server_port}")
            
            print("\n菜单项:")
            self.print_menu([
                ('1', '编辑邮件配置'),
                ('2', '测试SMTP连接'),
                ('3', '创建配置示例'),
                ('4', '保存配置'),
                ('0', '返回主菜单')
            ])
            
            choice = self.get_choice("请选择: ", ['1', '2', '3', '4', '0'])
            
            if choice == '0':
                break
            elif choice == '1':
                self.edit_email_config()
            elif choice == '2':
                self.test_smtp_connection()
            elif choice == '3':
                self.config_manager.create_example_config()
                print(f"\n✓ 示例配置已创建: {self.config_manager.DEFAULT_CONFIG_EXAMPLE_PATH}")
                self.wait_enter()
            elif choice == '4':
                self.config_manager.save_config()
                print("\n✓ 配置已保存")
                self.wait_enter()
    
    def edit_email_config(self) -> None:
        """
        编辑邮件配置
        """
        if not self.current_user.has_permission(Permission.CONFIG_EDIT):
            print("✗ 您没有权限编辑配置")
            self.wait_enter()
            return
        
        self.clear_screen()
        self.print_header("编辑邮件配置")
        print("(直接按回车保留当前值)\n")
        
        config = self.config_manager.email_config
        
        config.smtp_server = self.get_input("SMTP服务器", config.smtp_server)
        config.smtp_port = int(self.get_input("SMTP端口", str(config.smtp_port)))
        config.email_address = self.get_input("邮箱地址", config.email_address)
        config.email_password = self.get_input("邮箱密码/授权码", config.email_password)
        config.sender_name = self.get_input("发件人名称", config.sender_name)
        config.reply_to = self.get_input("回复地址", config.reply_to)
        config.max_retries = int(self.get_input("最大重试次数", str(config.max_retries)))
        config.timeout = int(self.get_input("连接超时(秒)", str(config.timeout)))
        
        print("\n✓ 配置已更新，请选择 '保存配置' 来持久化")
        self.wait_enter()
    
    def test_smtp_connection(self) -> None:
        """
        测试SMTP连接
        """
        if not self.config_manager.is_email_config_valid():
            print("\n✗ 邮件配置不完整，请先配置SMTP服务器信息")
            validation = self.config_manager.validate_email_config()
            for key, valid in validation.items():
                status = "✓" if valid else "✗"
                print(f"  {status} {key}")
            self.wait_enter()
            return
        
        print("\n正在测试SMTP连接...")
        
        try:
            sender = EmailSender()
            result = sender.test_connection()
            
            if result['success']:
                print(f"✓ {result['message']}")
                self.logger.info("SMTP连接测试成功")
            else:
                print(f"✗ {result['message']}")
                self.logger.error(f"SMTP连接测试失败: {result['message']}")
        except Exception as e:
            print(f"✗ 连接测试出错: {e}")
            self.logger.error(f"SMTP连接测试异常: {e}")
        
        self.wait_enter()
    
    # ==================== 收件人管理 ====================
    
    def manage_recipients(self) -> None:
        """
        收件人管理菜单
        """
        if not self.current_user or not self.current_user.has_permission(Permission.RECIPIENT_VIEW):
            print("✗ 您没有权限查看收件人")
            self.wait_enter()
            return
        
        while True:
            self.clear_screen()
            self.print_header("收件人管理")
            
            # 显示统计
            stats = self.recipient_manager.get_statistics()
            print(f"总收件人数: {stats['total']}")
            if stats['groups']:
                print("分组统计:")
                for group, count in stats['groups'].items():
                    print(f"  {group}: {count}人")
            
            print("\n菜单项:")
            menu_items = [
                ('1', '列出所有收件人'),
                ('2', '按分组查看'),
                ('3', '添加单个收件人'),
            ]
            
            if self.current_user.has_permission(Permission.RECIPIENT_IMPORT):
                menu_items.append(('4', '从文件导入'))
            if self.current_user.has_permission(Permission.RECIPIENT_EXPORT):
                menu_items.append(('5', '导出到文件'))
            if self.current_user.has_permission(Permission.RECIPIENT_DELETE):
                menu_items.append(('6', '删除收件人'))
            
            menu_items.append(('0', '返回主菜单'))
            
            self.print_menu(menu_items)
            
            choice = self.get_choice("请选择: ", [str(i) for i in range(7)] + ['0'])
            
            if choice == '0':
                break
            elif choice == '1':
                self.list_recipients()
            elif choice == '2':
                self.list_recipients_by_group()
            elif choice == '3':
                self.add_recipient()
            elif choice == '4' and self.current_user.has_permission(Permission.RECIPIENT_IMPORT):
                self.import_recipients()
            elif choice == '5' and self.current_user.has_permission(Permission.RECIPIENT_EXPORT):
                self.export_recipients()
            elif choice == '6' and self.current_user.has_permission(Permission.RECIPIENT_DELETE):
                self.delete_recipient()
    
    def list_recipients(self, recipients: List[Recipient] = None, title: str = "收件人列表") -> None:
        """
        列出收件人
        
        Args:
            recipients: 收件人列表（默认全部）
            title: 列表标题
        """
        self.clear_screen()
        self.print_header(title)
        
        if recipients is None:
            recipients = self.recipient_manager.list_recipients()
        
        if not recipients:
            print("\n(暂无收件人)")
            self.wait_enter()
            return
        
        print(f"共 {len(recipients)} 个收件人\n")
        print(f"{'序号':<4} {'邮箱':<35} {'姓名':<12} {'分组':<10}")
        print("-" * 70)
        
        for i, r in enumerate(recipients[:50], 1):  # 最多显示50个
            name = r.name[:10] if r.name else "(未设置)"
            group = r.group[:8] if r.group else "未分组"
            print(f"{i:<4} {r.email[:33]:<35} {name:<12} {group:<10}")
        
        if len(recipients) > 50:
            print(f"\n... 还有 {len(recipients) - 50} 个收件人")
        
        self.wait_enter()
    
    def list_recipients_by_group(self) -> None:
        """
        按分组列出收件人
        """
        groups = self.recipient_manager.list_groups()
        
        if not groups:
            print("\n(暂无分组)")
            self.wait_enter()
            return
        
        self.clear_screen()
        self.print_header("选择分组")
        
        print("可用分组:")
        for i, group in enumerate(groups, 1):
            print(f"  {i}. {group}")
        print("  0. 返回")
        
        choice = self.get_choice("请选择: ", ['0'] + [str(i) for i in range(1, len(groups) + 1)])
        
        if choice == '0':
            return
        
        group_index = int(choice) - 1
        group_name = groups[group_index]
        
        recipients = self.recipient_manager.list_recipients(group=group_name)
        self.list_recipients(recipients, f"分组: {group_name}")
    
    def add_recipient(self) -> None:
        """
        添加单个收件人
        """
        if not self.current_user.has_permission(Permission.RECIPIENT_CREATE):
            print("✗ 您没有权限添加收件人")
            self.wait_enter()
            return
        
        self.clear_screen()
        self.print_header("添加收件人")
        
        email = self.get_input("邮箱地址", required=True)
        name = self.get_input("姓名")
        company = self.get_input("公司")
        position = self.get_input("职位")
        phone = self.get_input("电话")
        group = self.get_input("分组")
        
        success, msg = self.recipient_manager.add_recipient(
            email=email,
            name=name,
            company=company,
            position=position,
            phone=phone,
            group=group
        )
        
        if success:
            print(f"\n✓ 收件人添加成功，ID: {msg}")
            self.logger.info(f"添加收件人: {email}")
        else:
            print(f"\n✗ 添加失败: {msg}")
        
        self.wait_enter()
    
    def import_recipients(self) -> None:
        """
        从文件导入收件人
        """
        self.clear_screen()
        self.print_header("导入收件人")
        
        filepath = self.get_input("请输入文件路径 (CSV/Excel/JSON)", required=True)
        
        if not os.path.exists(filepath):
            print(f"\n✗ 文件不存在: {filepath}")
            self.wait_enter()
            return
        
        print("\n正在导入...")
        
        result = self.recipient_manager.import_from_file(filepath)
        
        if result['success']:
            print(f"\n✓ 导入完成！")
            print(f"  总数: {result['total']}")
            print(f"  有效: {result['valid']}")
            print(f"  无效: {result['invalid']}")
            
            if result['warnings']:
                print(f"\n警告 ({len(result['warnings'])} 条):")
                for w in result['warnings'][:5]:
                    print(f"  - 第{w.get('row', '?')}行: {w.get('email', '?')}: {w.get('warning')}")
                if len(result['warnings']) > 5:
                    print(f"  ... 还有 {len(result['warnings']) - 5} 条警告")
            
            if result['errors']:
                print(f"\n错误 ({len(result['errors'])} 条):")
                for e in result['errors'][:10]:
                    print(f"  - 第{e.get('row', '?')}行: {e.get('email', '?')}: {e.get('error')}")
                if len(result['errors']) > 10:
                    print(f"  ... 还有 {len(result['errors']) - 10} 条错误")
            
            self.logger.info(f"从文件导入收件人: {filepath}, 成功{result['valid']}个")
        else:
            print(f"\n✗ 导入失败: {result['errors']}")
        
        self.wait_enter()
    
    def export_recipients(self) -> None:
        """
        导出收件人到文件
        """
        self.clear_screen()
        self.print_header("导出收件人")
        
        filepath = self.get_input("请输入输出文件路径 (CSV)", "./data/exported_recipients.csv")
        
        success = self.recipient_manager.export_to_csv(filepath)
        
        if success:
            print(f"\n✓ 导出成功: {filepath}")
            self.logger.info(f"导出收件人到: {filepath}")
        else:
            print(f"\n✗ 导出失败")
        
        self.wait_enter()
    
    def delete_recipient(self) -> None:
        """
        删除收件人
        """
        recipients = self.recipient_manager.list_recipients()
        
        if not recipients:
            print("\n(暂无收件人可删除)")
            self.wait_enter()
            return
        
        self.clear_screen()
        self.print_header("删除收件人")
        
        print(f"共 {len(recipients)} 个收件人 (最多显示20个)\n")
        for i, r in enumerate(recipients[:20], 1):
            print(f"  {i}. {r.email} ({r.name or '未命名'})")
        
        print("\n输入序号删除，或输入 'all' 删除所有，输入 '0' 取消")
        choice = input("请选择: ").strip().lower()
        
        if choice == '0':
            return
        elif choice == 'all':
            if self.confirm("确定要删除所有收件人吗？"):
                count = len(recipients)
                for r in recipients:
                    self.recipient_manager.delete_recipient(r.id)
                print(f"\n✓ 已删除 {count} 个收件人")
                self.logger.info(f"删除所有收件人: {count}个")
        else:
            try:
                index = int(choice) - 1
                if 0 <= index < len(recipients):
                    recipient = recipients[index]
                    if self.confirm(f"确定要删除 {recipient.email} 吗？"):
                        self.recipient_manager.delete_recipient(recipient.id)
                        print(f"\n✓ 已删除: {recipient.email}")
                        self.logger.info(f"删除收件人: {recipient.email}")
            except ValueError:
                print("\n✗ 无效输入")
        
        self.wait_enter()
    
    # ==================== 模板管理 ====================
    
    def manage_templates(self) -> None:
        """
        模板管理菜单
        """
        if not self.current_user or not self.current_user.has_permission(Permission.TEMPLATE_VIEW):
            print("✗ 您没有权限查看模板")
            self.wait_enter()
            return
        
        while True:
            self.clear_screen()
            self.print_header("模板管理")
            
            templates = self.template_manager.list_templates()
            print(f"当前模板数量: {len(templates)}\n")
            
            if templates:
                print(f"{'序号':<4} {'模板名称':<20} {'变量数量':<10} {'追踪':<6}")
                print("-" * 50)
                for i, t in enumerate(templates, 1):
                    tracking = "启用" if t.enable_tracking else "禁用"
                    print(f"{i:<4} {t.name[:18]:<20} {len(t.variables):<10} {tracking:<6}")
            
            print("\n菜单项:")
            menu_items = [
                ('1', '查看模板详情'),
                ('2', '创建新模板'),
            ]
            
            if self.current_user.has_permission(Permission.TEMPLATE_EDIT):
                menu_items.append(('3', '编辑模板'))
            if self.current_user.has_permission(Permission.TEMPLATE_DELETE):
                menu_items.append(('4', '删除模板'))
            
            menu_items.append(('0', '返回主菜单'))
            
            self.print_menu(menu_items)
            
            choice = self.get_choice("请选择: ", [str(i) for i in range(5)] + ['0'])
            
            if choice == '0':
                break
            elif choice == '1':
                self.view_template_detail(templates)
            elif choice == '2':
                self.create_template()
            elif choice == '3' and self.current_user.has_permission(Permission.TEMPLATE_EDIT):
                self.edit_template(templates)
            elif choice == '4' and self.current_user.has_permission(Permission.TEMPLATE_DELETE):
                self.delete_template(templates)
    
    def view_template_detail(self, templates: List[EmailTemplate]) -> None:
        """
        查看模板详情
        
        Args:
            templates: 模板列表
        """
        if not templates:
            print("\n(暂无模板)")
            self.wait_enter()
            return
        
        choice = self.get_input("请输入模板序号", required=True)
        
        try:
            index = int(choice) - 1
            if 0 <= index < len(templates):
                template = templates[index]
                
                self.clear_screen()
                self.print_header(f"模板详情: {template.name}")
                
                print(f"模板ID: {template.id}")
                print(f"主题: {template.subject}")
                print(f"变量: {', '.join(template.variables) if template.variables else '无'}")
                print(f"附件: {', '.join(template.attachments) if template.attachments else '无'}")
                print(f"打开率追踪: {'启用' if template.enable_tracking else '禁用'}")
                print(f"创建时间: {template.created_at}")
                print(f"更新时间: {template.updated_at}")
                
                print("\n" + "=" * 60)
                print("HTML内容预览:")
                print("-" * 60)
                if template.html_content:
                    print(template.html_content[:500])
                    if len(template.html_content) > 500:
                        print(f"... (共 {len(template.html_content)} 字符)")
                else:
                    print("(无HTML内容)")
                
                print("\n" + "-" * 60)
                print("纯文本内容预览:")
                print("-" * 60)
                if template.plain_content:
                    print(template.plain_content[:500])
                    if len(template.plain_content) > 500:
                        print(f"... (共 {len(template.plain_content)} 字符)")
                else:
                    print("(无纯文本内容)")
                
                self.wait_enter()
        except ValueError:
            print("\n✗ 无效序号")
            self.wait_enter()
    
    def create_template(self) -> None:
        """
        创建新模板
        """
        if not self.current_user.has_permission(Permission.TEMPLATE_CREATE):
            print("✗ 您没有权限创建模板")
            self.wait_enter()
            return
        
        self.clear_screen()
        self.print_header("创建新模板")
        print("提示: 使用 {{变量名}} 或 ${变量名} 定义变量\n")
        
        name = self.get_input("模板名称", required=True)
        subject = self.get_input("邮件主题 (支持变量如 {{name}})", required=True)
        
        print("\n输入HTML内容 (输入空行结束):")
        html_lines = []
        while True:
            line = input()
            if not line.strip():
                break
            html_lines.append(line)
        html_content = '\n'.join(html_lines)
        
        print("\n输入纯文本内容 (输入空行结束，可选):")
        plain_lines = []
        while True:
            line = input()
            if not line.strip():
                break
            plain_lines.append(line)
        plain_content = '\n'.join(plain_lines)
        
        enable_tracking = self.confirm("启用打开率追踪？")
        
        template = self.template_manager.create_template(
            name=name,
            subject=subject,
            html_content=html_content,
            plain_content=plain_content,
            enable_tracking=enable_tracking
        )
        
        print(f"\n✓ 模板创建成功，ID: {template.id}")
        print(f"自动提取的变量: {', '.join(template.variables)}")
        self.logger.info(f"创建模板: {name}")
        
        self.wait_enter()
    
    def edit_template(self, templates: List[EmailTemplate]) -> None:
        """
        编辑模板
        """
        if not templates:
            print("\n(暂无模板)")
            self.wait_enter()
            return
        
        choice = self.get_input("请输入要编辑的模板序号", required=True)
        
        try:
            index = int(choice) - 1
            if 0 <= index < len(templates):
                template = templates[index]
                
                print(f"\n当前模板: {template.name}")
                print("(直接按回车保留当前值)\n")
                
                new_name = self.get_input("模板名称", template.name)
                new_subject = self.get_input("主题", template.subject)
                
                success = self.template_manager.update_template(
                    template.id,
                    name=new_name,
                    subject=new_subject
                )
                
                if success:
                    print(f"\n✓ 模板已更新")
                    self.logger.info(f"更新模板: {template.name}")
                else:
                    print(f"\n✗ 更新失败")
        except ValueError:
            print("\n✗ 无效序号")
        
        self.wait_enter()
    
    def delete_template(self, templates: List[EmailTemplate]) -> None:
        """
        删除模板
        """
        if not templates:
            print("\n(暂无模板)")
            self.wait_enter()
            return
        
        choice = self.get_input("请输入要删除的模板序号", required=True)
        
        try:
            index = int(choice) - 1
            if 0 <= index < len(templates):
                template = templates[index]
                
                if self.confirm(f"确定要删除模板 '{template.name}' 吗？"):
                    success = self.template_manager.delete_template(template.id)
                    if success:
                        print(f"\n✓ 模板已删除")
                        self.logger.info(f"删除模板: {template.name}")
                    else:
                        print(f"\n✗ 删除失败")
        except ValueError:
            print("\n✗ 无效序号")
        
        self.wait_enter()
    
    # ==================== 邮件发送 ====================
    
    def send_emails(self) -> None:
        """
        邮件发送菜单
        """
        if not self.current_user or not self.current_user.has_permission(Permission.EMAIL_SEND):
            print("✗ 您没有权限发送邮件")
            self.wait_enter()
            return
        
        # 检查配置
        if not self.config_manager.is_email_config_valid():
            print("✗ 邮件配置不完整，请先在 '配置管理' 中设置SMTP信息")
            self.wait_enter()
            return
        
        while True:
            self.clear_screen()
            self.print_header("邮件发送")
            
            # 检查当前发送状态
            if self.batch_sender and self.batch_sender.is_running():
                print("【当前发送状态】正在发送中...")
                status = self.progress_monitor.get_status()
                print(f"  进度: {status.get('progress', 0):.1f}%")
                print(f"  成功: {status.get('success', 0)}")
                print(f"  失败: {status.get('failed', 0)}")
            else:
                print("【当前发送状态】空闲")
            
            # 统计信息
            recipients = self.recipient_manager.list_recipients()
            templates = self.template_manager.list_templates()
            
            print(f"\n【可用资源】")
            print(f"  收件人数: {len(recipients)}")
            print(f"  模板数: {len(templates)}")
            
            print("\n菜单项:")
            self.print_menu([
                ('1', '发送测试邮件'),
                ('2', '批量发送邮件'),
                ('3', '查看发送进度'),
                ('4', '取消发送'),
                ('0', '返回主菜单')
            ])
            
            choice = self.get_choice("请选择: ", ['1', '2', '3', '4', '0'])
            
            if choice == '0':
                break
            elif choice == '1':
                self.send_test_email()
            elif choice == '2':
                self.start_batch_send()
            elif choice == '3':
                self.view_send_progress()
            elif choice == '4':
                self.cancel_send()
    
    def send_test_email(self) -> None:
        """
        发送测试邮件
        """
        self.clear_screen()
        self.print_header("发送测试邮件")
        
        test_email = self.get_input("请输入测试收件人邮箱", required=True)
        
        # 创建临时收件人和模板
        recipient = Recipient(email=test_email, name="测试收件人")
        template = EmailTemplate(
            name="测试邮件",
            subject="智能邮件系统测试邮件",
            html_content="<h1>测试成功！</h1><p>这是来自智能邮件批量发送系统的测试邮件。</p>",
            plain_content="测试成功！\n\n这是来自智能邮件批量发送系统的测试邮件。"
        )
        
        task = create_email_task(recipient, template)
        
        print(f"\n正在发送测试邮件到 {test_email} ...")
        
        sender = EmailSender()
        task = sender.send_task_with_retry(task)
        
        if task.send_status == SendStatus.SUCCESS:
            print(f"\n✓ 测试邮件发送成功！")
            print(f"  发送时间: {task.sent_at}")
            self.logger.info(f"测试邮件发送成功: {test_email}")
        else:
            print(f"\n✗ 测试邮件发送失败: {task.error_message}")
            self.logger.error(f"测试邮件发送失败: {test_email}, 错误: {task.error_message}")
        
        self.wait_enter()
    
    def start_batch_send(self) -> None:
        """
        开始批量发送
        """
        # 检查是否已有发送在进行
        if self.batch_sender and self.batch_sender.is_running():
            print("✗ 已有发送任务在进行中，请等待完成或取消")
            self.wait_enter()
            return
        
        recipients = self.recipient_manager.list_recipients()
        templates = self.template_manager.list_templates()
        
        if not recipients:
            print("✗ 没有收件人，请先添加或导入收件人")
            self.wait_enter()
            return
        
        if not templates:
            print("✗ 没有邮件模板，请先创建模板")
            self.wait_enter()
            return
        
        self.clear_screen()
        self.print_header("批量发送设置")
        
        # 选择分组
        groups = self.recipient_manager.list_groups()
        if groups:
            print("\n可用分组:")
            print(f"  0. 全部收件人 ({len(recipients)}人)")
            for i, group in enumerate(groups, 1):
                group_recipients = self.recipient_manager.list_recipients(group=group)
                print(f"  {i}. {group} ({len(group_recipients)}人)")
            
            group_choice = self.get_choice("选择要发送的分组: ", ['0'] + [str(i) for i in range(1, len(groups) + 1)])
            
            if group_choice == '0':
                selected_recipients = recipients
            else:
                selected_recipients = self.recipient_manager.list_recipients(group=groups[int(group_choice) - 1])
        else:
            selected_recipients = recipients
            print(f"\n将发送到全部 {len(selected_recipients)} 个收件人")
        
        # 选择模板
        print("\n可用模板:")
        for i, t in enumerate(templates, 1):
            print(f"  {i}. {t.name} (变量: {', '.join(t.variables) if t.variables else '无'})")
        
        template_choice = self.get_input("选择要使用的模板序号: ", required=True)
        
        try:
            template_index = int(template_choice) - 1
            if 0 <= template_index < len(templates):
                selected_template = templates[template_index]
            else:
                print("✗ 无效的模板序号")
                self.wait_enter()
                return
        except ValueError:
            print("✗ 请输入有效的数字")
            self.wait_enter()
            return
        
        # 确认发送
        print(f"\n【发送确认】")
        print(f"  收件人数: {len(selected_recipients)}")
        print(f"  模板: {selected_template.name}")
        print(f"  主题: {selected_template.subject}")
        
        if not self.confirm("\n确认开始发送？"):
            return
        
        # 创建任务
        print("\n正在准备发送任务...")
        
        tasks = []
        for recipient in selected_recipients:
            task = create_email_task(
                recipient=recipient,
                template=selected_template,
                max_retries=self.config_manager.email_config.max_retries
            )
            tasks.append(task)
        
        batch = create_send_batch(
            tasks=tasks,
            name=f"批量发送 - {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            description=f"使用模板: {selected_template.name}"
        )
        
        print(f"\n已创建 {len(tasks)} 个发送任务")
        print("开始发送... (按 Ctrl+C 可以取消)\n")
        
        # 创建批量发送器
        self.batch_sender = BatchEmailSender(
            send_interval=self.config_manager.system_config.send_interval,
            batch_size=self.config_manager.system_config.batch_size,
            batch_delay=self.config_manager.system_config.batch_delay
        )
        
        # 注册回调
        def on_send_complete(result_batch: SendBatch, error: Exception = None):
            if error:
                print(f"\n发送出错: {error}")
            else:
                print(f"\n\n✓ 发送完成！")
                print(f"  总计: {result_batch.total_count}")
                print(f"  成功: {result_batch.success_count}")
                print(f"  失败: {result_batch.failed_count}")
                
                # 记录日志
                for task in result_batch.tasks:
                    self.logger.log_send_task(task)
                self.logger.flush_send_logs()
                
                self.logger.info(
                    f"批量发送完成: 总计{result_batch.total_count}, "
                    f"成功{result_batch.success_count}, 失败{result_batch.failed_count}"
                )
        
        # 开始监控
        self.progress_monitor.start_monitoring(batch)
        
        # 注册进度回调更新批次数据
        def update_batch_progress(progress: float, current_batch: SendBatch):
            batch.success_count = current_batch.success_count
            batch.failed_count = current_batch.failed_count
            batch.pending_count = current_batch.pending_count
        
        self.batch_sender.on_progress = update_batch_progress
        
        try:
            # 开始发送
            self.batch_sender.send_batch(batch)
            
            # 更新监控
            self.progress_monitor.complete_monitoring(batch)
            
            # 记录发送结果
            for task in batch.tasks:
                self.logger.log_send_task(task)
            self.logger.flush_send_logs()
            
        except KeyboardInterrupt:
            print("\n\n用户取消发送")
            self.batch_sender.stop()
            self.progress_monitor.cancel_monitoring()
        
        self.wait_enter()
    
    def view_send_progress(self) -> None:
        """
        查看发送进度
        """
        status = self.progress_monitor.get_status()
        
        self.clear_screen()
        self.print_header("发送进度")
        
        if status['is_running']:
            print("状态: 发送中\n")
            
            progress = status.get('progress', 0)
            bar_length = 50
            filled = int(bar_length * progress / 100)
            bar = '█' * filled + '░' * (bar_length - filled)
            print(f"进度: [{bar}] {progress:.1f}%")
            
            print(f"\n统计:")
            print(f"  总计: {status.get('total', 0)}")
            print(f"  成功: {status.get('success', 0)}")
            print(f"  失败: {status.get('failed', 0)}")
            print(f"  待发送: {status.get('pending', 0)}")
            
            if status.get('elapsed_seconds'):
                elapsed = status['elapsed_seconds']
                print(f"\n时间:")
                print(f"  已耗时: {elapsed:.1f}秒")
                if status.get('estimated_remaining_seconds'):
                    remaining = status['estimated_remaining_seconds']
                    print(f"  预计剩余: {remaining:.1f}秒")
        else:
            print("状态: 空闲 (没有正在进行的发送任务)")
            
            # 显示历史统计
            analyzer = StatisticsAnalyzer()
            stats = analyzer.get_overall_stats()
            
            print(f"\n历史统计:")
            print(f"  总发送数: {stats['total_emails']}")
            print(f"  成功率: {stats['success_rate']:.1f}%")
            print(f"  打开率: {stats['open_rate']:.1f}%")
        
        self.wait_enter()
    
    def cancel_send(self) -> None:
        """
        取消发送
        """
        if not self.batch_sender or not self.batch_sender.is_running():
            print("没有正在进行的发送任务")
            self.wait_enter()
            return
        
        if self.confirm("确定要取消当前发送任务吗？"):
            self.batch_sender.stop()
            self.progress_monitor.cancel_monitoring()
            print("\n✓ 已发送取消信号，当前邮件完成后将停止")
            self.logger.info("用户取消发送任务")
        
        self.wait_enter()
    
    # ==================== 统计与监控 ====================
    
    def view_statistics(self) -> None:
        """
        查看统计信息
        """
        if not self.current_user or not self.current_user.has_permission(Permission.STATISTICS_VIEW):
            print("✗ 您没有权限查看统计")
            self.wait_enter()
            return
        
        self.clear_screen()
        self.print_header("统计分析")
        
        analyzer = StatisticsAnalyzer()
        stats = analyzer.get_overall_stats()
        
        print("【整体统计】")
        print(f"  总邮件数: {stats['total_emails']}")
        print(f"  成功: {stats.get('success_count', 0)}")
        print(f"  失败: {stats.get('failed_count', 0)}")
        print(f"  成功率: {stats['success_rate']:.1f}%")
        print(f"  已打开: {stats.get('opened_count', 0)}")
        print(f"  打开率: {stats['open_rate']:.1f}%")
        
        if stats.get('by_status'):
            print("\n【按状态统计】")
            for status, count in stats['by_status'].items():
                print(f"  {status}: {count}")
        
        if stats.get('by_template'):
            print("\n【按模板统计】")
            for template_name, template_stats in stats['by_template'].items():
                print(f"\n  模板: {template_name}")
                print(f"    发送数: {template_stats['total']}")
                print(f"    成功率: {template_stats['success_rate']:.1f}%")
                print(f"    打开率: {template_stats['open_rate']:.1f}%")
        
        # 收件人统计
        recipient_stats = self.recipient_manager.get_statistics()
        print(f"\n【收件人统计】")
        print(f"  总人数: {recipient_stats['total']}")
        if recipient_stats['groups']:
            print(f"\n  分组统计:")
            for group, count in recipient_stats['groups'].items():
                print(f"    {group}: {count}人")
        
        self.wait_enter()
    
    def manage_tracking_server(self) -> None:
        """
        打开率追踪服务器管理
        """
        if not self.current_user:
            return
        
        self.clear_screen()
        self.print_header("打开率追踪服务器")
        
        sys_config = self.config_manager.system_config
        print(f"配置:")
        print(f"  启用追踪: {'是' if sys_config.enable_open_tracking else '否'}")
        print(f"  监听地址: {sys_config.tracking_server_host}")
        print(f"  监听端口: {sys_config.tracking_server_port}")
        
        # 检查服务器状态
        # 注意：这里简化处理，实际需要更完善的状态检查
        print("\n提示: 追踪服务器需要手动启动以接收打开通知")
        print("启动命令示例:")
        print("  from monitor import get_tracking_server")
        print("  server = get_tracking_server()")
        print("  server.start()")
        print(f"\n然后在邮件模板的HTML中添加:")
        print(f"  <img src=\"http://your-server:{sys_config.tracking_server_port}/track/{{tracking_id}}\" />")
        
        # 显示追踪数据
        tracking_data = self.tracking_server.get_tracking_data()
        if tracking_data:
            print(f"\n【追踪数据】")
            print(f"  已追踪: {len(tracking_data)} 个邮件")
            
            opened_count = sum(1 for v in tracking_data.values() if v.get('opened'))
            print(f"  已打开: {opened_count} 个")
            
            if tracking_data:
                print("\n  最近记录:")
                for tracking_id, data in list(tracking_data.items())[-5:]:
                    status = "已打开" if data.get('opened') else "未打开"
                    print(f"    {tracking_id[:12]}...: {status} (打开{data.get('open_count', 0)}次)")
        
        self.wait_enter()
    
    # ==================== 用户管理 ====================
    
    def manage_users(self) -> None:
        """
        用户管理菜单
        """
        if not self.current_user or not self.current_user.has_permission(Permission.USER_VIEW):
            print("✗ 您没有权限管理用户")
            self.wait_enter()
            return
        
        while True:
            self.clear_screen()
            self.print_header("用户管理")
            
            users = self.user_manager.list_users()
            print(f"当前用户数: {len(users)}\n")
            
            print(f"{'用户名':<15} {'显示名称':<15} {'角色':<15} {'状态':<10}")
            print("-" * 60)
            for user in users:
                status = "活跃" if user.is_active else "禁用"
                print(f"{user.username:<15} {user.display_name[:13]:<15} {user.role.value:<15} {status:<10}")
            
            print("\n菜单项:")
            menu_items = [('1', '查看用户详情')]
            
            if self.current_user.has_permission(Permission.USER_CREATE):
                menu_items.append(('2', '创建新用户'))
            if self.current_user.has_permission(Permission.USER_EDIT):
                menu_items.append(('3', '编辑用户'))
            if self.current_user.has_permission(Permission.USER_DELETE):
                menu_items.append(('4', '删除用户'))
            
            menu_items.append(('0', '返回主菜单'))
            
            self.print_menu(menu_items)
            
            choice = self.get_choice("请选择: ", [str(i) for i in range(5)] + ['0'])
            
            if choice == '0':
                break
            elif choice == '1':
                self.view_user_detail(users)
            elif choice == '2' and self.current_user.has_permission(Permission.USER_CREATE):
                self.create_user()
            elif choice == '3' and self.current_user.has_permission(Permission.USER_EDIT):
                self.edit_user(users)
            elif choice == '4' and self.current_user.has_permission(Permission.USER_DELETE):
                self.delete_user(users)
    
    def view_user_detail(self, users: List[User]) -> None:
        """
        查看用户详情
        """
        username = self.get_input("请输入用户名", required=True)
        user = self.user_manager.get_user_by_username(username)
        
        if not user:
            print(f"\n✗ 用户不存在: {username}")
            self.wait_enter()
            return
        
        self.clear_screen()
        self.print_header(f"用户详情: {user.username}")
        
        print(f"用户ID: {user.id}")
        print(f"用户名: {user.username}")
        print(f"显示名称: {user.display_name}")
        print(f"邮箱: {user.email or '(未设置)'}")
        print(f"角色: {user.role.value}")
        print(f"状态: {'活跃' if user.is_active else '禁用'}")
        print(f"创建时间: {user.created_at}")
        print(f"最后登录: {user.last_login or '(从未登录)'}")
        
        print(f"\n权限列表 ({len(user.get_permissions())} 个):")
        for perm in sorted(user.get_permissions(), key=lambda p: p.value):
            print(f"  - {perm.value}")
        
        self.wait_enter()
    
    def create_user(self) -> None:
        """
        创建新用户
        """
        self.clear_screen()
        self.print_header("创建新用户")
        
        username = self.get_input("用户名", required=True)
        
        # 检查用户名是否存在
        if self.user_manager.get_user_by_username(username):
            print(f"\n✗ 用户名已存在: {username}")
            self.wait_enter()
            return
        
        password = self.get_input("密码 (至少6位)", required=True)
        if len(password) < 6:
            print("\n✗ 密码长度至少6位")
            self.wait_enter()
            return
        
        display_name = self.get_input("显示名称")
        email = self.get_input("邮箱")
        
        # 角色选择
        print("\n可选角色:")
        roles = [Role.SUPER_ADMIN, Role.ADMIN, Role.OPERATOR, Role.VIEWER, Role.GUEST]
        for i, role in enumerate(roles, 1):
            print(f"  {i}. {role.value}")
        
        role_choice = self.get_choice("选择角色: ", [str(i) for i in range(1, len(roles) + 1)])
        selected_role = roles[int(role_choice) - 1]
        
        # 检查权限
        if not PermissionChecker.can_manage_role(self.current_user.role, selected_role):
            print(f"\n✗ 您没有权限创建角色为 '{selected_role.value}' 的用户")
            self.wait_enter()
            return
        
        user = self.user_manager.create_user(
            username=username,
            password=password,
            role=selected_role,
            email=email,
            display_name=display_name or username
        )
        
        if user:
            print(f"\n✓ 用户创建成功: {username}")
            self.logger.info(f"创建用户: {username}, 角色: {selected_role.value}")
        else:
            print(f"\n✗ 用户创建失败")
        
        self.wait_enter()
    
    def edit_user(self, users: List[User]) -> None:
        """
        编辑用户
        """
        username = self.get_input("请输入要编辑的用户名", required=True)
        user = self.user_manager.get_user_by_username(username)
        
        if not user:
            print(f"\n✗ 用户不存在: {username}")
            self.wait_enter()
            return
        
        # 检查权限
        if not PermissionChecker.can_manage_role(self.current_user.role, user.role):
            print(f"\n✗ 您没有权限编辑此用户")
            self.wait_enter()
            return
        
        self.clear_screen()
        self.print_header(f"编辑用户: {user.username}")
        print("(直接按回车保留当前值)\n")
        
        new_display_name = self.get_input("显示名称", user.display_name)
        new_email = self.get_input("邮箱", user.email or "")
        
        # 角色编辑（需要额外权限检查）
        if self.current_user.role == Role.SUPER_ADMIN:
            print(f"\n当前角色: {user.role.value}")
            if self.confirm("是否修改角色？"):
                roles = [Role.SUPER_ADMIN, Role.ADMIN, Role.OPERATOR, Role.VIEWER, Role.GUEST]
                for i, role in enumerate(roles, 1):
                    print(f"  {i}. {role.value}")
                
                role_choice = self.get_choice("选择新角色: ", [str(i) for i in range(1, len(roles) + 1)])
                new_role = roles[int(role_choice) - 1]
                
                success = self.user_manager.update_user(
                    user.id,
                    display_name=new_display_name,
                    email=new_email,
                    role=new_role
                )
            else:
                success = self.user_manager.update_user(
                    user.id,
                    display_name=new_display_name,
                    email=new_email
                )
        else:
            success = self.user_manager.update_user(
                user.id,
                display_name=new_display_name,
                email=new_email
            )
        
        if success:
            print(f"\n✓ 用户信息已更新")
            self.logger.info(f"更新用户: {username}")
        else:
            print(f"\n✗ 更新失败")
        
        self.wait_enter()
    
    def delete_user(self, users: List[User]) -> None:
        """
        删除用户
        """
        username = self.get_input("请输入要删除的用户名", required=True)
        user = self.user_manager.get_user_by_username(username)
        
        if not user:
            print(f"\n✗ 用户不存在: {username}")
            self.wait_enter()
            return
        
        # 不能删除自己
        if user.id == self.current_user.id:
            print(f"\n✗ 不能删除当前登录的用户")
            self.wait_enter()
            return
        
        # 检查权限
        if not PermissionChecker.can_manage_role(self.current_user.role, user.role):
            print(f"\n✗ 您没有权限删除此用户")
            self.wait_enter()
            return
        
        if self.confirm(f"确定要删除用户 '{username}' 吗？此操作不可恢复！"):
            success = self.user_manager.delete_user(user.id)
            if success:
                print(f"\n✓ 用户已删除: {username}")
                self.logger.info(f"删除用户: {username}")
            else:
                print(f"\n✗ 删除失败（可能是最后一个超级管理员）")
        
        self.wait_enter()
    
    # ==================== 主菜单 ====================
    
    def main_menu(self) -> None:
        """
        主菜单
        """
        while self.is_running:
            self.clear_screen()
            self.print_header("智能邮件批量发送与监控系统")
            
            if not self.current_user:
                print("\n请先登录系统\n")
                self.print_menu([
                    ('1', '用户登录'),
                    ('0', '退出系统')
                ])
                
                choice = self.get_choice("请选择: ", ['1', '0'])
                
                if choice == '0':
                    self.is_running = False
                elif choice == '1':
                    self.login()
            else:
                print(f"\n欢迎使用，{self.current_user.display_name}")
                print(f"角色: {self.current_user.role.value}")
                
                print("\n主菜单:")
                menu_items = []
                
                if self.current_user.has_permission(Permission.CONFIG_VIEW):
                    menu_items.append(('1', '配置管理'))
                if self.current_user.has_permission(Permission.RECIPIENT_VIEW):
                    menu_items.append(('2', '收件人管理'))
                if self.current_user.has_permission(Permission.TEMPLATE_VIEW):
                    menu_items.append(('3', '模板管理'))
                if self.current_user.has_permission(Permission.EMAIL_SEND):
                    menu_items.append(('4', '邮件发送'))
                if self.current_user.has_permission(Permission.STATISTICS_VIEW):
                    menu_items.append(('5', '统计分析'))
                if self.current_user.has_permission(Permission.MONITOR_VIEW):
                    menu_items.append(('6', '追踪服务器'))
                if self.current_user.has_permission(Permission.USER_VIEW):
                    menu_items.append(('7', '用户管理'))
                
                menu_items.append(('8', '修改密码'))
                menu_items.append(('9', '退出登录'))
                menu_items.append(('0', '退出系统'))
                
                self.print_menu(menu_items)
                
                choice = self.get_choice("请选择: ", [str(i) for i in range(10)] + ['0'])
                
                if choice == '0':
                    self.is_running = False
                elif choice == '1' and self.current_user.has_permission(Permission.CONFIG_VIEW):
                    self.manage_config()
                elif choice == '2' and self.current_user.has_permission(Permission.RECIPIENT_VIEW):
                    self.manage_recipients()
                elif choice == '3' and self.current_user.has_permission(Permission.TEMPLATE_VIEW):
                    self.manage_templates()
                elif choice == '4' and self.current_user.has_permission(Permission.EMAIL_SEND):
                    self.send_emails()
                elif choice == '5' and self.current_user.has_permission(Permission.STATISTICS_VIEW):
                    self.view_statistics()
                elif choice == '6' and self.current_user.has_permission(Permission.MONITOR_VIEW):
                    self.manage_tracking_server()
                elif choice == '7' and self.current_user.has_permission(Permission.USER_VIEW):
                    self.manage_users()
                elif choice == '8':
                    self.change_password()
                elif choice == '9':
                    self.logout()
                    self.wait_enter()
    
    def run(self) -> None:
        """
        运行CLI
        """
        try:
            self.main_menu()
        except KeyboardInterrupt:
            print("\n\n程序被用户中断")
        except Exception as e:
            self.logger.critical(f"系统异常: {e}")
            print(f"\n系统发生错误: {e}")
        finally:
            print("\n感谢使用智能邮件批量发送与监控系统！")
            print("再见！")


def main():
    """
    程序入口函数
    """
    cli = EmailSystemCLI()
    cli.run()


if __name__ == "__main__":
    main()
