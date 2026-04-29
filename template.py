#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能邮件批量发送与监控系统 - 邮件模板模块
负责模板的管理、变量解析、渲染和持久化存储
"""

import re
import json
from typing import Dict, Any, List, Optional, Pattern
from pathlib import Path
from datetime import datetime

from models import EmailTemplate, Recipient


class TemplateParser:
    """
    模板解析器类
    负责解析和渲染邮件模板，支持变量替换
    """
    
    # 变量匹配模式 - 支持 {{变量名}} 和 ${变量名} 两种格式
    VARIABLE_PATTERN: Pattern = re.compile(r'\{\{(\w+(?:\.\w+)*)\}\}|\$\{(\w+(?:\.\w+)*)\}')
    
    def __init__(self):
        """
        初始化模板解析器
        """
        pass
    
    def extract_variables(self, content: str) -> List[str]:
        """
        从内容中提取所有变量名
        
        Args:
            content: 模板内容字符串
            
        Returns:
            变量名列表，去重后
        """
        if not content:
            return []
        
        matches = self.VARIABLE_PATTERN.findall(content)
        # 每个匹配项是一个元组，包含两个可能的匹配组
        variables = set()
        for match in matches:
            var = match[0] or match[1]
            if var:
                variables.add(var)
        
        return sorted(variables)
    
    def _get_nested_value(self, data: Dict[str, Any], key_path: str) -> Any:
        """
        获取嵌套字典中的值，支持点号路径
        
        Args:
            data: 数据字典
            key_path: 键路径，如 "user.name"
            
        Returns:
            对应的值，如果不存在则返回 None
        """
        keys = key_path.split('.')
        value = data
        
        for key in keys:
            if isinstance(value, dict) and key in value:
                value = value[key]
            elif hasattr(value, key):
                value = getattr(value, key)
            else:
                return None
        
        return value
    
    def render(self, content: str, variables: Dict[str, Any]) -> str:
        """
        渲染模板内容，替换变量
        
        Args:
            content: 原始模板内容
            variables: 变量数据字典
            
        Returns:
            渲染后的内容
        """
        if not content:
            return content
        
        def replace_variable(match):
            """
            替换单个变量的回调函数
            """
            var_name = match.group(1) or match.group(2)
            if not var_name:
                return match.group(0)
            
            # 尝试获取变量值
            value = self._get_nested_value(variables, var_name)
            
            if value is not None:
                return str(value)
            else:
                # 变量不存在时，保持原样或返回空字符串
                # 这里选择保持原样，方便调试
                return match.group(0)
        
        return self.VARIABLE_PATTERN.sub(replace_variable, content)
    
    def validate_template(self, template: EmailTemplate) -> Dict[str, Any]:
        """
        验证模板的有效性
        
        Args:
            template: 邮件模板实例
            
        Returns:
            包含验证结果的字典
            {
                'valid': bool,
                'errors': List[str],
                'warnings': List[str],
                'variables': List[str]
            }
        """
        result = {
            'valid': True,
            'errors': [],
            'warnings': [],
            'variables': []
        }
        
        # 检查主题
        if not template.subject or not template.subject.strip():
            result['errors'].append("邮件主题不能为空")
            result['valid'] = False
        
        # 检查内容
        if not template.html_content and not template.plain_content:
            result['errors'].append("邮件内容不能为空（HTML或纯文本至少需要一种）")
            result['valid'] = False
        
        # 提取变量
        all_content = ""
        if template.html_content:
            all_content += template.html_content
        if template.plain_content:
            all_content += template.plain_content
        if template.subject:
            all_content += template.subject
        
        variables = self.extract_variables(all_content)
        result['variables'] = variables
        
        # 检查变量命名
        for var in variables:
            if not re.match(r'^[a-zA-Z_][a-zA-Z0-9_.]*$', var):
                result['warnings'].append(f"变量名 '{var}' 可能不规范")
        
        # 检查附件引用
        for attachment in template.attachments:
            if not attachment:
                result['warnings'].append("附件路径不能为空")
        
        return result


class TemplateManager:
    """
    模板管理器类
    负责模板的增删改查和持久化存储
    """
    
    def __init__(self, templates_file: str = "./data/templates.json"):
        """
        初始化模板管理器
        
        Args:
            templates_file: 模板数据文件路径
        """
        self.templates_file = Path(templates_file)
        self.templates: Dict[str, EmailTemplate] = {}
        self.parser = TemplateParser()
        self._load_templates()
    
    def _load_templates(self) -> None:
        """
        从文件加载模板
        """
        if not self.templates_file.exists():
            return
        
        try:
            with open(self.templates_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            for template_data in data:
                try:
                    template = EmailTemplate.from_dict(template_data)
                    self.templates[template.id] = template
                except Exception as e:
                    print(f"跳过无效的模板数据: {e}")
        
        except json.JSONDecodeError as e:
            print(f"模板文件格式错误: {e}")
        except Exception as e:
            print(f"加载模板失败: {e}")
    
    def _save_templates(self) -> None:
        """
        保存模板到文件
        """
        self.templates_file.parent.mkdir(parents=True, exist_ok=True)
        
        data = [template.to_dict() for template in self.templates.values()]
        
        with open(self.templates_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
    
    def create_template(self, name: str, subject: str,
                        html_content: str = "", plain_content: str = "",
                        variables: List[str] = None, attachments: List[str] = None,
                        enable_tracking: bool = True) -> EmailTemplate:
        """
        创建新模板
        
        Args:
            name: 模板名称
            subject: 邮件主题
            html_content: HTML格式内容
            plain_content: 纯文本内容
            variables: 变量列表
            attachments: 附件路径列表
            enable_tracking: 是否启用打开率追踪
            
        Returns:
            创建的模板实例
        """
        # 自动提取变量
        all_content = subject + (html_content or "") + (plain_content or "")
        extracted_vars = self.parser.extract_variables(all_content)
        
        # 合并用户指定的变量和自动提取的变量
        final_variables = set(extracted_vars)
        if variables:
            final_variables.update(variables)
        
        template = EmailTemplate(
            name=name,
            subject=subject,
            html_content=html_content or "",
            plain_content=plain_content or "",
            variables=list(final_variables),
            attachments=attachments or [],
            enable_tracking=enable_tracking
        )
        
        self.templates[template.id] = template
        self._save_templates()
        
        return template
    
    def get_template(self, template_id: str) -> Optional[EmailTemplate]:
        """
        根据ID获取模板
        
        Args:
            template_id: 模板ID
            
        Returns:
            模板实例，如果不存在则返回 None
        """
        return self.templates.get(template_id)
    
    def get_template_by_name(self, name: str) -> Optional[EmailTemplate]:
        """
        根据名称获取模板（返回第一个匹配的）
        
        Args:
            name: 模板名称
            
        Returns:
            模板实例，如果不存在则返回 None
        """
        for template in self.templates.values():
            if template.name == name:
                return template
        return None
    
    def list_templates(self) -> List[EmailTemplate]:
        """
        获取所有模板列表
        
        Returns:
            模板列表
        """
        return list(self.templates.values())
    
    def update_template(self, template_id: str, **kwargs) -> bool:
        """
        更新模板
        
        Args:
            template_id: 模板ID
            **kwargs: 要更新的字段
            
        Returns:
            True如果更新成功，False如果模板不存在
        """
        template = self.templates.get(template_id)
        if not template:
            return False
        
        # 允许更新的字段
        allowed_fields = [
            'name', 'subject', 'html_content', 'plain_content',
            'variables', 'attachments', 'enable_tracking'
        ]
        
        for key, value in kwargs.items():
            if key in allowed_fields:
                setattr(template, key, value)
        
        template.updated_at = datetime.now()
        
        # 如果更新了内容，重新提取变量
        if 'subject' in kwargs or 'html_content' in kwargs or 'plain_content' in kwargs:
            all_content = template.subject + template.html_content + template.plain_content
            extracted_vars = self.parser.extract_variables(all_content)
            template.variables = list(set(template.variables) | set(extracted_vars))
        
        self._save_templates()
        return True
    
    def delete_template(self, template_id: str) -> bool:
        """
        删除模板
        
        Args:
            template_id: 模板ID
            
        Returns:
            True如果删除成功，False如果模板不存在
        """
        if template_id in self.templates:
            del self.templates[template_id]
            self._save_templates()
            return True
        return False
    
    def render_template(self, template: EmailTemplate, recipient: Recipient,
                        custom_variables: Dict[str, Any] = None,
                        tracking_pixel_url: str = None) -> Dict[str, str]:
        """
        渲染邮件模板，生成最终的邮件内容
        
        Args:
            template: 邮件模板
            recipient: 收件人对象
            custom_variables: 自定义变量字典
            tracking_pixel_url: 追踪像素URL（用于打开率统计）
            
        Returns:
            包含渲染结果的字典:
            {
                'subject': '渲染后的主题',
                'html_content': '渲染后的HTML内容',
                'plain_content': '渲染后的纯文本内容'
            }
        """
        # 构建变量字典
        variables = {
            # 收件人基本信息
            'email': recipient.email,
            'name': recipient.name or recipient.email.split('@')[0],
            'company': recipient.company or '',
            'position': recipient.position or '',
            'phone': recipient.phone or '',
            'group': recipient.group or '',
            
            # 收件人对象
            'recipient': {
                'email': recipient.email,
                'name': recipient.name,
                'company': recipient.company,
                'position': recipient.position,
                'phone': recipient.phone,
                'group': recipient.group
            },
            
            # 当前时间
            'now': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'today': datetime.now().strftime('%Y-%m-%d'),
            
            # 自定义字段
            **(recipient.custom_fields or {}),
            
            # 传入的自定义变量（优先级最高）
            **(custom_variables or {})
        }
        
        # 渲染各部分内容
        rendered = {
            'subject': self.parser.render(template.subject, variables),
            'html_content': self.parser.render(template.html_content or '', variables),
            'plain_content': self.parser.render(template.plain_content or '', variables)
        }
        
        # 添加追踪像素（如果启用了追踪且提供了URL）
        if tracking_pixel_url and template.enable_tracking and rendered['html_content']:
            tracking_pixel = f'<img src="{tracking_pixel_url}" width="1" height="1" alt="" style="display:none;" />'
            
            # 在 </body> 前插入，或直接追加到末尾
            if '</body>' in rendered['html_content']:
                rendered['html_content'] = rendered['html_content'].replace(
                    '</body>', f'{tracking_pixel}</body>'
                )
            else:
                rendered['html_content'] += tracking_pixel
        
        return rendered
    
    def validate_and_render(self, template: EmailTemplate, recipient: Recipient,
                             custom_variables: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        验证模板并尝试渲染（用于测试）
        
        Args:
            template: 邮件模板
            recipient: 收件人对象
            custom_variables: 自定义变量
            
        Returns:
            包含验证和渲染结果的字典
        """
        validation = self.parser.validate_template(template)
        
        if not validation['valid']:
            return {
                'success': False,
                'validation': validation,
                'rendered': None
            }
        
        try:
            rendered = self.render_template(template, recipient, custom_variables)
            return {
                'success': True,
                'validation': validation,
                'rendered': rendered
            }
        except Exception as e:
            return {
                'success': False,
                'validation': validation,
                'rendered': None,
                'error': str(e)
            }


# 全局模板管理器实例
_template_manager: Optional[TemplateManager] = None


def get_template_manager(templates_file: str = None) -> TemplateManager:
    """
    获取全局模板管理器实例（单例模式）
    
    Args:
        templates_file: 模板文件路径（仅首次调用时有效）
        
    Returns:
        模板管理器实例
    """
    global _template_manager
    if _template_manager is None:
        if templates_file:
            _template_manager = TemplateManager(templates_file)
        else:
            from config import get_system_config
            _template_manager = TemplateManager(get_system_config().templates_file)
    return _template_manager


if __name__ == "__main__":
    # 测试模板解析器
    print("=== 测试模板解析器 ===")
    parser = TemplateParser()
    
    test_content = """
    尊敬的 {{name}}，
    
    欢迎加入 {{company}}！
    
    您的职位是 {{position}}，邮箱是 ${email}。
    
    请于 {{now}} 之前完成注册。
    """
    
    variables = parser.extract_variables(test_content)
    print(f"提取的变量: {variables}")
    
    test_vars = {
        'name': '张三',
        'company': '示例科技有限公司',
        'position': '高级工程师',
        'email': 'zhangsan@example.com',
        'now': '2024-01-15 10:00:00'
    }
    
    rendered = parser.render(test_content, test_vars)
    print(f"\n渲染结果:\n{rendered}")
    
    print("\n=== 测试模板管理器 ===")
    manager = TemplateManager("./data/templates.json")
    
    # 创建测试模板
    template = manager.create_template(
        name="测试欢迎邮件",
        subject="欢迎 {{name}} 加入 {{company}}",
        html_content="""<html>
        <body>
            <h1>欢迎 {{name}}！</h1>
            <p>您已成功注册为 {{company}} 的会员。</p>
            <p>您的注册邮箱：{{email}}</p>
            <p>注册时间：{{now}}</p>
        </body>
        </html>""",
        plain_content="欢迎 {{name}}！\n\n您已成功注册为 {{company}} 的会员。\n邮箱：{{email}}",
        enable_tracking=True
    )
    
    print(f"创建模板: {template.name}")
    print(f"模板ID: {template.id}")
    print(f"变量列表: {template.variables}")
    
    # 验证模板
    validation = parser.validate_template(template)
    print(f"\n模板验证结果:")
    print(f"  有效: {validation['valid']}")
    print(f"  错误: {validation['errors']}")
    print(f"  警告: {validation['warnings']}")
    print(f"  变量: {validation['variables']}")
    
    # 测试渲染
    recipient = Recipient(
        email="lisi@example.com",
        name="李四",
        company="创新科技",
        position="产品经理"
    )
    
    rendered = manager.render_template(
        template=template,
        recipient=recipient,
        tracking_pixel_url="http://localhost:8080/track/abc123"
    )
    
    print(f"\n渲染后的主题: {rendered['subject']}")
    print(f"渲染后的HTML内容包含追踪像素: {'track' in rendered['html_content']}")
    
    # 保存模板
    manager._save_templates()
    print(f"\n模板已保存到: {manager.templates_file}")
    
    # 列出所有模板
    templates = manager.list_templates()
    print(f"\n当前模板数量: {len(templates)}")
    for t in templates:
        print(f"  - {t.name} (ID: {t.id[:8]}...)")
