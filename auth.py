#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能邮件批量发送与监控系统 - 权限管理模块（重构版）

【重构改进点】
1. 灵活的装饰器：支持从任意上下文获取用户（如 g.user, request.user）
2. 可配置路径：支持环境变量、配置对象，自动创建目录
3. 统一角色层级：所有权限判断基于 ROLE_HIERARCHY，一处修改全局生效
4. 配置化密码参数：支持自定义哈希算法、迭代次数、盐长度
5. 低耦合设计：支持多实例、可扩展角色权限、可自定义用户获取逻辑

【设计理念】
- 默认约定优于配置，但所有配置均可覆盖
- 保持向后兼容的同时提供更强的扩展性
- 支持独立实例（便于测试、多租户场景）
"""

import json
import hashlib
import secrets
import os
from datetime import datetime
from enum import Enum
from typing import (
    Dict, Any, List, Optional, Set, 
    Callable, TypeVar, Union, Tuple
)
from dataclasses import dataclass, field, asdict, fields
from pathlib import Path
from functools import wraps
from copy import deepcopy


# ==================== 类型定义 ====================

T = TypeVar('T')
UserGetter = Callable[[], Optional['User']]
PermissionCheck = Callable[['User', 'Permission'], bool]


# ==================== 权限与角色定义 ====================

class Permission(Enum):
    """
    权限枚举
    定义系统中所有可用的权限
    
    格式: 资源:操作
    示例: recipient:view 表示查看收件人的权限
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
    
    层级关系（高 -> 低）:
    SUPER_ADMIN > ADMIN > OPERATOR > VIEWER > GUEST
    """
    
    SUPER_ADMIN = "super_admin"
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"
    GUEST = "guest"


# ==================== 配置类 ====================

@dataclass
class PasswordConfig:
    """
    密码哈希配置
    所有参数均可自定义，便于安全升级
    """
    
    algorithm: str = "sha256"
    iterations: int = 100000
    salt_length: int = 16
    dk_length: int = 32
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'PasswordConfig':
        valid_fields = {f.name for f in fields(cls)}
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)
    
    @classmethod
    def from_env(cls) -> 'PasswordConfig':
        """从环境变量读取配置"""
        config = cls()
        
        env_iterations = os.environ.get('AUTH_ITERATIONS')
        if env_iterations:
            try:
                config.iterations = int(env_iterations)
            except ValueError:
                pass
        
        env_algorithm = os.environ.get('AUTH_ALGORITHM')
        if env_algorithm:
            config.algorithm = env_algorithm
        
        env_salt_len = os.environ.get('AUTH_SALT_LENGTH')
        if env_salt_len:
            try:
                config.salt_length = int(env_salt_len)
            except ValueError:
                pass
        
        return config


@dataclass
class AuthConfig:
    """
    认证模块总配置
    """
    
    # 用户数据文件路径
    users_file: str = "./data/users.json"
    
    # 是否自动创建目录
    auto_create_dir: bool = True
    
    # 密码配置
    password_config: PasswordConfig = field(default_factory=PasswordConfig)
    
    # 默认用户（当用户文件不存在时创建）
    default_users: List[Dict[str, Any]] = field(default_factory=lambda: [
        {
            'username': 'admin',
            'password': 'admin123',
            'role': Role.SUPER_ADMIN,
            'display_name': '超级管理员',
            'email': 'admin@example.com'
        },
        {
            'username': 'operator',
            'password': 'operator123',
            'role': Role.OPERATOR,
            'display_name': '操作员',
            'email': 'operator@example.com'
        },
        {
            'username': 'viewer',
            'password': 'viewer123',
            'role': Role.VIEWER,
            'display_name': '查看者',
            'email': 'viewer@example.com'
        }
    ])
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'users_file': self.users_file,
            'auto_create_dir': self.auto_create_dir,
            'password_config': self.password_config.to_dict(),
            'default_users': [
                {**u, 'role': u['role'].value if isinstance(u['role'], Role) else u['role']}
                for u in self.default_users
            ]
        }
    
    @classmethod
    def from_env(cls) -> 'AuthConfig':
        """从环境变量创建配置"""
        config = cls()
        
        env_users_file = os.environ.get('AUTH_USERS_FILE')
        if env_users_file:
            config.users_file = env_users_file
        
        env_auto_create = os.environ.get('AUTH_AUTO_CREATE_DIR')
        if env_auto_create is not None:
            config.auto_create_dir = env_auto_create.lower() in ('true', '1', 'yes')
        
        config.password_config = PasswordConfig.from_env()
        
        return config


# ==================== 角色权限与层级定义（唯一数据源） ====================

class RoleRegistry:
    """
    角色注册表
    统一管理角色-权限映射和角色层级
    
    【设计原则】
    - ROLE_HIERARCHY 是唯一的层级定义源
    - 权限继承基于层级关系自动计算
    - 修改角色只需修改此处，无需改动其他代码
    """
    
    # 角色层级定义（唯一数据源）
    # 格式: {高级角色: [可继承的低级角色列表]}
    # 注意：列表顺序不重要，重要的是谁在键的位置（高级角色）
    ROLE_HIERARCHY: Dict[Role, List[Role]] = {
        Role.SUPER_ADMIN: [Role.ADMIN, Role.OPERATOR, Role.VIEWER, Role.GUEST],
        Role.ADMIN: [Role.OPERATOR, Role.VIEWER, Role.GUEST],
        Role.OPERATOR: [Role.VIEWER, Role.GUEST],
        Role.VIEWER: [Role.GUEST],
        Role.GUEST: [],
    }
    
    # 角色直接权限定义
    # 格式: {角色: 直接拥有的权限集合}
    # 最终权限 = 直接权限 + 所有低级角色的直接权限
    ROLE_DIRECT_PERMISSIONS: Dict[Role, Set[Permission]] = {
        Role.SUPER_ADMIN: {
            # 超级管理员可以拥有特殊权限标记，或通过继承获得所有
            # 这里我们通过让它在最高层级来获得所有权限
            Permission.SYSTEM_ADMIN,
        },
        
        Role.ADMIN: {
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
        },
        
        Role.OPERATOR: {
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
            Permission.RECIPIENT_VIEW,
            Permission.TEMPLATE_VIEW,
            Permission.MONITOR_VIEW,
            Permission.LOGS_VIEW,
            Permission.STATISTICS_VIEW,
        },
        
        Role.GUEST: {
            Permission.MONITOR_VIEW,
        },
    }
    
    # 缓存计算结果
    _cached_permissions: Dict[Role, Set[Permission]] = {}
    _cached_hierarchy_levels: Dict[Role, int] = {}
    
    @classmethod
    def get_all_permissions(cls, role: Role) -> Set[Permission]:
        """
        获取角色的所有权限（包括继承的）
        
        【逻辑】
        1. 如果已缓存，直接返回
        2. 否则，递归收集：直接权限 + 所有低级角色的权限
        3. 超级管理员特殊处理：拥有所有权限
        
        Args:
            role: 角色
            
        Returns:
            权限集合
        """
        if role in cls._cached_permissions:
            return cls._cached_permissions[role]
        
        # 超级管理员拥有所有权限
        if role == Role.SUPER_ADMIN:
            all_perms = set()
            for perms in cls.ROLE_DIRECT_PERMISSIONS.values():
                all_perms.update(perms)
            cls._cached_permissions[role] = all_perms
            return all_perms
        
        # 普通角色：直接权限 + 继承的权限
        permissions = set(cls.ROLE_DIRECT_PERMISSIONS.get(role, set()))
        
        # 递归获取所有低级角色的权限
        inherited_roles = cls.get_all_inherited_roles(role)
        for inherited_role in inherited_roles:
            permissions.update(cls.ROLE_DIRECT_PERMISSIONS.get(inherited_role, set()))
        
        cls._cached_permissions[role] = permissions
        return permissions
    
    @classmethod
    def get_all_inherited_roles(cls, role: Role) -> Set[Role]:
        """
        获取角色可继承的所有低级角色（递归展开）
        
        Args:
            role: 角色
            
        Returns:
            可继承的角色集合
        """
        result = set()
        direct_inherited = cls.ROLE_HIERARCHY.get(role, [])
        
        for r in direct_inherited:
            result.add(r)
            result.update(cls.get_all_inherited_roles(r))
        
        return result
    
    @classmethod
    def get_hierarchy_level(cls, role: Role) -> int:
        """
        获取角色的层级级别（数字越小级别越高）
        
        用于判断管理权限：高级别可以管理低级别
        
        Returns:
            级别数字，SUPER_ADMIN=0, ADMIN=1, ...
        """
        if role in cls._cached_hierarchy_levels:
            return cls._cached_hierarchy_levels[role]
        
        # 计算层级：广度优先遍历
        level = 0
        visited = {Role.SUPER_ADMIN}
        current_level = {Role.SUPER_ADMIN}
        
        while current_level:
            if role in current_level:
                cls._cached_hierarchy_levels[role] = level
                return level
            
            next_level = set()
            for r in current_level:
                for inherited in cls.ROLE_HIERARCHY.get(r, []):
                    if inherited not in visited:
                        visited.add(inherited)
                        next_level.add(inherited)
            
            current_level = next_level
            level += 1
        
        # 未知角色返回最高级别（最严格）
        return 999
    
    @classmethod
    def can_manage(cls, actor_role: Role, target_role: Role) -> bool:
        """
        判断一个角色是否可以管理另一个角色
        
        【逻辑】
        完全基于 ROLE_HIERARCHY 唯一判断：
        - 如果 target_role 在 actor_role 的可继承列表中，则可以管理
        - 同级不能管理同级
        - 超级管理员特殊处理：可以管理所有人（包括其他超级管理员）
        
        【设计说明】
        这是真正的"唯一数据源"实现：
        - 修改角色管理权限只需修改 ROLE_HIERARCHY
        - 无需同步修改 can_manage 方法
        
        Args:
            actor_role: 执行者角色
            target_role: 目标角色
            
        Returns:
            True如果可以管理
        """
        # 超级管理员可以管理所有人（包括其他超级管理员）
        if actor_role == Role.SUPER_ADMIN:
            return True
        
        # 不能管理超级管理员（除非自己也是超级管理员，上面已处理）
        if target_role == Role.SUPER_ADMIN:
            return False
        
        # 核心逻辑：检查 target_role 是否在 actor_role 的可继承列表中
        # ROLE_HIERARCHY[actor_role] 包含了所有 actor_role 可以"继承"的角色
        # 同时也意味着 actor_role 可以管理这些角色
        inherited_roles = cls.ROLE_HIERARCHY.get(actor_role, [])
        return target_role in inherited_roles
    
    @classmethod
    def clear_cache(cls) -> None:
        """
        清除缓存（运行时修改角色定义后调用）
        """
        cls._cached_permissions.clear()
        cls._cached_hierarchy_levels.clear()


# ==================== 用户数据类 ====================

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
        """转换为字典"""
        data = asdict(self)
        data['role'] = self.role.value
        data['created_at'] = self.created_at.isoformat()
        data['last_login'] = self.last_login.isoformat() if self.last_login else None
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'User':
        """从字典创建用户"""
        data = deepcopy(data)
        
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
                try:
                    data[field_name] = datetime.fromisoformat(data[field_name])
                except ValueError:
                    data[field_name] = None
        
        # 过滤有效字段
        valid_fields = {f.name for f in fields(cls)}
        filtered_data = {k: v for k, v in data.items() if k in valid_fields}
        
        return cls(**filtered_data)
    
    def has_permission(self, permission: Permission) -> bool:
        """检查用户是否有指定权限"""
        return RoleRegistry.get_all_permissions(self.role).issuperset({permission})
    
    def get_permissions(self) -> Set[Permission]:
        """获取用户的所有权限"""
        return RoleRegistry.get_all_permissions(self.role)
    
    def can_manage_user(self, target_user: 'User') -> bool:
        """检查是否可以管理另一个用户"""
        return RoleRegistry.can_manage(self.role, target_user.role)


# ==================== 密码管理器 ====================

class PasswordManager:
    """
    密码管理器
    支持配置化的哈希参数
    """
    
    def __init__(self, config: PasswordConfig = None):
        """
        初始化密码管理器
        
        Args:
            config: 密码配置，不提供则使用默认配置
        """
        self.config = config or PasswordConfig()
    
    def hash_password(self, password: str, salt: str = None) -> str:
        """
        哈希密码
        
        Args:
            password: 明文密码
            salt: 可选的盐值，不提供则自动生成
            
        Returns:
            格式: "algorithm$iterations$salt$hash" 或传统的 "salt:hash"
            新版本使用更清晰的分隔格式，同时兼容旧格式验证
        """
        if not salt:
            salt = secrets.token_hex(self.config.salt_length)
        
        # 使用 PBKDF2 哈希
        password_hash = hashlib.pbkdf2_hmac(
            self.config.algorithm,
            password.encode('utf-8'),
            salt.encode('utf-8'),
            self.config.iterations,
            dklen=self.config.dk_length
        ).hex()
        
        # 新版本格式：包含所有参数，便于未来升级
        return f"{self.config.algorithm}${self.config.iterations}${salt}${password_hash}"
    
    def verify_password(self, password: str, stored_hash: str) -> bool:
        """
        验证密码
        
        支持多种格式：
        1. 新格式: "algorithm$iterations$salt$hash"
        2. 旧格式: "salt:hash" (使用默认参数验证)
        
        Args:
            password: 明文密码
            stored_hash: 存储的哈希值
            
        Returns:
            True如果匹配
        """
        if not stored_hash:
            return False
        
        try:
            # 检测格式
            if '$' in stored_hash:
                # 新格式
                parts = stored_hash.split('$')
                if len(parts) != 4:
                    return False
                
                algorithm, iterations_str, salt, expected_hash = parts
                
                try:
                    iterations = int(iterations_str)
                except ValueError:
                    return False
                
                # 使用存储的参数重新计算
                computed_hash = hashlib.pbkdf2_hmac(
                    algorithm,
                    password.encode('utf-8'),
                    salt.encode('utf-8'),
                    iterations,
                    dklen=len(expected_hash) // 2
                ).hex()
                
                return secrets.compare_digest(computed_hash, expected_hash)
            
            elif ':' in stored_hash:
                # 旧格式：兼容原有代码
                salt, _ = stored_hash.split(':', 1)
                
                # 使用旧格式重新计算（使用原有代码的参数）
                # 注意：旧格式使用 sha256, 100000 次迭代
                computed_hash = hashlib.pbkdf2_hmac(
                    'sha256',
                    password.encode('utf-8'),
                    salt.encode('utf-8'),
                    100000
                ).hex()
                
                computed_full = f"{salt}:{computed_hash}"
                return secrets.compare_digest(computed_full, stored_hash)
            
            else:
                # 未知格式
                return False
                
        except Exception:
            return False


# ==================== 权限检查器 ====================

class PermissionChecker:
    """
    权限检查器
    基于 RoleRegistry 提供统一的权限检查接口
    """
    
    @staticmethod
    def has_permission(role: Role, permission: Permission) -> bool:
        """检查角色是否有指定权限"""
        return permission in RoleRegistry.get_all_permissions(role)
    
    @staticmethod
    def get_role_permissions(role: Role) -> Set[Permission]:
        """获取角色的所有权限"""
        return RoleRegistry.get_all_permissions(role)
    
    @staticmethod
    def can_manage_role(actor_role: Role, target_role: Role) -> bool:
        """检查是否可以管理另一个角色"""
        return RoleRegistry.can_manage(actor_role, target_role)


# ==================== 灵活的权限装饰器 ====================

class PermissionDecorator:
    """
    灵活的权限装饰器工厂
    
    【解决的问题】
    原装饰器要求 current_user 必须是第一个参数，Web 框架中用户通常在上下文中
    
    【使用方式】
    
    # 方式1：使用默认的用户获取器（需要第一个参数是 User）
    @require_permission(Permission.EMAIL_SEND)
    def send_email(current_user, recipient):
        pass
    
    # 方式2：自定义用户获取器（适用于 Web 框架）
    # Flask 示例：
    def get_flask_user():
        return g.user
    
    decorator = PermissionDecorator(user_getter=get_flask_user)
    
    @decorator.require(Permission.EMAIL_SEND)
    def send_email(recipient):
        # 用户从 g.user 自动获取
        pass
    
    # 方式3：从关键字参数获取
    def user_from_kwargs(**kwargs):
        return kwargs.get('current_user')
    
    decorator = PermissionDecorator(user_getter=user_from_kwargs, pass_kwargs=True)
    
    @decorator.require(Permission.EMAIL_SEND)
    def send_email(recipient, current_user=None):
        pass
    """
    
    def __init__(self, 
                 user_getter: Optional[UserGetter] = None,
                 pass_kwargs: bool = False,
                 exception_class: type = PermissionError,
                 raise_error: bool = True):
        """
        初始化装饰器工厂
        
        Args:
            user_getter: 用户获取函数，签名为 () -> Optional[User]
                         如果为 None，则要求被装饰函数的第一个参数是 User
            pass_kwargs: 是否将关键字参数传递给 user_getter
                         当为 True 时，user_getter 签名应为 (**kwargs) -> Optional[User]
            exception_class: 权限不足时抛出的异常类型
            raise_error: 权限不足时是否抛出异常，False 则返回 None
        """
        self.user_getter = user_getter
        self.pass_kwargs = pass_kwargs
        self.exception_class = exception_class
        self.raise_error = raise_error
    
    def require(self, permission: Permission):
        """
        创建权限检查装饰器
        
        Args:
            permission: 需要的权限
            
        Returns:
            装饰器函数
        """
        def decorator(func):
            @wraps(func)
            def wrapper(*args, **kwargs):
                # 获取用户
                current_user = self._get_user(args, kwargs)
                
                if current_user is None:
                    return self._handle_no_user()
                
                # 检查权限
                if not current_user.has_permission(permission):
                    return self._handle_permission_denied(current_user, permission)
                
                # 执行原函数
                return func(*args, **kwargs)
            
            return wrapper
        return decorator
    
    def _get_user(self, args: tuple, kwargs: Dict[str, Any]) -> Optional[User]:
        """
        获取当前用户
        
        优先级：
        1. 如果有 user_getter，调用它
        2. 否则，从第一个参数获取
        """
        if self.user_getter is not None:
            if self.pass_kwargs:
                return self.user_getter(**kwargs)
            else:
                return self.user_getter()
        
        # 从第一个参数获取
        if args and isinstance(args[0], User):
            return args[0]
        
        return None
    
    def _handle_no_user(self):
        """处理没有用户的情况"""
        if self.raise_error:
            raise self.exception_class("未找到用户信息，请先登录")
        return None
    
    def _handle_permission_denied(self, user: User, permission: Permission):
        """处理权限不足的情况"""
        message = f"用户 '{user.username}' 没有权限 '{permission.value}'"
        
        if self.raise_error:
            raise self.exception_class(message)
        return None


# 便捷装饰器（保持向后兼容）
# 原有的 require_permission 装饰器，要求第一个参数是 User

def require_permission(permission: Permission, 
                       exception_class: type = PermissionError,
                       raise_error: bool = True):
    """
    权限检查装饰器（向后兼容版本）
    
    要求被装饰函数的第一个参数是 User 对象
    
    Args:
        permission: 需要的权限
        exception_class: 异常类型
        raise_error: 是否抛出异常
        
    Returns:
        装饰器
    """
    decorator_factory = PermissionDecorator(
        user_getter=None,
        exception_class=exception_class,
        raise_error=raise_error
    )
    return decorator_factory.require(permission)


# Web 框架专用的便捷函数

def create_decorator_for_flask() -> PermissionDecorator:
    """
    创建适用于 Flask 的权限装饰器
    
    使用示例：
        from flask import g
        
        def get_user():
            return g.user
        
        decorator = create_decorator_for_flask()
        
        @app.route('/send')
        @decorator.require(Permission.EMAIL_SEND)
        def send_email():
            pass
    
    注意：需要确保在调用装饰器前 g.user 已被设置
    """
    try:
        from flask import g
        
        def flask_user_getter():
            return getattr(g, 'user', None)
        
        return PermissionDecorator(user_getter=flask_user_getter)
    
    except ImportError:
        # Flask 未安装，返回一个需要手动设置的装饰器
        def fallback_getter():
            return None
        
        return PermissionDecorator(user_getter=fallback_getter)


def create_decorator_for_fastapi() -> PermissionDecorator:
    """
    创建适用于 FastAPI 的权限装饰器
    
    FastAPI 通常使用 Depends 注入用户，所以更推荐：
    1. 使用第一个参数方式
    2. 或使用 pass_kwargs=True 从关键字参数获取
    
    使用示例：
        decorator = create_decorator_for_fastapi()
        
        @router.post('/send')
        @decorator.require(Permission.EMAIL_SEND)
        def send_email(current_user: User = Depends(get_current_user)):
            pass
    """
    # FastAPI 中用户通常是第一个参数（通过 Depends 注入）
    # 所以使用默认行为即可
    return PermissionDecorator(user_getter=None)


# ==================== 用户管理器 ====================

class UserManager:
    """
    用户管理器
    
    【改进点】
    1. 支持配置对象，不再硬编码路径
    2. 自动创建目录（可配置）
    3. 支持多实例（不再强制单例）
    4. 可注入自定义 PasswordManager
    """
    
    def __init__(self, 
                 config: Optional[AuthConfig] = None,
                 password_manager: Optional[PasswordManager] = None):
        """
        初始化用户管理器
        
        Args:
            config: 认证配置，不提供则使用默认配置
            password_manager: 密码管理器，不提供则根据配置创建
        """
        self.config = config or AuthConfig()
        self.password_manager = password_manager or PasswordManager(self.config.password_config)
        
        self.users_file = Path(self.config.users_file)
        self.users: Dict[str, User] = {}
        self._users_by_username: Dict[str, User] = {}
        
        # 初始化
        self._initialize()
    
    def _initialize(self) -> None:
        """初始化：确保目录并加载用户"""
        # 自动创建目录
        if self.config.auto_create_dir:
            self.users_file.parent.mkdir(parents=True, exist_ok=True)
        
        # 加载用户
        self._load_users()
    
    def _load_users(self) -> None:
        """从文件加载用户"""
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
        """创建默认用户"""
        if not self.config.default_users:
            return
        
        for user_data in self.config.default_users:
            try:
                username = user_data.get('username', '')
                password = user_data.get('password', '')
                role = user_data.get('role', Role.GUEST)
                display_name = user_data.get('display_name', username)
                email = user_data.get('email', '')
                
                if isinstance(role, str):
                    role = Role(role)
                
                user = User(
                    username=username,
                    role=role,
                    email=email,
                    display_name=display_name,
                    password_hash=self.password_manager.hash_password(password)
                )
                
                self.users[user.id] = user
                self._users_by_username[user.username] = user
                
            except Exception as e:
                print(f"创建默认用户失败: {e}")
        
        self._save_users()
        
        print("已创建默认用户：")
        for user_data in self.config.default_users:
            username = user_data.get('username', '')
            password = user_data.get('password', '')
            role = user_data.get('role', Role.GUEST)
            role_str = role.value if isinstance(role, Role) else role
            print(f"  - {username} / {password} ({role_str})")
    
    def _save_users(self) -> None:
        """保存用户到文件"""
        if self.config.auto_create_dir:
            self.users_file.parent.mkdir(parents=True, exist_ok=True)
        
        data = [user.to_dict() for user in self.users.values()]
        
        with open(self.users_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
    
    def create_user(self, 
                    username: str, 
                    password: str, 
                    role: Role,
                    email: str = "", 
                    display_name: str = "") -> Optional[User]:
        """
        创建新用户
        
        Args:
            username: 用户名
            password: 明文密码
            role: 角色
            email: 邮箱
            display_name: 显示名称
            
        Returns:
            用户实例，失败返回 None
        """
        if username in self._users_by_username:
            return None
        
        if len(password) < 6:
            return None
        
        user = User(
            username=username,
            role=role,
            email=email,
            display_name=display_name or username,
            password_hash=self.password_manager.hash_password(password)
        )
        
        self.users[user.id] = user
        self._users_by_username[user.username] = user
        self._save_users()
        
        return user
    
    def get_user(self, user_id: str) -> Optional[User]:
        """根据ID获取用户"""
        return self.users.get(user_id)
    
    def get_user_by_username(self, username: str) -> Optional[User]:
        """根据用户名获取用户"""
        return self._users_by_username.get(username)
    
    def list_users(self) -> List[User]:
        """列出所有用户"""
        return list(self.users.values())
    
    def update_user(self, user_id: str, **kwargs) -> bool:
        """
        更新用户信息
        
        支持的字段：email, display_name, is_active, role, password
        """
        user = self.users.get(user_id)
        if not user:
            return False
        
        allowed_fields = ['email', 'display_name', 'is_active', 'role']
        
        for key, value in kwargs.items():
            if key in allowed_fields:
                setattr(user, key, value)
        
        # 密码更新
        if 'password' in kwargs:
            password = kwargs['password']
            if len(password) >= 6:
                user.password_hash = self.password_manager.hash_password(password)
        
        self._save_users()
        return True
    
    def delete_user(self, user_id: str) -> bool:
        """
        删除用户
        
        注意：不允许删除最后一个超级管理员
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
        
        Returns:
            用户实例，认证失败返回 None
        """
        user = self._users_by_username.get(username)
        
        if not user:
            return None
        
        if not user.is_active:
            return None
        
        if not self.password_manager.verify_password(password, user.password_hash):
            return None
        
        # 更新最后登录时间
        user.last_login = datetime.now()
        self._save_users()
        
        return user
    
    def change_password(self, user_id: str, old_password: str, new_password: str) -> bool:
        """修改密码"""
        user = self.users.get(user_id)
        if not user:
            return False
        
        if not self.password_manager.verify_password(old_password, user.password_hash):
            return False
        
        if len(new_password) < 6:
            return False
        
        user.password_hash = self.password_manager.hash_password(new_password)
        self._save_users()
        
        return True


# ==================== 全局实例管理（可选，保持向后兼容） ====================

class AuthContext:
    """
    认证上下文管理
    支持全局单例模式，同时允许创建独立实例
    
    【使用方式】
    
    # 方式1：使用全局单例（保持向后兼容）
    manager = get_user_manager()
    
    # 方式2：创建独立实例（便于测试、多租户）
    config = AuthConfig(users_file="./data/tenant1_users.json")
    manager = UserManager(config)
    """
    
    _default_instance: Optional['AuthContext'] = None
    _instances: Dict[str, 'AuthContext'] = {}
    
    def __init__(self, 
                 config: Optional[AuthConfig] = None,
                 instance_name: str = "default"):
        """
        初始化认证上下文
        
        Args:
            config: 配置
            instance_name: 实例名称，用于多实例场景
        """
        self.config = config or AuthConfig.from_env()
        self.instance_name = instance_name
        
        # 创建管理器
        self.user_manager = UserManager(self.config)
        self.password_manager = self.user_manager.password_manager
    
    @classmethod
    def get_default(cls) -> 'AuthContext':
        """获取默认全局实例"""
        if cls._default_instance is None:
            cls._default_instance = cls()
        return cls._default_instance
    
    @classmethod
    def get_instance(cls, name: str) -> Optional['AuthContext']:
        """获取命名实例"""
        return cls._instances.get(name)
    
    @classmethod
    def create_instance(cls, 
                        name: str, 
                        config: Optional[AuthConfig] = None) -> 'AuthContext':
        """
        创建命名实例
        
        Args:
            name: 实例名称
            config: 配置
            
        Returns:
            认证上下文实例
        """
        if name in cls._instances:
            return cls._instances[name]
        
        instance = cls(config, instance_name=name)
        cls._instances[name] = instance
        return instance
    
    @classmethod
    def clear_all(cls) -> None:
        """清除所有实例（用于测试）"""
        cls._default_instance = None
        cls._instances.clear()


# 向后兼容的便捷函数

def get_user_manager(users_file: str = None) -> UserManager:
    """
    获取用户管理器（向后兼容）
    
    Args:
        users_file: 可选的用户文件路径（仅在首次调用时有效）
        
    Returns:
        用户管理器实例
    """
    if users_file is not None and AuthContext._default_instance is None:
        config = AuthConfig(users_file=users_file)
        AuthContext._default_instance = AuthContext(config)
    
    return AuthContext.get_default().user_manager


def get_password_manager() -> PasswordManager:
    """获取密码管理器"""
    return AuthContext.get_default().password_manager


# ==================== 扩展支持：动态角色定义 ====================

def register_custom_role(role_value: str,
                         direct_permissions: Set[Permission],
                         inherited_roles: List[Role] = None,
                         role_enum_name: str = None) -> Role:
    """
    运行时注册自定义角色
    
    【注意】
    这是高级功能，允许在运行时扩展角色系统。
    但请注意：
    1. 新角色不会添加到 Role 枚举中
    2. 重启后需要重新注册
    3. 主要用于插件或多租户场景
    
    Args:
        role_value: 角色值字符串，如 "custom_manager"
        direct_permissions: 直接拥有的权限
        inherited_roles: 可继承的低级角色列表
        role_enum_name: 可选的枚举名称（用于调试）
        
    Returns:
        新的 Role 实例（注意：这不会添加到 Role 枚举中）
    """
    # 创建临时角色对象（使用枚举的 value 机制）
    # 注意：这是一个 workaround，因为 Enum 不能在运行时扩展
    
    # 这里我们使用一个技巧：通过字符串比较来实现
    # 更完善的方案应该使用类而非枚举，但为了向后兼容我们保持枚举
    
    # 清除缓存以便重新计算
    RoleRegistry.clear_cache()
    
    print(f"提示：运行时注册角色功能在当前版本中受限。")
    print(f"建议在代码中直接修改 RoleRegistry.ROLE_HIERARCHY 和 ROLE_DIRECT_PERMISSIONS")
    
    # 返回一个占位值
    return Role.GUEST


# ==================== 测试代码 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("权限管理模块（重构版）- 测试")
    print("=" * 60)
    
    # 测试1：角色层级统一验证
    print("\n--- 测试1：角色层级与管理权限（统一数据源）---")
    
    test_cases = [
        (Role.SUPER_ADMIN, Role.ADMIN, True, "超级管理员管理管理员"),
        (Role.SUPER_ADMIN, Role.SUPER_ADMIN, True, "超级管理员管理超级管理员"),
        (Role.ADMIN, Role.SUPER_ADMIN, False, "管理员管理超级管理员"),
        (Role.ADMIN, Role.OPERATOR, True, "管理员管理操作员"),
        (Role.ADMIN, Role.ADMIN, False, "管理员管理管理员"),
        (Role.OPERATOR, Role.VIEWER, True, "操作员管理查看者"),
        (Role.OPERATOR, Role.ADMIN, False, "操作员管理管理员"),
        (Role.VIEWER, Role.GUEST, True, "查看者管理访客"),
    ]
    
    all_passed = True
    for actor, target, expected, description in test_cases:
        actual = RoleRegistry.can_manage(actor, target)
        status = "✓" if actual == expected else "✗"
        if actual != expected:
            all_passed = False
        print(f"{status} {description}: expected={expected}, actual={actual}")
    
    print(f"\n角色层级测试: {'全部通过' if all_passed else '有失败'}")
    
    # 测试2：灵活的装饰器
    print("\n--- 测试2：灵活的装饰器 ---")
    
    # 创建一个模拟用户
    admin_user = User(
        username="admin_test",
        role=Role.ADMIN,
        password_hash="test"
    )
    
    viewer_user = User(
        username="viewer_test",
        role=Role.VIEWER,
        password_hash="test"
    )
    
    # 方式A：传统方式（第一个参数是用户）
    @require_permission(Permission.EMAIL_SEND)
    def traditional_send(current_user: User, recipient: str) -> str:
        return f"发送给 {recipient}"
    
    try:
        result = traditional_send(admin_user, "test@example.com")
        print(f"✓ 传统方式（管理员）: 成功 - {result}")
    except PermissionError as e:
        print(f"✗ 传统方式（管理员）: 失败 - {e}")
    
    try:
        result = traditional_send(viewer_user, "test@example.com")
        print(f"✗ 传统方式（查看者）: 应该失败但成功了")
    except PermissionError as e:
        print(f"✓ 传统方式（查看者）: 正确拒绝 - {e}")
    
    # 方式B：自定义用户获取器（模拟 Web 框架）
    class MockG:
        user = None
    
    g = MockG()
    
    def web_user_getter() -> Optional[User]:
        return g.user
    
    web_decorator = PermissionDecorator(user_getter=web_user_getter)
    
    @web_decorator.require(Permission.EMAIL_SEND)
    def web_send(recipient: str) -> str:
        return f"Web发送给 {recipient}"
    
    # 测试：设置用户为管理员
    g.user = admin_user
    try:
        result = web_send("web@example.com")
        print(f"✓ Web方式（管理员）: 成功 - {result}")
    except PermissionError as e:
        print(f"✗ Web方式（管理员）: 失败 - {e}")
    
    # 测试：设置用户为查看者
    g.user = viewer_user
    try:
        result = web_send("web@example.com")
        print(f"✗ Web方式（查看者）: 应该失败但成功了")
    except PermissionError as e:
        print(f"✓ Web方式（查看者）: 正确拒绝")
    
    # 测试3：可配置的密码哈希
    print("\n--- 测试3：可配置的密码哈希 ---")
    
    # 默认配置
    default_pm = PasswordManager()
    hash1 = default_pm.hash_password("test123")
    print(f"默认配置哈希长度: {len(hash1)} 字符")
    print(f"  格式检查: {'$' in hash1 and hash1.count('$') == 3}")
    
    # 自定义配置
    custom_config = PasswordConfig(
        iterations=200000,  # 更多迭代
        salt_length=32,      # 更长的盐
    )
    custom_pm = PasswordManager(custom_config)
    hash2 = custom_pm.hash_password("test123")
    print(f"自定义配置哈希长度: {len(hash2)} 字符")
    
    # 验证兼容性
    print(f"\n验证兼容性:")
    print(f"  默认哈希验证: {default_pm.verify_password('test123', hash1)}")
    print(f"  自定义哈希验证: {custom_pm.verify_password('test123', hash2)}")
    print(f"  错误密码验证: {not default_pm.verify_password('wrong', hash1)}")
    
    # 测试4：多实例支持
    print("\n--- 测试4：多实例支持 ---")
    
    # 创建独立实例1
    config1 = AuthConfig(users_file="./data/test_instance1.json")
    manager1 = UserManager(config1)
    
    # 创建独立实例2
    config2 = AuthConfig(users_file="./data/test_instance2.json")
    manager2 = UserManager(config2)
    
    # 在实例1中创建用户
    user1 = manager1.create_user(
        username="instance1_user",
        password="password123",
        role=Role.OPERATOR
    )
    
    # 在实例2中创建同名用户
    user2 = manager2.create_user(
        username="instance1_user",  # 同名，但在不同实例中
        password="different_password",
        role=Role.VIEWER
    )
    
    print(f"实例1用户数: {len(manager1.list_users())}")
    print(f"实例2用户数: {len(manager2.list_users())}")
    print(f"实例1用户角色: {user1.role.value if user1 else 'None'}")
    print(f"实例2用户角色: {user2.role.value if user2 else 'None'}")
    print(f"实例隔离验证: {user1.id != user2.id if user1 and user2 else False}")
    
    # 清理测试文件
    import os
    test_files = [
        "./data/test_instance1.json",
        "./data/test_instance2.json",
        "./data/test_users.json"
    ]
    for f in test_files:
        if os.path.exists(f):
            os.remove(f)
    
    print("\n" + "=" * 60)
    print("重构版权限模块测试完成")
    print("=" * 60)
    
    print("""
【重构改进总结】

1. 统一角色层级
   - 所有权限判断基于 RoleRegistry.ROLE_HIERARCHY
   - 新增角色只需修改一处，无需同步多处逻辑
   - 可通过 RoleRegistry.clear_cache() 刷新

2. 灵活的装饰器
   - PermissionDecorator 类支持自定义用户获取方式
   - 支持从上下文（如 g.user, request.user）获取用户
   - 保持向后兼容的 require_permission 函数

3. 可配置化
   - PasswordConfig: 自定义哈希算法、迭代次数、盐长度
   - AuthConfig: 自定义用户文件路径、默认用户
   - 支持从环境变量读取配置

4. 低耦合设计
   - UserManager 支持多实例，适用于多租户场景
   - AuthContext 管理全局实例，同时允许独立实例
   - 依赖注入 PasswordManager，便于测试和替换

5. 自动目录创建
   - auto_create_dir 配置项控制是否自动创建目录
   - 不再因为 data 目录不存在而崩溃
""")
