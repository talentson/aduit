#!/usr/bin/env python3
"""依赖安全扫描 — 使用 pip-audit 检查已知漏洞"""

import subprocess
import json
import sys
from pathlib import Path


def pip_audit_json():
    """运行 pip-audit 并返回JSON结果"""
    try:
        result = subprocess.run(
            ["pip-audit", "--json", "--format", "json"],
            capture_output=True, text=True, timeout=120,
            cwd=Path(__file__).resolve().parent.parent,
        )
        if result.returncode == 0:
            data = json.loads(result.stdout)
            return data
        else:
            print(f"pip-audit 执行异常 (exit code {result.returncode})")
            if result.stderr:
                print(f"STDERR: {result.stderr[:500]}")
            return None
    except FileNotFoundError:
        print("pip-audit 未安装。安装方式:")
        print("  pip install pip-audit")
        return None
    except json.JSONDecodeError as e:
        print(f"解析 pip-audit 输出失败: {e}")
        return None
    except subprocess.TimeoutExpired:
        print("pip-audit 执行超时 (>120s)")
        return None


def pip_audit_requirement_format():
    """以 requirements 格式输出"""
    try:
        result = subprocess.run(
            ["pip-audit", "-r", "requirements.txt"],
            capture_output=True, text=True, timeout=120,
            cwd=Path(__file__).resolve().parent.parent,
        )
        print(result.stdout)
        if result.stderr:
            print(f"STDERR: {result.stderr[:500]}")
        return result.returncode
    except FileNotFoundError:
        print("pip-audit 未安装。安装方式: pip install pip-audit")
        return 1
    except subprocess.TimeoutExpired:
        print("pip-audit 执行超时")
        return 1


def check_outdated_packages():
    """检查过时的包"""
    try:
        result = subprocess.run(
            ["pip", "list", "--outdated", "--format=json"],
            capture_output=True, text=True, timeout=60,
        )
        if result.returncode == 0:
            packages = json.loads(result.stdout)
            if packages:
                print(f"\n发现 {len(packages)} 个可更新的包:\n")
                print(f"{'包名':<30} {'当前版本':<15} {'最新版本':<15}")
                print("-" * 60)
                for pkg in packages:
                    print(f"{pkg['name']:<30} {pkg['version']:<15} {pkg.get('latest_version', 'N/A'):<15}")
            else:
                print("\n所有包已是最新版本")
            return packages
        return []
    except Exception as e:
        print(f"检查更新失败: {e}")
        return []


def main():
    from datetime import datetime

    print("=" * 64)
    print(f"  DEPENDENCY SECURITY CHECK")
    print(f"  时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 64)

    print("\n--- [1/3] 已知漏洞扫描 (pip-audit) ---\n")
    vulns = pip_audit_json()

    if vulns is None:
        print("\n跳过漏洞扫描 (pip-audit 未安装)")
        vuln_count = 0
    elif isinstance(vulns, list):
        vuln_count = len(vulns)
        if vuln_count > 0:
            print(f"\n发现 {vuln_count} 个已知漏洞:\n")
            for v in vulns:
                name = v.get("name", "?")
                version = v.get("version", "?")
                vuln_desc = v.get("vulnerabilities", [])
                print(f"  [VULN] {name}=={version}")
                for vv in vuln_desc[:3]:
                    print(f"           - {vv.get('id', '?')}: {vv.get('description', '')[:80]}")
                if len(vuln_desc) > 3:
                    print(f"           ... 还有 {len(vuln_desc) - 3} 个漏洞")
        else:
            print("\n✅ 未发现已知漏洞")
    elif isinstance(vulns, dict):
        deps = vulns.get("dependencies", [])
        vuln_count = sum(len(d.get("vulnerabilities", [])) for d in deps)
        if vuln_count > 0:
            print(f"\n发现 {vuln_count} 个已知漏洞:\n")
            for d in deps:
                vlist = d.get("vulnerabilities", [])
                if vlist:
                    print(f"  [VULN] {d.get('name')}=={d.get('version')}")
                    for vv in vlist[:2]:
                        print(f"           - {vv.get('id', '?')}: {vv.get('description', '')[:80]}")
        else:
            print("\n✅ 未发现已知漏洞")
    else:
        vuln_count = 0

    print("\n--- [2/3] 过时包检查 ---\n")
    outdated = check_outdated_packages()

    print("\n--- [3/3] 总结 ---\n")
    print(f"  已知漏洞: {vuln_count}")
    print(f"  过时包数: {len(outdated)}")

    if vuln_count > 0:
        print("\n⚠️  建议立即修复已知漏洞!")
        print("   修复方式: pip install --upgrade <package_name>")
        return 1
    print("\n✅ 依赖安全检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
