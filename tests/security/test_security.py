"""
安全扫描套件
检查OWASP Top 10漏洞、密钥配置、代码安全
"""

import os
import re
import json
from pathlib import Path
from typing import List, Dict, Any
from loguru import logger


class SecurityScanner:
    """安全扫描器"""
    
    def __init__(self, project_root: str = "."):
        self.project_root = Path(project_root)
        self.findings: List[Dict[str, Any]] = []
    
    def scan_hardcoded_secrets(self) -> List[Dict[str, Any]]:
        """扫描硬编码的密钥"""
        logger.info("扫描硬编码密钥...")
        
        findings = []
        secret_patterns = [
            (r'api_key\s*=\s*["\']sk-[a-zA-Z0-9]{20,}["\']', "硬编码API密钥"),
            (r'SECRET_KEY\s*=\s*["\']your-', "占位符SECRET_KEY"),
            (r'password\s*=\s*["\'][^"\']{1,20}["\']', "硬编码密码"),
            (r'salt\s*=\s*b["\'][^"\']+["\']', "硬编码Salt"),
            (r'token\s*=\s*["\'][a-zA-Z0-9]{20,}["\']', "硬编码Token"),
        ]
        
        # 扫描Python文件
        for py_file in self.project_root.rglob("*.py"):
            if "node_modules" in str(py_file) or ".git" in str(py_file):
                continue
            
            try:
                content = py_file.read_text(encoding="utf-8")
                for pattern, description in secret_patterns:
                    matches = re.finditer(pattern, content, re.IGNORECASE)
                    for match in matches:
                        findings.append({
                            "type": "hardcoded_secret",
                            "severity": "HIGH",
                            "file": str(py_file.relative_to(self.project_root)),
                            "line": content[:match.start()].count("\n") + 1,
                            "description": description,
                            "match": match.group()[:50] + "..." if len(match.group()) > 50 else match.group(),
                        })
            except Exception as e:
                logger.error(f"扫描文件失败 {py_file}: {e}")
        
        self.findings.extend(findings)
        return findings
    
    def scan_insecure_configurations(self) -> List[Dict[str, Any]]:
        """扫描不安全的配置"""
        logger.info("扫描不安全配置...")
        
        findings = []
        
        # 检查.env文件
        env_file = self.project_root / ".env"
        if env_file.exists():
            content = env_file.read_text(encoding="utf-8")
            
            # 检查不安全的配置项
            insecure_configs = [
                ("SECRET_KEY=your-", "占位符JWT密钥"),
                ("FERNET_KEY=", "空Fernet密钥", lambda x: x.split("=")[1].strip() == ""),
                ("ENABLE_HTTPS=false", "HTTPS未启用"),
                ("DEBUG_MODE=true", "生产环境启用调试模式"),
                ("CORS_ORIGINS=*", "CORS配置过宽"),
            ]
            
            for line_num, line in enumerate(content.split("\n"), 1):
                for config in insecure_configs:
                    if len(config) == 2:
                        pattern, description = config
                        if pattern in line:
                            findings.append({
                                "type": "insecure_config",
                                "severity": "HIGH",
                                "file": ".env",
                                "line": line_num,
                                "description": description,
                                "content": line.strip(),
                            })
                    elif len(config) == 3:
                        pattern, description, check_func = config
                        if pattern.split("=")[0] in line:
                            try:
                                if check_func(line):
                                    findings.append({
                                        "type": "insecure_config",
                                        "severity": "HIGH",
                                        "file": ".env",
                                        "line": line_num,
                                        "description": description,
                                        "content": line.strip(),
                                    })
                            except Exception:
                                pass
        
        self.findings.extend(findings)
        return findings
    
    def scan_sql_injection_risks(self) -> List[Dict[str, Any]]:
        """扫描SQL注入风险"""
        logger.info("扫描SQL注入风险...")
        
        findings = []
        
        # 扫描Python文件中的SQL查询
        for py_file in self.project_root.rglob("*.py"):
            if "node_modules" in str(py_file) or ".git" in str(py_file):
                continue
            
            try:
                content = py_file.read_text(encoding="utf-8")
                
                # 检查不安全的SQL查询模式
                unsafe_patterns = [
                    (r'execute\s*\(\s*["\'].*%s.*["\']', "可能的SQL注入(字符串格式化)"),
                    (r'execute\s*\(\s*f["\'].*{.*}.*["\']', "可能的SQL注入(f-string)"),
                    (r'\.format\s*\(.*\)', "可能的SQL注入(format方法)"),
                ]
                
                for pattern, description in unsafe_patterns:
                    matches = re.finditer(pattern, content, re.IGNORECASE)
                    for match in matches:
                        findings.append({
                            "type": "sql_injection_risk",
                            "severity": "MEDIUM",
                            "file": str(py_file.relative_to(self.project_root)),
                            "line": content[:match.start()].count("\n") + 1,
                            "description": description,
                            "match": match.group()[:100],
                        })
            except Exception as e:
                logger.error(f"扫描文件失败 {py_file}: {e}")
        
        self.findings.extend(findings)
        return findings
    
    def scan_xss_risks(self) -> List[Dict[str, Any]]:
        """扫描XSS风险"""
        logger.info("扫描XSS风险...")
        
        findings = []
        
        # 扫描前端文件
        for tsx_file in self.project_root.rglob("*.tsx"):
            if "node_modules" in str(tsx_file):
                continue
            
            try:
                content = tsx_file.read_text(encoding="utf-8")
                
                # 检查危险的HTML渲染
                unsafe_patterns = [
                    (r'dangerouslySetInnerHTML', "危险的HTML渲染"),
                    (r'innerHTML\s*=', "直接设置innerHTML"),
                ]
                
                for pattern, description in unsafe_patterns:
                    matches = re.finditer(pattern, content, re.IGNORECASE)
                    for match in matches:
                        findings.append({
                            "type": "xss_risk",
                            "severity": "HIGH",
                            "file": str(tsx_file.relative_to(self.project_root)),
                            "line": content[:match.start()].count("\n") + 1,
                            "description": description,
                            "match": match.group(),
                        })
            except Exception as e:
                logger.error(f"扫描文件失败 {tsx_file}: {e}")
        
        self.findings.extend(findings)
        return findings
    
    def scan_authentication_issues(self) -> List[Dict[str, Any]]:
        """扫描认证问题"""
        logger.info("扫描认证问题...")
        
        findings = []
        
        # 检查JWT配置
        jwt_file = self.project_root / "app" / "auth" / "jwt.py"
        if jwt_file.exists():
            content = jwt_file.read_text(encoding="utf-8")
            
            # 检查是否使用了弱算法
            if "HS256" not in content and "RS256" not in content:
                findings.append({
                    "type": "weak_jwt_algorithm",
                    "severity": "MEDIUM",
                    "file": "app/auth/jwt.py",
                    "description": "未使用标准JWT算法",
                })
        
        # 检查密码存储
        security_file = self.project_root / "app" / "utils" / "security.py"
        if security_file.exists():
            content = security_file.read_text(encoding="utf-8")
            
            # 检查是否使用了bcrypt或argon2
            if "bcrypt" not in content and "argon2" not in content and "pbkdf2" not in content:
                findings.append({
                    "type": "weak_password_hashing",
                    "severity": "HIGH",
                    "file": "app/utils/security.py",
                    "description": "未使用强密码哈希算法",
                })
        
        self.findings.extend(findings)
        return findings
    
    def run_all_scans(self) -> Dict[str, Any]:
        """运行所有安全扫描"""
        logger.info("开始运行所有安全扫描...")
        
        self.findings = []
        
        # 执行所有扫描
        hardcoded_secrets = self.scan_hardcoded_secrets()
        insecure_configs = self.scan_insecure_configurations()
        sql_injection = self.scan_sql_injection_risks()
        xss_risks = self.scan_xss_risks()
        auth_issues = self.scan_authentication_issues()
        
        # 统计结果
        severity_counts = {
            "HIGH": len([f for f in self.findings if f.get("severity") == "HIGH"]),
            "MEDIUM": len([f for f in self.findings if f.get("severity") == "MEDIUM"]),
            "LOW": len([f for f in self.findings if f.get("severity") == "LOW"]),
        }
        
        return {
            "total_findings": len(self.findings),
            "severity_counts": severity_counts,
            "findings": self.findings,
            "scan_time": str(Path.cwd()),
        }
    
    def generate_report(self) -> str:
        """生成安全扫描报告"""
        if not self.findings:
            return "未发现问题"
        
        report = []
        report.append("=" * 60)
        report.append("安全扫描报告")
        report.append("=" * 60)
        report.append(f"发现问题总数: {len(self.findings)}")
        report.append("")
        
        # 按严重程度分组
        for severity in ["HIGH", "MEDIUM", "LOW"]:
            severity_findings = [f for f in self.findings if f.get("severity") == severity]
            if severity_findings:
                report.append(f"{severity} 严重问题 ({len(severity_findings)}个)")
                report.append("-" * 60)
                for finding in severity_findings:
                    report.append(f"  类型: {finding.get('type', '未知')}")
                    report.append(f"  文件: {finding.get('file', '未知')}")
                    if "line" in finding:
                        report.append(f"  行号: {finding['line']}")
                    report.append(f"  描述: {finding.get('description', '无描述')}")
                    if "match" in finding:
                        report.append(f"  匹配: {finding['match'][:100]}")
                    report.append("")
        
        report.append("=" * 60)
        
        return "\n".join(report)


def main():
    """主函数"""
    scanner = SecurityScanner()
    
    # 运行所有扫描
    results = scanner.run_all_scans()
    
    # 生成报告
    report = scanner.generate_report()
    print(report)
    
    # 保存结果
    with open("security_scan_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    
    logger.info(f"安全扫描完成,发现{results['total_findings']}个问题")
    logger.info("结果已保存到 security_scan_results.json")


if __name__ == "__main__":
    main()
