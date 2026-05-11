#!/usr/bin/env python3
"""
备份数据访问工具GUI
用于通过图形界面打开并访问已还原的备份数据
"""

import json
from app.core.logger import logger
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any, Dict

from app.tools.backup_access_tool import BackupAccessTool

# 配置日志
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
# logger migrated to app.core.logger
class BackupAccessGUI:
    """备份数据访问工具GUI"""

    def __init__(self, root):
        self.root = root
        self.root.title("备份数据访问工具")
        self.root.geometry("800x600")
        self.root.resizable(True, True)

        self.tool = BackupAccessTool()
        self.backup_file = ""

        self.create_widgets()

    def create_widgets(self):
        """创建GUI组件"""
        # 主框架
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 文件选择区域
        file_frame = ttk.LabelFrame(main_frame, text="文件选择", padding="10")
        file_frame.pack(fill=tk.X, pady=5)

        self.file_path_var = tk.StringVar()
        file_entry = ttk.Entry(file_frame, textvariable=self.file_path_var, width=60)
        file_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)

        browse_button = ttk.Button(file_frame, text="浏览", command=self.browse_file)
        browse_button.pack(side=tk.RIGHT, padx=5)

        # 操作按钮区域
        button_frame = ttk.Frame(main_frame, padding="10")
        button_frame.pack(fill=tk.X, pady=5)

        validate_button = ttk.Button(
            button_frame, text="验证备份文件", command=self.validate_backup
        )
        validate_button.pack(side=tk.LEFT, padx=5)

        preview_button = ttk.Button(button_frame, text="预览备份数据", command=self.preview_backup)
        preview_button.pack(side=tk.LEFT, padx=5)

        import_button = ttk.Button(button_frame, text="导入备份数据", command=self.import_backup)
        import_button.pack(side=tk.LEFT, padx=5)

        list_systems_button = ttk.Button(
            button_frame, text="列出支持的系统", command=self.list_systems
        )
        list_systems_button.pack(side=tk.LEFT, padx=5)

        # 结果显示区域
        result_frame = ttk.LabelFrame(main_frame, text="操作结果", padding="10")
        result_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        # 结果文本框
        self.result_text = tk.Text(result_frame, wrap=tk.WORD, height=20)
        self.result_text.pack(fill=tk.BOTH, expand=True)

        # 滚动条
        scrollbar = ttk.Scrollbar(self.result_text, command=self.result_text.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.result_text.config(yscrollcommand=scrollbar.set)

    def browse_file(self):
        """浏览文件"""
        file_path = filedialog.askopenfilename(
            title="选择备份文件", filetypes=[("JSON文件", "*.json"), ("所有文件", "*.*")]
        )
        if file_path:
            self.file_path_var.set(file_path)
            self.backup_file = file_path

    def validate_backup(self):
        """验证备份文件"""
        if not self.backup_file:
            messagebox.showwarning("警告", "请先选择备份文件")
            return

        try:
            result = self.tool.validate_backup_file(self.backup_file)
            self.display_result(result)

            if result.get("success"):
                messagebox.showinfo("成功", "备份文件验证通过")
            else:
                messagebox.showerror("错误", result.get("error"))
        except Exception as e:
            messagebox.showerror("错误", f"验证失败: {str(e)}")
            logger.error(f"验证备份文件失败: {str(e)}")

    def preview_backup(self):
        """预览备份数据"""
        if not self.backup_file:
            messagebox.showwarning("警告", "请先选择备份文件")
            return

        try:
            result = self.tool.preview_backup_data(self.backup_file)
            self.display_result(result)

            if result.get("success"):
                messagebox.showinfo("成功", "备份数据预览完成")
            else:
                messagebox.showerror("错误", result.get("error"))
        except Exception as e:
            messagebox.showerror("错误", f"预览失败: {str(e)}")
            logger.error(f"预览备份数据失败: {str(e)}")

    def import_backup(self):
        """导入备份数据"""
        if not self.backup_file:
            messagebox.showwarning("警告", "请先选择备份文件")
            return

        try:
            result = self.tool.import_backup_data(self.backup_file)
            self.display_result(result)

            if result.get("success"):
                messagebox.showinfo("成功", result.get("message"))
            else:
                messagebox.showerror("错误", result.get("error"))
        except Exception as e:
            messagebox.showerror("错误", f"导入失败: {str(e)}")
            logger.error(f"导入备份数据失败: {str(e)}")

    def list_systems(self):
        """列出支持的系统"""
        try:
            systems = self.tool.list_supported_systems()
            result = {"success": True, "systems": systems}
            self.display_result(result)
            messagebox.showinfo("成功", "支持的系统列表获取完成")
        except Exception as e:
            messagebox.showerror("错误", f"获取系统列表失败: {str(e)}")
            logger.error(f"列出支持的系统失败: {str(e)}")

    def display_result(self, result: Dict[str, Any]):
        """显示操作结果"""
        self.result_text.delete(1.0, tk.END)
        result_str = json.dumps(result, indent=2, ensure_ascii=False)
        self.result_text.insert(tk.END, result_str)


def main():
    """主函数"""
    root = tk.Tk()
    app = BackupAccessGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
