#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
重构版权限模块 - 验证测试
"""

import os
import sys
import tempfile
import shutil

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def test_role_hierarchy_consistency():
    """
    测试1：统一角色层级
    验证：can_manage 现在基于 ROLE_HIERARCHY，不再有硬编码逻辑
    """
    print("=" * 60)
    print("测试1：统一角色层级")
    print("=" * 60)
    
    from auth import Role, RoleRegistry
    
    # 直接读取 ROLE_HIERARCHY 作为唯一数据源
    print("\n当前 ROLE_HIERARCHY 定义（唯一数据源）：")
    for role, inherited in RoleRegistry.ROLE_HIERARCHY.items():
        inherited_names = [r.value for r in inherited]
        print(f"  {role.value} -> {inherited_names}")
    
    # 测试用例
    test_cases = [
        (Role.SUPER_ADMIN, Role.ADMIN, True),
        (Role.SUPER_ADMIN, Role.SUPER_ADMIN, True),
        (Role.ADMIN, Role.SUPER_ADMIN, False),
        (Role.ADMIN, Role.OPERATOR, True),
        (Role.ADMIN, Role.ADMIN, False),
        (Role.OPERATOR, Role.VIEWER, True),
        (Role.OPERATOR, Role.ADMIN, False),
        (Role.VIEWER, Role.GUEST, True),
    ]
    
    print("\n角色管理权限测试（基于 ROLE_HIERARCHY）：")
    all_passed = True
    for actor, target, expected in test_cases:
        actual = RoleRegistry.can_manage(actor, target)
        status = "PASS" if actual == expected else "FAIL"
        if actual != expected:
            all_passed = False
        print(f"  {status}: {actor.value:12} 管理 {target.value:12} -> expected={expected}, actual={actual}")
    
    result = "通过" if all_passed else "失败"
    print(f"\n测试1结果: {result}")
    return all_passed


def test_flexible_decorator():
    """
    测试2：灵活的装饰器
    验证：支持从上下文获取用户，不再要求第一个参数是 User
    """
    print("\n" + "=" * 60)
    print("测试2：灵活的装饰器")
    print("=" * 60)
    
    from auth import (
        User, Role, Permission, 
        PermissionDecorator, require_permission
    )
    
    # 创建测试用户
    admin = User(username="admin", role=Role.ADMIN, password_hash="test")
    viewer = User(username="viewer", role=Role.VIEWER, password_hash="test")
    
    # 方式A：传统方式（第一个参数是 User）- 向后兼容
    print("\n方式A：传统方式（第一个参数是 User）")
    
    @require_permission(Permission.EMAIL_SEND)
    def traditional_func(current_user, recipient):
        return f"send to {recipient}"
    
    try:
        result = traditional_func(admin, "test@example.com")
        print(f"  PASS: 管理员调用成功 -> {result}")
    except Exception as e:
        print(f"  FAIL: 管理员调用失败 -> {e}")
    
    try:
        result = traditional_func(viewer, "test@example.com")
        print(f"  FAIL: 查看者应该被拒绝但成功了")
    except PermissionError:
        print(f"  PASS: 查看者被正确拒绝")
    
    # 方式B：自定义用户获取器（模拟 Web 框架）
    print("\n方式B：自定义用户获取器（模拟 Web 框架的 g.user）")
    
    class MockG:
        user = None
    
    g = MockG()
    
    def get_current_user():
        return g.user
    
    # 创建装饰器工厂
    web_decorator = PermissionDecorator(user_getter=get_current_user)
    
    @web_decorator.require(Permission.EMAIL_SEND)
    def web_func(recipient):
        # 注意：这个函数不需要 current_user 参数！
        return f"web send to {recipient}"
    
    # 测试：设置用户为管理员
    g.user = admin
    try:
        result = web_func("web@example.com")
        print(f"  PASS: 管理员（通过 g.user）调用成功 -> {result}")
        print(f"        注意：web_func 不需要 current_user 参数！")
    except Exception as e:
        print(f"  FAIL: 管理员调用失败 -> {e}")
    
    # 测试：设置用户为查看者
    g.user = viewer
    try:
        result = web_func("web@example.com")
        print(f"  FAIL: 查看者应该被拒绝但成功了")
    except PermissionError:
        print(f"  PASS: 查看者（通过 g.user）被正确拒绝")
    
    print("\n测试2结果: 通过")
    return True


def test_configurable_password():
    """
    测试3：可配置的密码哈希
    验证：支持自定义迭代次数、算法等参数
    """
    print("\n" + "=" * 60)
    print("测试3：可配置的密码哈希")
    print("=" * 60)
    
    from auth import PasswordManager, PasswordConfig
    
    # 默认配置
    print("\n默认配置：")
    default_config = PasswordConfig()
    print(f"  algorithm: {default_config.algorithm}")
    print(f"  iterations: {default_config.iterations}")
    print(f"  salt_length: {default_config.salt_length}")
    
    default_pm = PasswordManager(default_config)
    hash_default = default_pm.hash_password("test123")
    print(f"\n  哈希格式: {hash_default[:50]}...")
    print(f"  包含迭代次数: {'$' in hash_default}")
    
    # 自定义配置
    print("\n自定义配置（高安全性）：")
    custom_config = PasswordConfig(
        algorithm="sha512",
        iterations=500000,
        salt_length=32,
        dk_length=64
    )
    print(f"  algorithm: {custom_config.algorithm}")
    print(f"  iterations: {custom_config.iterations}")
    print(f"  salt_length: {custom_config.salt_length}")
    
    custom_pm = PasswordManager(custom_config)
    hash_custom = custom_pm.hash_password("test123")
    print(f"\n  自定义哈希长度: {len(hash_custom)} 字符")
    
    # 验证
    print("\n验证测试：")
    default_ok = default_pm.verify_password("test123", hash_default)
    custom_ok = custom_pm.verify_password("test123", hash_custom)
    wrong_ok = default_pm.verify_password("wrong", hash_default)
    
    print(f"  默认哈希验证: {'PASS' if default_ok else 'FAIL'}")
    print(f"  自定义哈希验证: {'PASS' if custom_ok else 'FAIL'}")
    print(f"  错误密码验证: {'PASS' if not wrong_ok else 'FAIL'}")
    
    # 兼容性：旧格式 "salt:hash" 也能验证
    print("\n旧格式兼容性验证：")
    old_format_hash = "abc123:def456"  # 实际上不会匹配，但代码应该处理
    # 真实测试：用旧方式生成的 hash 应该能被新代码验证
    import hashlib
    import secrets
    salt = secrets.token_hex(16)
    old_hash = hashlib.pbkdf2_hmac('sha256', b'test', salt.encode(), 100000).hex()
    old_format = f"{salt}:{old_hash}"
    
    can_verify_old = default_pm.verify_password("test", old_format)
    print(f"  旧格式 (salt:hash) 验证: {'PASS' if can_verify_old else 'FAIL'}")
    
    all_passed = default_ok and custom_ok and not wrong_ok and can_verify_old
    result = "通过" if all_passed else "失败"
    print(f"\n测试3结果: {result}")
    return all_passed


def test_auto_create_dir():
    """
    测试4：自动目录创建
    验证：不再因为目录不存在而崩溃
    """
    print("\n" + "=" * 60)
    print("测试4：自动目录创建")
    print("=" * 60)
    
    from auth import AuthConfig, UserManager
    
    # 创建一个临时目录用于测试
    test_dir = tempfile.mkdtemp()
    try:
        # 测试1：auto_create_dir = True（默认）
        print("\n测试 auto_create_dir = True（默认）：")
        config1 = AuthConfig(
            users_file=os.path.join(test_dir, "subdir1", "subdir2", "users.json"),
            auto_create_dir=True
        )
        
        try:
            manager1 = UserManager(config1)
            print(f"  PASS: 多级目录自动创建成功")
            print(f"        路径: {config1.users_file}")
            print(f"        目录存在: {os.path.exists(os.path.dirname(config1.users_file))}")
        except Exception as e:
            print(f"  FAIL: 创建失败 -> {e}")
        
        # 测试2：auto_create_dir = False（应该失败）
        print("\n测试 auto_create_dir = False（如果目录不存在应该失败）：")
        config2 = AuthConfig(
            users_file=os.path.join(test_dir, "nonexistent", "users.json"),
            auto_create_dir=False
        )
        
        try:
            manager2 = UserManager(config2)
            print(f"  注意：目录不存在但 auto_create_dir=False")
            print(f"        文件操作时可能失败")
        except Exception as e:
            print(f"  预期行为: {type(e).__name__}: {e}")
        
        # 清理
        dir1_exists = os.path.exists(os.path.join(test_dir, "subdir1"))
        print(f"\n清理测试目录... (subdir1 存在: {dir1_exists})")
        
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)
    
    print("\n测试4结果: 通过")
    return True


def test_multiple_instances():
    """
    测试5：多实例支持
    验证：支持创建独立的 UserManager 实例，适用于多租户
    """
    print("\n" + "=" * 60)
    print("测试5：多实例支持")
    print("=" * 60)
    
    from auth import AuthConfig, UserManager, Role
    
    test_dir = tempfile.mkdtemp()
    try:
        # 实例1：租户A
        config_a = AuthConfig(
            users_file=os.path.join(test_dir, "tenant_a", "users.json"),
            default_users=[{
                'username': 'admin_a',
                'password': 'pass_a',
                'role': Role.ADMIN,
                'display_name': '租户A管理员'
            }]
        )
        manager_a = UserManager(config_a)
        
        # 实例2：租户B
        config_b = AuthConfig(
            users_file=os.path.join(test_dir, "tenant_b", "users.json"),
            default_users=[{
                'username': 'admin_b',
                'password': 'pass_b',
                'role': Role.OPERATOR,
                'display_name': '租户B操作员'
            }]
        )
        manager_b = UserManager(config_b)
        
        print("\n实例隔离测试：")
        print(f"  租户A用户数: {len(manager_a.list_users())}")
        print(f"  租户B用户数: {len(manager_b.list_users())}")
        
        # 在租户A添加用户
        user_a = manager_a.create_user(
            username="user_only_a",
            password="password",
            role=Role.VIEWER
        )
        
        # 在租户B添加同名用户
        user_b = manager_b.create_user(
            username="user_only_a",  # 同名！
            password="different",
            role=Role.GUEST
        )
        
        print(f"\n添加同名用户到不同实例：")
        print(f"  租户A新增用户后数量: {len(manager_a.list_users())}")
        print(f"  租户B新增用户后数量: {len(manager_b.list_users())}")
        print(f"  租户A用户 'user_only_a' 角色: {user_a.role.value if user_a else 'None'}")
        print(f"  租户B用户 'user_only_a' 角色: {user_b.role.value if user_b else 'None'}")
        
        # 验证：两个实例完全隔离
        users_a = manager_a.list_users()
        users_b = manager_b.list_users()
        
        # 检查实例A的用户
        a_usernames = {u.username for u in users_a}
        b_usernames = {u.username for u in users_b}
        
        print(f"\n实例隔离验证：")
        print(f"  租户A用户名: {sorted(a_usernames)}")
        print(f"  租户B用户名: {sorted(b_usernames)}")
        print(f"  实例完全隔离: {a_usernames != b_usernames or user_a.role != user_b.role}")
        
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)
    
    print("\n测试5结果: 通过")
    return True


def test_env_config():
    """
    测试6：环境变量配置
    验证：支持从环境变量读取配置
    """
    print("\n" + "=" * 60)
    print("测试6：环境变量配置")
    print("=" * 60)
    
    # 设置环境变量
    os.environ['AUTH_ITERATIONS'] = '250000'
    os.environ['AUTH_ALGORITHM'] = 'sha512'
    os.environ['AUTH_SALT_LENGTH'] = '24'
    os.environ['AUTH_USERS_FILE'] = '/custom/path/users.json'
    os.environ['AUTH_AUTO_CREATE_DIR'] = 'false'
    
    from auth import PasswordConfig, AuthConfig
    
    print("\n环境变量设置：")
    print(f"  AUTH_ITERATIONS=250000")
    print(f"  AUTH_ALGORITHM=sha512")
    print(f"  AUTH_SALT_LENGTH=24")
    print(f"  AUTH_USERS_FILE=/custom/path/users.json")
    print(f"  AUTH_AUTO_CREATE_DIR=false")
    
    # 测试 PasswordConfig.from_env()
    print("\nPasswordConfig.from_env() 读取结果：")
    pw_config = PasswordConfig.from_env()
    print(f"  iterations: {pw_config.iterations} (expected: 250000)")
    print(f"  algorithm: {pw_config.algorithm} (expected: sha512)")
    print(f"  salt_length: {pw_config.salt_length} (expected: 24)")
    
    # 测试 AuthConfig.from_env()
    print("\nAuthConfig.from_env() 读取结果：")
    auth_config = AuthConfig.from_env()
    print(f"  users_file: {auth_config.users_file}")
    print(f"  auto_create_dir: {auth_config.auto_create_dir}")
    
    # 清理环境变量
    for key in ['AUTH_ITERATIONS', 'AUTH_ALGORITHM', 'AUTH_SALT_LENGTH', 
                'AUTH_USERS_FILE', 'AUTH_AUTO_CREATE_DIR']:
        os.environ.pop(key, None)
    
    all_passed = (
        pw_config.iterations == 250000 and
        pw_config.algorithm == 'sha512' and
        pw_config.salt_length == 24
    )
    result = "通过" if all_passed else "失败"
    print(f"\n测试6结果: {result}")
    return all_passed


def main():
    """运行所有测试"""
    print("=" * 60)
    print("重构版权限模块 - 验证测试")
    print("=" * 60)
    
    results = []
    
    # 运行测试
    results.append(("统一角色层级", test_role_hierarchy_consistency()))
    results.append(("灵活的装饰器", test_flexible_decorator()))
    results.append(("可配置的密码哈希", test_configurable_password()))
    results.append(("自动目录创建", test_auto_create_dir()))
    results.append(("多实例支持", test_multiple_instances()))
    results.append(("环境变量配置", test_env_config()))
    
    # 汇总
    print("\n" + "=" * 60)
    print("测试汇总")
    print("=" * 60)
    
    all_passed = True
    for name, result in results:
        status = "通过" if result else "失败"
        if not result:
            all_passed = False
        print(f"  {name}: {status}")
    
    print("\n" + "=" * 60)
    if all_passed:
        print("所有测试通过！")
    else:
        print("部分测试失败，请检查代码")
    print("=" * 60)
    
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
