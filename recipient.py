#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能邮件批量发送与监控系统 - 收件人管理模块
负责收件人的导入、导出、管理和验证
支持CSV、Excel等多种格式
"""

import csv
import json
import re
from typing import Dict, Any, List, Optional, Set, Tuple
from pathlib import Path
from datetime import datetime

from models import Recipient


class EmailValidator:
    """
    邮箱验证器类
    提供邮箱格式验证和域名检查功能
    """
    
    # 邮箱正则表达式（RFC 5322 兼容的简化版本）
    EMAIL_PATTERN = re.compile(
        r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    )
    
    # 常见的临时邮箱域名（用于过滤）
    TEMP_EMAIL_DOMAINS = {
        'tempmail.com', 'guerrillamail.com', 'mailinator.com',
        'trashmail.com', 'temp-mail.org', 'fakeinbox.com',
        '10minutemail.com', 'throwawayemail.com', 'dispostable.com'
    }
    
    @classmethod
    def is_valid_format(cls, email: str) -> bool:
        """
        验证邮箱格式是否有效
        
        Args:
            email: 邮箱地址
            
        Returns:
            True如果格式有效，否则False
        """
        if not email or not isinstance(email, str):
            return False
        
        email = email.strip().lower()
        
        if not cls.EMAIL_PATTERN.match(email):
            return False
        
        return True
    
    @classmethod
    def is_temp_email(cls, email: str) -> bool:
        """
        检查是否为临时邮箱
        
        Args:
            email: 邮箱地址
            
        Returns:
            True如果是临时邮箱，否则False
        """
        if not email or '@' not in email:
            return False
        
        domain = email.split('@')[1].lower()
        return domain in cls.TEMP_EMAIL_DOMAINS
    
    @classmethod
    def validate(cls, email: str, check_temp: bool = True) -> Dict[str, Any]:
        """
        完整的邮箱验证
        
        Args:
            email: 邮箱地址
            check_temp: 是否检查临时邮箱
            
        Returns:
            包含验证结果的字典:
            {
                'valid': bool,
                'email': str (规范化后的邮箱),
                'errors': List[str],
                'warnings': List[str]
            }
        """
        result = {
            'valid': False,
            'email': email,
            'errors': [],
            'warnings': []
        }
        
        if not email:
            result['errors'].append("邮箱地址为空")
            return result
        
        # 规范化邮箱
        normalized = email.strip().lower()
        result['email'] = normalized
        
        # 格式验证
        if not cls.is_valid_format(normalized):
            result['errors'].append("邮箱格式无效")
            return result
        
        # 检查临时邮箱
        if check_temp and cls.is_temp_email(normalized):
            result['warnings'].append("检测到临时邮箱地址")
        
        result['valid'] = True
        return result


class RecipientImporter:
    """
    收件人导入器类
    支持从多种格式导入收件人
    """
    
    # 默认的CSV字段映射
    DEFAULT_CSV_FIELDS = {
        'email': ['email', '邮箱', '电子邮件', 'e-mail', 'mail'],
        'name': ['name', '姓名', '名字', '收件人'],
        'company': ['company', '公司', '企业', '单位'],
        'position': ['position', '职位', '职务', '岗位'],
        'phone': ['phone', '电话', '手机', 'mobile', 'tel'],
        'group': ['group', '分组', '组别', '分类']
    }
    
    def __init__(self):
        """
        初始化导入器
        """
        self.validator = EmailValidator()
    
    def _detect_field_mapping(self, headers: List[str]) -> Dict[str, str]:
        """
        根据表头自动检测字段映射
        
        Args:
            headers: CSV文件的表头列表
            
        Returns:
            字段映射字典：{标准字段名: CSV列名}
        """
        mapping = {}
        headers_lower = {h.lower(): h for h in headers}
        
        for standard_field, possible_names in self.DEFAULT_CSV_FIELDS.items():
            for possible_name in possible_names:
                if possible_name.lower() in headers_lower:
                    mapping[standard_field] = headers_lower[possible_name.lower()]
                    break
        
        return mapping
    
    def _parse_custom_fields(self, row: Dict[str, Any],
                              standard_fields: Set[str]) -> Dict[str, Any]:
        """
        解析自定义字段（不在标准字段中的列）
        
        Args:
            row: CSV行数据
            standard_fields: 标准字段名集合
            
        Returns:
            自定义字段字典
        """
        custom = {}
        for key, value in row.items():
            if key.lower() not in standard_fields and value:
                # 尝试转换数据类型
                str_value = str(value).strip()
                if str_value.lower() in ('true', 'yes', '是'):
                    custom[key] = True
                elif str_value.lower() in ('false', 'no', '否'):
                    custom[key] = False
                elif str_value.isdigit():
                    custom[key] = int(str_value)
                else:
                    try:
                        custom[key] = float(str_value)
                    except ValueError:
                        custom[key] = str_value
        return custom
    
    def import_from_csv(self, filepath: str,
                        field_mapping: Dict[str, str] = None,
                        has_header: bool = True,
                        encoding: str = 'utf-8',
                        check_temp_email: bool = True) -> Dict[str, Any]:
        """
        从CSV文件导入收件人
        
        Args:
            filepath: CSV文件路径
            field_mapping: 字段映射字典（可选，自动检测）
            has_header: 是否有表头
            encoding: 文件编码
            check_temp_email: 是否检查临时邮箱
            
        Returns:
            包含导入结果的字典:
            {
                'success': bool,
                'total': int,
                'valid': int,
                'invalid': int,
                'recipients': List[Recipient],
                'errors': List[Dict],
                'warnings': List[Dict]
            }
        """
        result = {
            'success': False,
            'total': 0,
            'valid': 0,
            'invalid': 0,
            'recipients': [],
            'errors': [],
            'warnings': []
        }
        
        file_path = Path(filepath)
        if not file_path.exists():
            result['errors'].append(f"文件不存在: {filepath}")
            return result
        
        try:
            with open(file_path, 'r', encoding=encoding, newline='') as f:
                if has_header:
                    reader = csv.DictReader(f)
                    
                    # 自动检测字段映射（如果未提供）
                    if not field_mapping:
                        field_mapping = self._detect_field_mapping(reader.fieldnames or [])
                    
                    standard_fields = set(
                        k.lower() for k in self.DEFAULT_CSV_FIELDS.keys()
                    )
                    
                    for row_num, row in enumerate(reader, start=2):  # 从第2行开始（跳过表头）
                        result['total'] += 1
                        
                        # 构建收件人数据
                        recipient_data = {}
                        for standard_field, csv_field in field_mapping.items():
                            if csv_field in row:
                                recipient_data[standard_field] = str(row[csv_field]).strip()
                        
                        # 必须有邮箱
                        if 'email' not in recipient_data or not recipient_data['email']:
                            result['invalid'] += 1
                            result['errors'].append({
                                'row': row_num,
                                'error': "缺少邮箱地址"
                            })
                            continue
                        
                        # 验证邮箱
                        email = recipient_data['email']
                        validation = self.validator.validate(email, check_temp_email)
                        
                        if not validation['valid']:
                            result['invalid'] += 1
                            result['errors'].append({
                                'row': row_num,
                                'email': email,
                                'error': validation['errors']
                            })
                            continue
                        
                        # 使用规范化后的邮箱
                        recipient_data['email'] = validation['email']
                        
                        # 解析自定义字段
                        recipient_data['custom_fields'] = self._parse_custom_fields(
                            row, standard_fields
                        )
                        
                        # 创建收件人对象
                        recipient = Recipient(**recipient_data)
                        result['recipients'].append(recipient)
                        result['valid'] += 1
                        
                        # 添加警告
                        if validation['warnings']:
                            result['warnings'].append({
                                'row': row_num,
                                'email': validation['email'],
                                'warning': validation['warnings']
                            })
                
                else:
                    # 无表头模式，假设第一列是邮箱
                    reader = csv.reader(f)
                    for row_num, row in enumerate(reader, start=1):
                        if not row:
                            continue
                        
                        result['total'] += 1
                        email = str(row[0]).strip() if row else ""
                        
                        if not email:
                            result['invalid'] += 1
                            result['errors'].append({
                                'row': row_num,
                                'error': "缺少邮箱地址"
                            })
                            continue
                        
                        validation = self.validator.validate(email, check_temp_email)
                        
                        if not validation['valid']:
                            result['invalid'] += 1
                            result['errors'].append({
                                'row': row_num,
                                'email': email,
                                'error': validation['errors']
                            })
                            continue
                        
                        # 从其他列提取可能的信息
                        recipient_data = {'email': validation['email']}
                        if len(row) >= 2 and row[1]:
                            recipient_data['name'] = str(row[1]).strip()
                        if len(row) >= 3 and row[2]:
                            recipient_data['company'] = str(row[2]).strip()
                        
                        recipient = Recipient(**recipient_data)
                        result['recipients'].append(recipient)
                        result['valid'] += 1
            
            result['success'] = True
            
        except UnicodeDecodeError:
            result['errors'].append(f"文件编码错误，请尝试使用其他编码（如gbk）: {filepath}")
        except csv.Error as e:
            result['errors'].append(f"CSV解析错误: {str(e)}")
        except Exception as e:
            result['errors'].append(f"导入失败: {str(e)}")
        
        return result
    
    def import_from_excel(self, filepath: str,
                          sheet_name: str = None,
                          field_mapping: Dict[str, str] = None,
                          has_header: bool = True,
                          check_temp_email: bool = True) -> Dict[str, Any]:
        """
        从Excel文件导入收件人
        
        Args:
            filepath: Excel文件路径
            sheet_name: 工作表名称（可选，默认第一个）
            field_mapping: 字段映射
            has_header: 是否有表头
            check_temp_email: 是否检查临时邮箱
            
        Returns:
            导入结果字典
        """
        result = {
            'success': False,
            'total': 0,
            'valid': 0,
            'invalid': 0,
            'recipients': [],
            'errors': [],
            'warnings': []
        }
        
        try:
            # 尝试导入openpyxl
            try:
                import openpyxl
            except ImportError:
                result['errors'].append("需要安装openpyxl库: pip install openpyxl")
                return result
            
            file_path = Path(filepath)
            if not file_path.exists():
                result['errors'].append(f"文件不存在: {filepath}")
                return result
            
            wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
            
            # 选择工作表
            if sheet_name:
                if sheet_name not in wb.sheetnames:
                    result['errors'].append(f"工作表不存在: {sheet_name}")
                    return result
                ws = wb[sheet_name]
            else:
                ws = wb.active
            
            # 获取所有数据
            rows = list(ws.iter_rows(values_only=True))
            
            if not rows:
                result['errors'].append("Excel文件为空")
                return result
            
            standard_fields = set(k.lower() for k in self.DEFAULT_CSV_FIELDS.keys())
            
            if has_header:
                # 解析表头
                headers = [str(h).strip() if h is not None else "" for h in rows[0]]
                
                # 自动检测字段映射
                if not field_mapping:
                    field_mapping = self._detect_field_mapping(headers)
                
                # 处理数据行
                for row_num in range(1, len(rows)):
                    row_data = rows[row_num]
                    result['total'] += 1
                    
                    # 构建行字典
                    row_dict = {}
                    for col_idx, header in enumerate(headers):
                        if col_idx < len(row_data):
                            value = row_data[col_idx]
                            row_dict[header] = str(value).strip() if value is not None else ""
                    
                    # 构建收件人数据
                    recipient_data = {}
                    for standard_field, excel_field in field_mapping.items():
                        if excel_field in row_dict:
                            recipient_data[standard_field] = row_dict[excel_field]
                    
                    # 必须有邮箱
                    if 'email' not in recipient_data or not recipient_data['email']:
                        result['invalid'] += 1
                        result['errors'].append({
                            'row': row_num + 1,
                            'error': "缺少邮箱地址"
                        })
                        continue
                    
                    # 验证邮箱
                    email = recipient_data['email']
                    validation = self.validator.validate(email, check_temp_email)
                    
                    if not validation['valid']:
                        result['invalid'] += 1
                        result['errors'].append({
                            'row': row_num + 1,
                            'email': email,
                            'error': validation['errors']
                        })
                        continue
                    
                    recipient_data['email'] = validation['email']
                    recipient_data['custom_fields'] = self._parse_custom_fields(
                        row_dict, standard_fields
                    )
                    
                    recipient = Recipient(**recipient_data)
                    result['recipients'].append(recipient)
                    result['valid'] += 1
                    
                    if validation['warnings']:
                        result['warnings'].append({
                            'row': row_num + 1,
                            'email': validation['email'],
                            'warning': validation['warnings']
                        })
            else:
                # 无表头模式
                for row_num, row_data in enumerate(rows):
                    if not row_data or not row_data[0]:
                        continue
                    
                    result['total'] += 1
                    email = str(row_data[0]).strip() if row_data[0] else ""
                    
                    validation = self.validator.validate(email, check_temp_email)
                    
                    if not validation['valid']:
                        result['invalid'] += 1
                        result['errors'].append({
                            'row': row_num + 1,
                            'email': email,
                            'error': validation['errors']
                        })
                        continue
                    
                    recipient_data = {'email': validation['email']}
                    if len(row_data) >= 2 and row_data[1]:
                        recipient_data['name'] = str(row_data[1]).strip()
                    if len(row_data) >= 3 and row_data[2]:
                        recipient_data['company'] = str(row_data[2]).strip()
                    
                    recipient = Recipient(**recipient_data)
                    result['recipients'].append(recipient)
                    result['valid'] += 1
            
            wb.close()
            result['success'] = True
            
        except Exception as e:
            result['errors'].append(f"Excel导入失败: {str(e)}")
        
        return result
    
    def import_from_json(self, filepath: str,
                        check_temp_email: bool = True) -> Dict[str, Any]:
        """
        从JSON文件导入收件人
        
        Args:
            filepath: JSON文件路径
            check_temp_email: 是否检查临时邮箱
            
        Returns:
            导入结果字典
        """
        result = {
            'success': False,
            'total': 0,
            'valid': 0,
            'invalid': 0,
            'recipients': [],
            'errors': [],
            'warnings': []
        }
        
        file_path = Path(filepath)
        if not file_path.exists():
            result['errors'].append(f"文件不存在: {filepath}")
            return result
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # 支持列表或单个对象
            if isinstance(data, dict):
                data = [data]
            
            if not isinstance(data, list):
                result['errors'].append("JSON格式错误，应为数组")
                return result
            
            for item_num, item in enumerate(data):
                result['total'] += 1
                
                if not isinstance(item, dict):
                    result['invalid'] += 1
                    result['errors'].append({
                        'item': item_num,
                        'error': "数据格式错误，应为对象"
                    })
                    continue
                
                # 提取邮箱
                email = item.get('email', item.get('邮箱', ''))
                if not email:
                    result['invalid'] += 1
                    result['errors'].append({
                        'item': item_num,
                        'error': "缺少邮箱地址"
                    })
                    continue
                
                validation = self.validator.validate(email, check_temp_email)
                
                if not validation['valid']:
                    result['invalid'] += 1
                    result['errors'].append({
                        'item': item_num,
                        'email': email,
                        'error': validation['errors']
                    })
                    continue
                
                # 构建收件人数据
                recipient_data = {
                    'email': validation['email'],
                    'name': item.get('name', item.get('姓名', '')),
                    'company': item.get('company', item.get('公司', '')),
                    'position': item.get('position', item.get('职位', '')),
                    'phone': item.get('phone', item.get('电话', '')),
                    'group': item.get('group', item.get('分组', '')),
                    'custom_fields': {}
                }
                
                # 自定义字段：除标准字段外的所有字段
                standard_keys = {'email', 'name', 'company', 'position', 'phone', 'group',
                                '邮箱', '姓名', '公司', '职位', '电话', '分组'}
                for key, value in item.items():
                    if key not in standard_keys:
                        recipient_data['custom_fields'][key] = value
                
                recipient = Recipient(**recipient_data)
                result['recipients'].append(recipient)
                result['valid'] += 1
                
                if validation['warnings']:
                    result['warnings'].append({
                        'item': item_num,
                        'email': validation['email'],
                        'warning': validation['warnings']
                    })
            
            result['success'] = True
            
        except json.JSONDecodeError as e:
            result['errors'].append(f"JSON解析错误: {str(e)}")
        except Exception as e:
            result['errors'].append(f"导入失败: {str(e)}")
        
        return result
    
    def import_from_text(self, text: str,
                        separator: str = None,
                        check_temp_email: bool = True) -> Dict[str, Any]:
        """
        从纯文本导入收件人
        
        Args:
            text: 文本内容
            separator: 分隔符（默认自动检测：逗号、分号、换行）
            check_temp_email: 是否检查临时邮箱
            
        Returns:
            导入结果字典
        """
        result = {
            'success': False,
            'total': 0,
            'valid': 0,
            'invalid': 0,
            'recipients': [],
            'errors': [],
            'warnings': []
        }
        
        if not text or not text.strip():
            result['errors'].append("文本内容为空")
            return result
        
        # 自动检测分隔符
        if separator is None:
            # 统计各种分隔符出现的次数
            separators = ['\n', ',', ';', '\t', '|']
            counts = {sep: text.count(sep) for sep in separators}
            
            # 选择出现最多的分隔符
            separator = max(counts.items(), key=lambda x: x[1])[0]
        
        # 分割文本
        items = text.split(separator)
        
        for item_num, item in enumerate(items):
            item = item.strip()
            if not item:
                continue
            
            result['total'] += 1
            
            # 尝试解析格式：邮箱 <姓名> 或 邮箱,姓名
            # 格式1: "张三 <zhangsan@example.com>"
            match = re.match(r'^([^<]+)\s*<([^>]+)>$', item)
            if match:
                name = match.group(1).strip()
                email = match.group(2).strip()
            else:
                # 格式2: "zhangsan@example.com,张三" 或简单的邮箱
                parts = item.split(',', 1)
                email = parts[0].strip()
                name = parts[1].strip() if len(parts) > 1 else ""
            
            validation = self.validator.validate(email, check_temp_email)
            
            if not validation['valid']:
                result['invalid'] += 1
                result['errors'].append({
                    'item': item_num,
                    'email': email,
                    'error': validation['errors']
                })
                continue
            
            recipient = Recipient(
                email=validation['email'],
                name=name
            )
            result['recipients'].append(recipient)
            result['valid'] += 1
            
            if validation['warnings']:
                result['warnings'].append({
                    'item': item_num,
                    'email': validation['email'],
                    'warning': validation['warnings']
                })
        
        result['success'] = True
        return result


class RecipientManager:
    """
    收件人管理器类
    负责收件人的增删改查、分组管理和导出
    """
    
    def __init__(self, recipients_file: str = "./data/recipients.csv"):
        """
        初始化收件人管理器
        
        Args:
            recipients_file: 收件人存储文件路径
        """
        self.recipients_file = Path(recipients_file)
        self.recipients: Dict[str, Recipient] = {}
        self.importer = RecipientImporter()
        self._load_recipients()
    
    def _load_recipients(self) -> None:
        """
        从文件加载收件人
        """
        if not self.recipients_file.exists():
            return
        
        # 尝试CSV格式
        if self.recipients_file.suffix == '.csv':
            result = self.importer.import_from_csv(
                str(self.recipients_file),
                check_temp_email=False
            )
            if result['success']:
                for recipient in result['recipients']:
                    self.recipients[recipient.id] = recipient
    
    def _save_recipients(self) -> None:
        """
        保存收件人到文件
        """
        self.recipients_file.parent.mkdir(parents=True, exist_ok=True)
        
        # 保存为CSV
        with open(self.recipients_file, 'w', encoding='utf-8', newline='') as f:
            fieldnames = ['email', 'name', 'company', 'position', 'phone', 'group']
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
            
            writer.writeheader()
            for recipient in self.recipients.values():
                writer.writerow({
                    'email': recipient.email,
                    'name': recipient.name,
                    'company': recipient.company,
                    'position': recipient.position,
                    'phone': recipient.phone,
                    'group': recipient.group
                })
    
    def add_recipient(self, email: str, name: str = "",
                      company: str = "", position: str = "",
                      phone: str = "", group: str = "",
                      custom_fields: Dict[str, Any] = None) -> Tuple[bool, str]:
        """
        添加单个收件人
        
        Args:
            email: 邮箱地址
            name: 姓名
            company: 公司
            position: 职位
            phone: 电话
            group: 分组
            custom_fields: 自定义字段
            
        Returns:
            (是否成功, 消息或ID)
        """
        # 验证邮箱
        validation = self.importer.validator.validate(email)
        if not validation['valid']:
            return False, f"邮箱无效: {validation['errors']}"
        
        # 检查是否已存在
        existing = [r for r in self.recipients.values() if r.email.lower() == validation['email'].lower()]
        if existing:
            return False, f"邮箱已存在: {validation['email']}"
        
        recipient = Recipient(
            email=validation['email'],
            name=name,
            company=company,
            position=position,
            phone=phone,
            group=group,
            custom_fields=custom_fields or {}
        )
        
        self.recipients[recipient.id] = recipient
        self._save_recipients()
        
        return True, recipient.id
    
    def get_recipient(self, recipient_id: str) -> Optional[Recipient]:
        """
        根据ID获取收件人
        
        Args:
            recipient_id: 收件人ID
            
        Returns:
            收件人实例，不存在返回None
        """
        return self.recipients.get(recipient_id)
    
    def get_recipient_by_email(self, email: str) -> Optional[Recipient]:
        """
        根据邮箱获取收件人
        
        Args:
            email: 邮箱地址
            
        Returns:
            收件人实例，不存在返回None
        """
        email_lower = email.lower()
        for recipient in self.recipients.values():
            if recipient.email.lower() == email_lower:
                return recipient
        return None
    
    def list_recipients(self, group: str = None) -> List[Recipient]:
        """
        列出所有收件人
        
        Args:
            group: 分组筛选（可选）
            
        Returns:
            收件人列表
        """
        recipients = list(self.recipients.values())
        
        if group:
            recipients = [r for r in recipients if r.group == group]
        
        # 按创建时间排序
        recipients.sort(key=lambda r: r.created_at, reverse=True)
        
        return recipients
    
    def list_groups(self) -> List[str]:
        """
        列出所有分组
        
        Returns:
            分组名称列表
        """
        groups = set()
        for recipient in self.recipients.values():
            if recipient.group:
                groups.add(recipient.group)
        return sorted(groups)
    
    def update_recipient(self, recipient_id: str, **kwargs) -> bool:
        """
        更新收件人信息
        
        Args:
            recipient_id: 收件人ID
            **kwargs: 要更新的字段
            
        Returns:
            True如果成功
        """
        recipient = self.recipients.get(recipient_id)
        if not recipient:
            return False
        
        allowed_fields = ['name', 'company', 'position', 'phone', 'group', 'custom_fields']
        
        for key, value in kwargs.items():
            if key in allowed_fields:
                setattr(recipient, key, value)
        
        self._save_recipients()
        return True
    
    def delete_recipient(self, recipient_id: str) -> bool:
        """
        删除收件人
        
        Args:
            recipient_id: 收件人ID
            
        Returns:
            True如果成功
        """
        if recipient_id in self.recipients:
            del self.recipients[recipient_id]
            self._save_recipients()
            return True
        return False
    
    def import_from_file(self, filepath: str, **kwargs) -> Dict[str, Any]:
        """
        从文件导入收件人（自动识别格式）
        
        Args:
            filepath: 文件路径
            **kwargs: 传递给具体导入器的参数
            
        Returns:
            导入结果字典
        """
        file_path = Path(filepath)
        suffix = file_path.suffix.lower()
        
        if suffix == '.csv':
            result = self.importer.import_from_csv(filepath, **kwargs)
        elif suffix in ('.xlsx', '.xls'):
            result = self.importer.import_from_excel(filepath, **kwargs)
        elif suffix == '.json':
            result = self.importer.import_from_json(filepath, **kwargs)
        else:
            # 默认尝试文本格式
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    text = f.read()
                result = self.importer.import_from_text(text, **kwargs)
            except Exception as e:
                result = {
                    'success': False,
                    'total': 0,
                    'valid': 0,
                    'invalid': 0,
                    'recipients': [],
                    'errors': [f"不支持的文件格式或读取失败: {str(e)}"],
                    'warnings': []
                }
        
        # 将导入的收件人添加到管理器
        if result['success'] and result['recipients']:
            for recipient in result['recipients']:
                # 检查是否已存在
                existing = [r for r in self.recipients.values() 
                           if r.email.lower() == recipient.email.lower()]
                if not existing:
                    self.recipients[recipient.id] = recipient
            
            self._save_recipients()
        
        return result
    
    def export_to_csv(self, filepath: str, recipients: List[Recipient] = None) -> bool:
        """
        导出收件人到CSV
        
        Args:
            filepath: 输出文件路径
            recipients: 要导出的收件人列表（默认全部）
            
        Returns:
            True如果成功
        """
        try:
            export_list = recipients if recipients else self.list_recipients()
            
            output_path = Path(filepath)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            
            with open(output_path, 'w', encoding='utf-8', newline='') as f:
                fieldnames = ['email', 'name', 'company', 'position', 'phone', 'group']
                writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
                
                writer.writeheader()
                for recipient in export_list:
                    writer.writerow({
                        'email': recipient.email,
                        'name': recipient.name,
                        'company': recipient.company,
                        'position': recipient.position,
                        'phone': recipient.phone,
                        'group': recipient.group
                    })
            
            return True
        except Exception as e:
            print(f"导出失败: {e}")
            return False
    
    def get_statistics(self) -> Dict[str, Any]:
        """
        获取收件人统计信息
        
        Returns:
            统计信息字典
        """
        recipients = list(self.recipients.values())
        
        # 按分组统计
        group_stats = {}
        for recipient in recipients:
            group = recipient.group or '未分组'
            if group not in group_stats:
                group_stats[group] = 0
            group_stats[group] += 1
        
        # 按域名统计
        domain_stats = {}
        for recipient in recipients:
            if '@' in recipient.email:
                domain = recipient.email.split('@')[1].lower()
                if domain not in domain_stats:
                    domain_stats[domain] = 0
                domain_stats[domain] += 1
        
        # 取Top 10域名
        top_domains = sorted(domain_stats.items(), key=lambda x: x[1], reverse=True)[:10]
        
        return {
            'total': len(recipients),
            'groups': group_stats,
            'top_domains': dict(top_domains)
        }


# 全局收件人管理器实例
_recipient_manager: Optional[RecipientManager] = None


def get_recipient_manager(recipients_file: str = None) -> RecipientManager:
    """
    获取全局收件人管理器实例（单例模式）
    
    Args:
        recipients_file: 收件人文件路径（仅首次调用有效）
        
    Returns:
        收件人管理器实例
    """
    global _recipient_manager
    if _recipient_manager is None:
        if recipients_file:
            _recipient_manager = RecipientManager(recipients_file)
        else:
            from config import get_system_config
            _recipient_manager = RecipientManager(get_system_config().recipients_file)
    return _recipient_manager


if __name__ == "__main__":
    # 测试邮箱验证
    print("=== 测试邮箱验证 ===")
    validator = EmailValidator()
    
    test_emails = [
        "test@example.com",
        "invalid-email",
        "user@localhost",
        "test@tempmail.com"
    ]
    
    for email in test_emails:
        result = validator.validate(email)
        print(f"\n邮箱: {email}")
        print(f"  有效: {result['valid']}")
        print(f"  错误: {result['errors']}")
        print(f"  警告: {result['warnings']}")
    
    print("\n=== 测试文本导入 ===")
    importer = RecipientImporter()
    
    test_text = """
    张三 <zhangsan@example.com>
    lisi@example.com,李四
    wangwu@example.com
    invalid-email
    """
    
    result = importer.import_from_text(test_text)
    print(f"导入结果:")
    print(f"  总数: {result['total']}")
    print(f"  有效: {result['valid']}")
    print(f"  无效: {result['invalid']}")
    print(f"  错误: {result['errors']}")
    
    for recipient in result['recipients']:
        print(f"  - {recipient.name or '(无姓名)'} <{recipient.email}>")
    
    print("\n=== 测试收件人管理器 ===")
    manager = RecipientManager("./data/recipients.csv")
    
    # 添加测试收件人
    success, msg = manager.add_recipient(
        email="manager_test@example.com",
        name="测试用户",
        company="测试公司",
        group="测试分组"
    )
    print(f"添加收件人: {'成功' if success else '失败'} - {msg}")
    
    # 列出所有收件人
    recipients = manager.list_recipients()
    print(f"当前收件人数量: {len(recipients)}")
    
    # 获取统计信息
    stats = manager.get_statistics()
    print(f"统计信息:")
    print(f"  总数: {stats['total']}")
    print(f"  分组统计: {stats['groups']}")
    
    # 测试导出
    if manager.export_to_csv("./data/test_export.csv"):
        print("导出成功: ./data/test_export.csv")
