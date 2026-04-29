#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能邮件批量发送与监控系统 - 权限管理模块
定义用户角色、权限体系和权限检查功能
支持RBAC（基于角色的访问控制）模型
"""

import json
import hashlib
import secrets
from datetime import datetime
from enum import Enum, auto
from typing import Dict, Any, List, Optional, Set
from dataclasses import dataclass, field, asdict
from pathlib import Path
from functools import wraps


class Permission(Enum):
    """
    权限枚举
    定义系统中所有可用的权限
    """
    
    # 收件人管理权限
    RECIPIENT_VIEW = "recipient:view"
    RECIPIENT_CREATE = "recipient:create"
    RECIPIENT_EDIT = "recipient:edit"
    RECIPIENT_DELETE = "recipient:delete"
    RECIPIENT_IMPORT = "recipient:import"
    RECIPIENT_EXPORT = "recipient:export"
    
    # 模板管理权限
    TEMPLATE_VIEW = "template:view"
    TEMPLATE_CREATE = "template:create"
    TEMPLATE_EDIT = "template:edit"
    TEMPLATE_DELETE = "template:delete"
    
    # 邮件发送权限
    EMAIL_SEND = "email:send"
    EMAIL_SEND_BATCH = "email:send_batch"
    EMAIL_CANCEL = "email:cancel"
    
    # 监控和查看权限
    MONITOR_VIEW = "monitor:view"
    LOGS_VIEW = "logs:view"
    STATISTICS_VIEW = "statistics:view"
    
    # 配置管理权限
    CONFIG_VIEW = "config:view"
    CONFIG_EDIT = "config:edit"
    
    # 用户管理权限
    USER_VIEW = "user:view"
    USER_CREATE = "user:create"
    USER_EDIT = "user:edit"
    USER_DELETE = "user:delete"
    
    # 系统管理权限
    SYSTEM_ADMIN = "system:admin"


class Role(Enum):
    """
    角色枚举
    定义系统中的用户角色
    """
    
    SUPER_ADMIN = "super_admin"
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"
    GUEST = "guest"


# 角色-权限映射
ROLE_PERMISSIONS: Dict[Role, Set[Permission]] = {
    Role.SUPER_ADMIN: {
        # 超级管理员拥有所有权限
        Permission.RECIPIENT_VIEW,
        Permission.RECIPIENT_CREATE,
        Permission.RECIPIENT_EDIT,
        Permission.RECIPIENT_DELETE,
        Permission.RECIPIENT_IMPORT,
        Permission.RECIPIENT_EXPORT,
        Permission.TEMPLATE_VIEW,
        Permission.TEMPLATE_CREATE,
        Permission.TEMPLATE_EDIT,
        Permission.TEMPLATE_DELETE,
        Permission.EMAIL_SEND,
        Permission.EMAIL_SEND_BATCH,
        Permission.EMAIL_CANCEL,
        Permission.MONITOR_VIEW,
        Permission.LOGS_VIEW,
        Permission.STATISTICS_VIEW,
        Permission.CONFIG_VIEW,
        Permission.CONFIG_EDIT,
        Permission.USER_VIEW,
        Permission.USER_CREATE,
        Permission.USER_EDIT,
        Permission.USER_DELETE,
        Permission.SYSTEM_ADMIN,
    },
    
    Role.ADMIN: {
        # 管理员拥有大部分权限，但不能管理系统级配置和其他管理员
        Permission.RECIPIENT_VIEW,
        Permission.RECIPIENT_CREATE,
        Permission.RECIPIENT_EDIT,
        Permission.RECIPIENT_DELETE,
        Permission.RECIPIENT_IMPORT,
        Permission.RECIPIENT_EXPORT,
        Permission.TEMPLATE_VIEW,
        Permission.TEMPLATE_CREATE,
        Permission.TEMPLATE_EDIT,
        Permission.TEMPLATE_DELETE,
        Permission.EMAIL_SEND,
        Permission.EMAIL_SEND_BATCH,
        Permission.EMAIL_CANCEL,
        Permission.MONITOR_VIEW,
        Permission.LOGS_VIEW,
        Permission.STATISTICS_VIEW,
        Permission.CONFIG_VIEW,
        Permission.USER_VIEW,
    },
    
    Role.OPERATOR: {
        # 操作员可以管理收件人和发送邮件
        Permission.RECIPIENT_VIEW,
        Permission.RECIPIENT_CREATE,
        Permission.RECIPIENT_EDIT,
        Permission.RECIPIENT_IMPORT,
        Permission.RECIPIENT_EXPORT,
        Permission.TEMPLATE_VIEW,
        Permission.EMAIL_SEND,
        Permission.EMAIL_SEND_BATCH,
        Permission.MONITOR_VIEW,
        Permission.LOGS_VIEW,
        Permission.STATISTICS_VIEW,
    },
    
    Role.VIEWER: {
        # 查看者只能查看数据，不能修改或发送
        Permission.RECIPIENT_VIEW,
        Permission.TEMPLATE_VIEW,
        Permission.MONITOR_VIEW,
        Permission.LOGS_VIEW,
        Permission.STATISTICS_VIEW,
    },
    
    Role.GUEST: {
        # 访客只有最基本的查看权限
        Permission.MONITOR_VIEW,
    },
}


# 角色层级（用于权限继承检查）
ROLE_HIERARCHY = {
    Role.SUPER_ADMIN: [Role.ADMIN, Role.OPERATOR, Role.VIEWER, Role.GUEST],
    Role.ADMIN: [Role.OPERATOR, Role.VIEWER, Role.GUEST],
    Role.OPERATOR: [Role.VIEWER, Role.GUEST],
    Role.VIEWER: [Role.GUEST],
    Role.GUEST: [],
}


@dataclass
class User:
    """
    用户数据类
    """
    username: str
    role: Role
    email: str = ""
    display_name: str = ""
    is_active: bool = True
    last_login: Optional[datetime] = None
    created_at: datetime = field(default_factory=datetime.now)
    password_hash: str = ""
    id: str = field(default_factory=lambda: secrets.token_hex(8))
    
    def to_dict(self) -> Dict[str, Any]:
        """
        转换为字典格式
        
        Returns:
            包含用户数据的字典
        """
        data = asdict(self)
        data['role'] = self.role.value
        data['created_at'] = self.created_at.isoformat()
        data['last_login'] = self.last_login.isoformat() if self.last_login else None
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'User':
        """
        从字典创建用户实例
        
        Args:
            data: 包含用户数据的字典
            
        Returns:
            用户实例
        """
        # 处理角色
        if 'role' in data:
            if isinstance(data['role'], str):
                try:
                    data['role'] = Role(data['role'])
                except ValueError:
                    data['role'] = Role.GUEST
        
        # 处理日期时间
        for field_name in ['created_at', 'last_login']:
            if field_name in data and data[field_name] and isinstance(data[field_name], str):
                data[field_name] = datetime.fromisoformat(data[field_name])
        
        # 移除不在数据类字段中的键
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered_data = {k: v for k, v in data.items() if k in valid_fields}
        
        return cls(**filtered_data)
    
    def has_permission(self, permission: Permission) -> bool:
        """
        检查用户是否有指定权限
        
        Args:
            permission: 要检查的权限
            
        Returns:
            True如果有权限，否则False
        """
        return PermissionChecker.has_permission(self.role, permission)
    
    def get_permissions(self) -> Set[Permission]:
        """
        获取用户的所有权限
        
        Returns:
            权限集合
        """
        return PermissionChecker.get_role_permissions(self.role)


class PasswordManager:
    """
    密码管理器类
    负责密码的哈希和验证
    """
    
    @staticmethod
    def hash_password(password: str, salt: str = None) -> str:
        """
        哈希密码
        
        Args:
            password: 明文密码
            salt: 可选的盐值
            
        Returns:
            哈希后的密码字符串（格式：salt:hash）
        """
        if not salt:
            salt = secrets.token_hex(16)
        
        # 使用PBKDF2进行密码哈希
        password_hash = hashlib.pbkdf2_hmac(
            'sha256',
            password.encode('utf-8'),
            salt.encode('utf-8'),
            100000
        ).hex()
        
        return f"{salt}:{password_hash}"
    
    @staticmethod
    def verify_password(password: str, stored_hash: str) -> bool:
        """
        验证密码
        
        Args:
            password: 明文密码
            stored_hash: 存储的哈希（格式：salt:hash）
            
        Returns:
            True如果密码匹配
        """
        if not stored_hash or ':' not in stored_hash:
            return False
        
        try:
            salt, _ = stored_hash.split(':', 1)
            computed_hash = PasswordManager.hash_password(password, salt)
            return secrets.compare_digest(computed_hash, stored_hash)
        except Exception:
            return False


class PermissionChecker:
    """
    权限检查器类
    提供权限检查的静态方法
    """
    
    @staticmethod
    def has_permission(role: Role, permission: Permission) -> bool:
        """
        检查角色是否有指定权限
        
        Args:
            role: 用户角色
            permission: 要检查的权限
            
        Returns:
            True如果有权限
        """
        # 获取角色直接拥有的权限
        direct_permissions = ROLE_PERMISSIONS.get(role, set())
        
        if permission in direct_permissions:
            return True
        
        # 超级管理员拥有所有权限
        if role == Role.SUPER_ADMIN:
            return True
        
        # 检查是否继承了权限
        inherited_roles = ROLE_HIERARCHY.get(role, [])
        for inherited_role in inherited_roles:
            inherited_permissions = ROLE_PERMISSIONS.get(inherited_role, set())
            if permission in inherited_permissions:
                return True
        
        return False
    
    @staticmethod
    def get_role_permissions(role: Role) -> Set[Permission]:
        """
        获取角色的所有权限（包括继承的）
        
        Args:
            role: 用户角色
            
        Returns:
            权限集合
        """
        permissions = set(ROLE_PERMISSIONS.get(role, set()))
        
        # 添加继承的权限
        inherited_roles = ROLE_HIERARCHY.get(role, [])
        for inherited_role in inherited_roles:
            permissions.update(ROLE_PERMISSIONS.get(inherited_role, set()))
        
        return permissions
    
    @staticmethod
    def can_manage_role(actor_role: Role, target_role: Role) -> bool:
        """
        检查一个角色是否可以管理另一个角色
        
        Args:
            actor_role: 执行者角色
            target_role: 目标角色
            
        Returns:
            True如果可以管理
        """
        # 超级管理员可以管理所有角色
        if actor_role == Role.SUPER_ADMIN:
            return True
        
        # 管理员不能管理超级管理员
        if target_role == Role.SUPER_ADMIN:
            return False
        
        # 检查层级
        if actor_role == Role.ADMIN:
            # 管理员可以管理操作员、查看者、访客
            return target_role in [Role.OPERATOR, Role.VIEWER, Role.GUEST]
        
        if actor_role == Role.OPERATOR:
            # 操作员可以管理查看者、访客
            return target_role in [Role.VIEWER, Role.GUEST]
        
        # 其他角色不能管理任何角色
        return False


class UserManager:
    """
    用户管理器类
    负责用户的增删改查和认证
    """
    
    DEFAULT_USERS_FILE = "./data/users.json"
    
    def __init__(self, users_file: str = None):
        """
        初始化用户管理器
        
        Args:
            users_file: 用户数据文件路径
        """
        self.users_file = Path(users_file or self.DEFAULT_USERS_FILE)
        self.users: Dict[str, User] = {}  # 按ID索引
        self._users_by_username: Dict[str, User] = {}  # 按用户名索引
        self._load_users()
    
    def _load_users(self) -> None:
        """
        从文件加载用户
        """
        if not self.users_file.exists():
            # 创建默认用户
            self._create_default_users()
            return
        
        try:
            with open(self.users_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            for user_data in data:
                try:
                    user = User.from_dict(user_data)
                    self.users[user.id] = user
                    self._users_by_username[user.username] = user
                except Exception as e:
                    print(f"跳过无效的用户数据: {e}")
        
        except json.JSONDecodeError as e:
            print(f"用户文件格式错误: {e}")
            self._create_default_users()
        except Exception as e:
            print(f"加载用户失败: {e}")
            self._create_default_users()
    
    def _create_default_users(self) -> None:
        """
        创建默认用户
        """
        # 创建超级管理员（默认密码：admin123）
        admin_user = User(
            username="admin",
            role=Role.SUPER_ADMIN,
            email="admin@example.com",
            display_name="超级管理员",
            password_hash=PasswordManager.hash_password("admin123")
        )
        
        # 创建操作员（默认密码：operator123）
        operator_user = User(
            username="operator",
            role=Role.OPERATOR,
            email="operator@example.com",
            display_name="操作员",
            password_hash=PasswordManager.hash_password("operator123")
        )
        
        # 创建查看者（默认密码：viewer123）
        viewer_user = User(
            username="viewer",
            role=Role.VIEWER,
            email="viewer@example.com",
            display_name="查看者",
            password_hash=PasswordManager.hash_password("viewer123")
        )
        
        for user in [admin_user, operator_user, viewer_user]:
            self.users[user.id] = user
            self._users_by_username[user.username] = user
        
        self._save_users()
        print("已创建默认用户：")
        print("  - admin / admin123 (超级管理员)")
        print("  - operator / operator123 (操作员)")
        print("  - viewer / viewer123 (查看者)")
    
    def _save_users(self) -> None:
        """
        保存用户到文件
        """
        self.users_file.parent.mkdir(parents=True, exist_ok=True)
        
        data = [user.to_dict() for user in self.users.values()]
        
        with open(self.users_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
    
    def create_user(self, username: str, password: str, role: Role,
                    email: str = "", display_name: str = "") -> Optional[User]:
        """
        创建新用户
        
        Args:
            username: 用户名
            password: 明文密码
            role: 用户角色
            email: 邮箱
            display_name: 显示名称
            
        Returns:
            创建的用户实例，如果失败返回None
        """
        # 检查用户名是否已存在
        if username in self._users_by_username:
            return None
        
        # 验证密码强度
        if len(password) < 6:
            return None
        
        user = User(
            username=username,
            role=role,
            email=email,
            display_name=display_name or username,
            password_hash=PasswordManager.hash_password(password)
        )
        
        self.users[user.id] = user
        self._users_by_username[user.username] = user
        self._save_users()
        
        return user
    
    def get_user(self, user_id: str) -> Optional[User]:
        """
        根据ID获取用户
        
        Args:
            user_id: 用户ID
            
        Returns:
            用户实例，不存在返回None
        """
        return self.users.get(user_id)
    
    def get_user_by_username(self, username: str) -> Optional[User]:
        """
        根据用户名获取用户
        
        Args:
            username: 用户名
            
        Returns:
            用户实例，不存在返回None
        """
        return self._users_by_username.get(username)
    
    def list_users(self) -> List[User]:
        """
        列出所有用户
        
        Returns:
            用户列表
        """
        return list(self.users.values())
    
    def update_user(self, user_id: str, **kwargs) -> bool:
        """
        更新用户信息
        
        Args:
            user_id: 用户ID
            **kwargs: 要更新的字段
            
        Returns:
            True如果成功
        """
        user = self.users.get(user_id)
        if not user:
            return False
        
        allowed_fields = ['email', 'display_name', 'is_active', 'role']
        
        for key, value in kwargs.items():
            if key in allowed_fields:
                setattr(user, key, value)
        
        # 密码更新需要单独处理
        if 'password' in kwargs:
            password = kwargs['password']
            if len(password) >= 6:
                user.password_hash = PasswordManager.hash_password(password)
        
        self._save_users()
        return True
    
    def delete_user(self, user_id: str) -> bool:
        """
        删除用户
        
        Args:
            user_id: 用户ID
            
        Returns:
            True如果成功
        """
        user = self.users.get(user_id)
        if not user:
            return False
        
        # 不允许删除最后一个超级管理员
        if user.role == Role.SUPER_ADMIN:
            admin_count = sum(
                1 for u in self.users.values() 
                if u.role == Role.SUPER_ADMIN and u.is_active
            )
            if admin_count <= 1:
                return False
        
        del self.users[user_id]
        del self._users_by_username[user.username]
        self._save_users()
        
        return True
    
    def authenticate(self, username: str, password: str) -> Optional[User]:
        """
        认证用户
        
        Args:
            username: 用户名
            password: 密码
            
        Returns:
            用户实例，如果认证失败返回None
        """
        user = self._users_by_username.get(username)
        
        if not user:
            return None
        
        if not user.is_active:
            return None
        
        if not PasswordManager.verify_password(password, user.password_hash):
            return None
        
        # 更新最后登录时间
        user.last_login = datetime.now()
        self._save_users()
        
        return user
    
    def change_password(self, user_id: str, old_password: str,
                        new_password: str) -> bool:
        """
        修改密码
        
        Args:
            user_id: 用户ID
            old_password: 旧密码
            new_password: 新密码
            
        Returns:
            True如果成功
        """
        user = self.users.get(user_id)
        if not user:
            return False
        
        # 验证旧密码
        if not PasswordManager.verify_password(old_password, user.password_hash):
            return False
        
        # 验证新密码强度
        if len(new_password) < 6:
            return False
        
        # 更新密码
        user.password_hash = PasswordManager.hash_password(new_password)
        self._save_users()
        
        return True


def require_permission(permission: Permission):
    """
    权限检查装饰器
    
    Args:
        permission: 需要的权限
        
    Returns:
        装饰器函数
    """
    def decorator(func):
        @wraps(func)
        def wrapper(current_user: User, *args, **kwargs):
            if not current_user.has_permission(permission):
                raise PermissionError(
                    f"用户 '{current_user.username}' 没有权限 '{permission.value}'"
                )
            return func(current_user, *args, **kwargs)
        return wrapper
    return decorator


# 全局实例
_user_manager: Optional[UserManager] = None


def get_user_manager(users_file: str = None) -> UserManager:
    """
    获取全局用户管理器（单例）
    
    Args:
        users_file: 用户文件路径（仅首次调用有效）
        
    Returns:
        用户管理器实例
    """
    global _user_manager
    if _user_manager is None:
        _user_manager = UserManager(users_file)
    return _user_manager


if __name__ == "__main__":
    # 测试代码
    print("=== 测试权限系统 ===")
    
    # 测试权限检查
    print("\n--- 角色权限测试 ---")
    print(f"超级管理员权限数量: {len(PermissionChecker.get_role_permissions(Role.SUPER_ADMIN))}")
    print(f"管理员权限数量: {len(PermissionChecker.get_role_permissions(Role.ADMIN))}")
    print(f"操作员权限数量: {len(PermissionChecker.get_role_permissions(Role.OPERATOR))}")
    print(f"查看者权限数量: {len(PermissionChecker.get_role_permissions(Role.VIEWER))}")
    print(f"访客权限数量: {len(PermissionChecker.get_role_permissions(Role.GUEST))}")
    
    # 测试具体权限
    print("\n--- 具体权限测试 ---")
    test_cases = [
        (Role.SUPER_ADMIN, Permission.USER_DELETE, "超级管理员删除用户"),
        (Role.ADMIN, Permission.USER_DELETE, "管理员删除用户"),
        (Role.OPERATOR, Permission.EMAIL_SEND, "操作员发送邮件"),
        (Role.VIEWER, Permission.EMAIL_SEND, "查看者发送邮件"),
        (Role.GUEST, Permission.MONITOR_VIEW, "访客查看监控"),
    ]
    
    for role, permission, description in test_cases:
        has_perm = PermissionChecker.has_permission(role, permission)
        status = "✓" if has_perm else "✗"
        print(f"{status} {description}: {has_perm}")
    
    # 测试密码管理
    print("\n--- 密码管理测试 ---")
    test_password = "MySecurePassword123"
    hashed = PasswordManager.hash_password(test_password)
    print(f"原始密码: {test_password}")
    print(f"哈希后: {hashed[:50]}...")
    
    verify_result = PasswordManager.verify_password(test_password, hashed)
    print(f"密码验证: {'✓ 正确' if verify_result else '✗ 错误'}")
    
    wrong_result = PasswordManager.verify_password("WrongPassword", hashed)
    print(f"错误密码验证: {'✓ 通过 (错误!)' if wrong_result else '✗ 拒绝 (正确)'}")
    
    # 测试用户管理
    print("\n--- 用户管理测试 ---")
    user_manager = UserManager("./data/test_users.json")
    
    # 列出用户
    users = user_manager.list_users()
    print(f"当前用户数量: {len(users)}")
    for user in users:
        print(f"  - {user.username} ({user.role.value}): {user.display_name}")
    
    # 测试认证
    print("\n--- 认证测试 ---")
    
    # 正确的认证
    admin = user_manager.authenticate("admin", "admin123")
    if admin:
        print(f"✓ 管理员认证成功: {admin.display_name}")
        print(f"  角色: {admin.role.value}")
        print(f"  权限数量: {len(admin.get_permissions())}")
    else:
        print("✗ 管理员认证失败")
    
    # 错误的密码
    wrong = user_manager.authenticate("admin", "wrongpassword")
    if wrong:
        print("✗ 错误密码认证成功 (这是一个BUG!)")
    else:
        print("✓ 错误密码被正确拒绝")
    
    # 测试创建用户
    print("\n--- 用户创建测试 ---")
    new_user = user_manager.create_user(
        username="testuser",
        password="testpass123",
        role=Role.OPERATOR,
        email="test@example.com",
        display_name="测试用户"
    )
    
    if new_user:
        print(f"✓ 用户创建成功: {new_user.username}")
        
        # 测试新用户登录
        test_login = user_manager.authenticate("testuser", "testpass123")
        if test_login:
            print(f"✓ 新用户登录成功")
        else:
            print(f"✗ 新用户登录失败")
        
        # 清理测试用户
        user_manager.delete_user(new_user.id)
        print(f"✓ 测试用户已删除")
    else:
        print(f"✗ 用户创建失败")
    
    # 清理测试文件
    test_file = Path("./data/test_users.json")
    if test_file.exists():
        test_file.unlink()
        print(f"\n✓ 测试文件已清理")
    
    print("\n=== 权限系统测试完成 ===")
    print("\n默认账户信息：")
    print("  超级管理员: admin / admin123")
    print("  操作员: operator / operator123")
    print("  查看者: viewer / viewer123")
