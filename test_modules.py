#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
系统模块测试脚本
测试所有模块是否能正确导入和基本功能
"""

import sys
import os

# 添加当前目录到Python路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def test_imports():
    """测试模块导入"""
    print("=" * 50)
    print("测试模块导入")
    print("=" * 50)
    
    errors = []
    
    # 测试config
    try:
        from config import ConfigManager, get_config_manager
        print("[OK] config.py 导入成功")
    except Exception as e:
        print("[ERROR] config.py 导入失败:", e)
        errors.append(('config', e))
    
    # 测试models
    try:
        from models import Recipient, EmailTemplate, EmailTask, SendBatch, SendStatus
        print("[OK] models.py 导入成功")
    except Exception as e:
        print("[ERROR] models.py 导入失败:", e)
        errors.append(('models', e))
    
    # 测试recipient
    try:
        from recipient import RecipientManager, RecipientImporter, EmailValidator
        print("[OK] recipient.py 导入成功")
    except Exception as e:
        print("[ERROR] recipient.py 导入失败:", e)
        errors.append(('recipient', e))
    
    # 测试template
    try:
        from template import TemplateManager, TemplateParser
        print("[OK] template.py 导入成功")
    except Exception as e:
        print("[ERROR] template.py 导入失败:", e)
        errors.append(('template', e))
    
    # 测试sender
    try:
        from sender import EmailSender, BatchEmailSender, create_email_task
        print("[OK] sender.py 导入成功")
    except Exception as e:
        print("[ERROR] sender.py 导入失败:", e)
        errors.append(('sender', e))
    
    # 测试monitor
    try:
        from monitor import Logger, ProgressMonitor, StatisticsAnalyzer
        print("[OK] monitor.py 导入成功")
    except Exception as e:
        print("[ERROR] monitor.py 导入失败:", e)
        errors.append(('monitor', e))
    
    # 测试auth
    try:
        from auth import UserManager, Role, Permission, PermissionChecker
        print("[OK] auth.py 导入成功")
    except Exception as e:
        print("[ERROR] auth.py 导入失败:", e)
        errors.append(('auth', e))
    
    return errors


def test_basic_functionality():
    """测试基本功能"""
    print("\n" + "=" * 50)
    print("测试基本功能")
    print("=" * 50)
    
    errors = []
    
    # 测试数据模型
    try:
        from models import Recipient, EmailTemplate, EmailTask, SendStatus
        
        # 创建收件人
        recipient = Recipient(
            email="test@example.com",
            name="测试用户",
            company="测试公司"
        )
        print(f"[OK] 创建收件人: {recipient.email}")
        print(f"     有效: {recipient.is_valid()}")
        
        # 创建模板
        template = EmailTemplate(
            name="测试模板",
            subject="欢迎 {{name}}",
            html_content="<h1>你好 {{name}}</h1>",
            variables=["name"]
        )
        print(f"[OK] 创建模板: {template.name}")
        print(f"     有效: {template.is_valid()}")
        print(f"     变量: {template.variables}")
        
        # 创建任务
        task = EmailTask(
            recipient=recipient,
            template=template,
            max_retries=3
        )
        print(f"[OK] 创建邮件任务")
        print(f"     初始状态: {task.send_status.value}")
        
        # 测试状态变更
        task.mark_retrying()
        print(f"     重试后状态: {task.send_status.value}")
        
        task.mark_sent()
        print(f"     发送成功状态: {task.send_status.value}")
        
    except Exception as e:
        print("[ERROR] 数据模型测试失败:", e)
        errors.append(('models_test', e))
    
    # 测试权限系统
    try:
        from auth import Role, Permission, PermissionChecker
        
        print(f"\n[OK] 权限系统测试:")
        
        # 测试权限检查
        has_perm = PermissionChecker.has_permission(Role.SUPER_ADMIN, Permission.EMAIL_SEND)
        print(f"     超级管理员发送权限: {has_perm}")
        
        has_perm = PermissionChecker.has_permission(Role.VIEWER, Permission.EMAIL_SEND)
        print(f"     查看者发送权限: {has_perm}")
        
        # 获取角色权限
        admin_perms = PermissionChecker.get_role_permissions(Role.ADMIN)
        print(f"     管理员权限数量: {len(admin_perms)}")
        
    except Exception as e:
        print("[ERROR] 权限系统测试失败:", e)
        errors.append(('auth_test', e))
    
    # 测试模板解析
    try:
        from template import TemplateParser
        
        print(f"\n[OK] 模板解析测试:")
        
        parser = TemplateParser()
        
        # 测试变量提取
        test_content = "Hello {{name}}, your email is ${email}."
        variables = parser.extract_variables(test_content)
        print(f"     提取变量: {variables}")
        
        # 测试渲染
        test_vars = {'name': '张三', 'email': 'zhangsan@example.com'}
        rendered = parser.render(test_content, test_vars)
        print(f"     渲染结果: {rendered}")
        
    except Exception as e:
        print("[ERROR] 模板解析测试失败:", e)
        errors.append(('template_test', e))
    
    # 测试邮箱验证
    try:
        from recipient import EmailValidator
        
        print(f"\n[OK] 邮箱验证测试:")
        
        test_emails = [
            ("valid@example.com", True),
            ("invalid-email", False),
            ("user@localhost", False),
            ("test@tempmail.com", True),  # 格式有效但是临时邮箱
        ]
        
        for email, expected_valid in test_emails:
            result = EmailValidator.validate(email, check_temp=False)
            status = "OK" if result['valid'] == expected_valid else "UNEXPECTED"
            print(f"     [{status}] {email}: valid={result['valid']}")
        
    except Exception as e:
        print("[ERROR] 邮箱验证测试失败:", e)
        errors.append(('email_validator_test', e))
    
    return errors


def test_config_management():
    """测试配置管理"""
    print("\n" + "=" * 50)
    print("测试配置管理")
    print("=" * 50)
    
    errors = []
    
    try:
        from config import ConfigManager, get_config_manager
        
        config_manager = get_config_manager()
        
        print(f"[OK] 配置管理器创建成功")
        print(f"     配置文件路径: {config_manager.config_path}")
        
        # 检查配置有效性
        validation = config_manager.validate_email_config()
        print(f"\n     邮件配置验证:")
        for key, valid in validation.items():
            status = "配置" if valid else "未配置"
            print(f"       {key}: {status}")
        
        # 创建示例配置
        config_manager.create_example_config()
        print(f"\n[OK] 示例配置已创建: {config_manager.DEFAULT_CONFIG_EXAMPLE_PATH}")
        
    except Exception as e:
        print("[ERROR] 配置管理测试失败:", e)
        errors.append(('config_test', e))
    
    return errors


def main():
    """主测试函数"""
    print("=" * 50)
    print("智能邮件批量发送系统 - 模块测试")
    print(f"Python版本: {sys.version}")
    print("=" * 50)
    
    all_errors = []
    
    # 测试导入
    errors = test_imports()
    all_errors.extend(errors)
    
    # 测试基本功能
    errors = test_basic_functionality()
    all_errors.extend(errors)
    
    # 测试配置管理
    errors = test_config_management()
    all_errors.extend(errors)
    
    # 总结
    print("\n" + "=" * 50)
    print("测试总结")
    print("=" * 50)
    
    if all_errors:
        print(f"发现 {len(all_errors)} 个错误:")
        for module, error in all_errors:
            print(f"  - {module}: {error}")
        return 1
    else:
        print("所有测试通过！")
        print("\n下一步操作建议:")
        print("  1. 运行 python main.py 启动系统")
        print("  2. 使用默认账户 admin / admin123 登录")
        print("  3. 在配置管理中设置SMTP服务器信息")
        print("  4. 导入收件人或手动添加")
        print("  5. 创建邮件模板")
        print("  6. 开始批量发送")
        return 0


if __name__ == "__main__":
    sys.exit(main())
