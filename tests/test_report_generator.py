"""
Test Report Generator for Audit System
Generates detailed test reports with results, statistics, and issues
"""

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any

class TestReportGenerator:
    """Generate comprehensive test reports"""

    def __init__(self, output_dir: str = "test_reports"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        self.results = {}
        self.start_time = datetime.now()

    def add_module_result(self, module_name: str, passed: int, failed: int, skipped: int, duration: float):
        """Add test results for a module"""
        self.results[module_name] = {
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "total": passed + failed + skipped,
            "pass_rate": (passed / (passed + failed + skipped) * 100) if (passed + failed + skipped) > 0 else 0,
            "duration": duration,
        }

    def add_issue(self, module: str, test_name: str, issue_type: str, description: str):
        """Add an issue found during testing"""
        if "issues" not in self.results:
            self.results["issues"] = []
        
        self.results["issues"].append({
            "module": module,
            "test_name": test_name,
            "issue_type": issue_type,
            "description": description,
            "timestamp": datetime.now().isoformat(),
        })

    def generate_summary(self) -> Dict[str, Any]:
        """Generate overall test summary"""
        total_passed = sum(r["passed"] for r in self.results.values() if isinstance(r, dict) and "passed" in r)
        total_failed = sum(r["failed"] for r in self.results.values() if isinstance(r, dict) and "failed" in r)
        total_skipped = sum(r["skipped"] for r in self.results.values() if isinstance(r, dict) and "skipped" in r)
        total_tests = total_passed + total_failed + total_skipped
        total_duration = sum(r["duration"] for r in self.results.values() if isinstance(r, dict) and "duration" in r)

        return {
            "total_tests": total_tests,
            "passed": total_passed,
            "failed": total_failed,
            "skipped": total_skipped,
            "pass_rate": (total_passed / total_tests * 100) if total_tests > 0 else 0,
            "total_duration": total_duration,
            "modules_tested": len([r for r in self.results.values() if isinstance(r, dict) and "passed" in r]),
            "issues_found": len(self.results.get("issues", [])),
        }

    def generate_html_report(self) -> str:
        """Generate HTML test report"""
        summary = self.generate_summary()
        
        html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Audit System Test Report</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        
        body {{
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            padding: 20px;
            line-height: 1.6;
        }}
        
        .container {{
            max-width: 1200px;
            margin: 0 auto;
            background: white;
            border-radius: 10px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.1);
            overflow: hidden;
        }}
        
        .header {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 30px;
            text-align: center;
        }}
        
        .header h1 {{
            font-size: 2.5em;
            margin-bottom: 10px;
        }}
        
        .header .subtitle {{
            font-size: 1.1em;
            opacity: 0.9;
        }}
        
        .summary {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            padding: 30px;
            background: #f8f9fa;
        }}
        
        .summary-card {{
            background: white;
            padding: 20px;
            border-radius: 8px;
            text-align: center;
            box-shadow: 0 2px 10px rgba(0,0,0,0.05);
        }}
        
        .summary-card h3 {{
            color: #667eea;
            font-size: 0.9em;
            text-transform: uppercase;
            margin-bottom: 10px;
        }}
        
        .summary-card .value {{
            font-size: 2.5em;
            font-weight: bold;
            color: #333;
        }}
        
        .summary-card.passed .value {{ color: #28a745; }}
        .summary-card.failed .value {{ color: #dc3545; }}
        .summary-card.rate .value {{ color: #667eea; }}
        
        .content {{
            padding: 30px;
        }}
        
        .section {{
            margin-bottom: 40px;
        }}
        
        .section h2 {{
            color: #333;
            border-bottom: 3px solid #667eea;
            padding-bottom: 10px;
            margin-bottom: 20px;
        }}
        
        .module-card {{
            background: #f8f9fa;
            padding: 20px;
            border-radius: 8px;
            margin-bottom: 15px;
            border-left: 4px solid #667eea;
        }}
        
        .module-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 15px;
        }}
        
        .module-name {{
            font-size: 1.2em;
            font-weight: bold;
            color: #333;
        }}
        
        .module-stats {{
            display: flex;
            gap: 20px;
        }}
        
        .stat {{
            padding: 5px 15px;
            border-radius: 20px;
            font-weight: bold;
        }}
        
        .stat.passed {{ background: #d4edda; color: #155724; }}
        .stat.failed {{ background: #f8d7da; color: #721c24; }}
        .stat.skipped {{ background: #fff3cd; color: #856404; }}
        
        .progress-bar {{
            height: 20px;
            background: #e9ecef;
            border-radius: 10px;
            overflow: hidden;
            margin-top: 10px;
        }}
        
        .progress-fill {{
            height: 100%;
            background: linear-gradient(90deg, #28a745 0%, #20c997 100%);
            transition: width 0.3s ease;
        }}
        
        .issues {{
            background: #fff3cd;
            padding: 20px;
            border-radius: 8px;
            border-left: 4px solid #ffc107;
        }}
        
        .issue-item {{
            background: white;
            padding: 15px;
            border-radius: 6px;
            margin-bottom: 10px;
            border: 1px solid #ffc107;
        }}
        
        .issue-item h4 {{
            color: #856404;
            margin-bottom: 5px;
        }}
        
        .issue-item p {{
            color: #666;
            margin: 0;
        }}
        
        .issue-meta {{
            font-size: 0.85em;
            color: #999;
            margin-top: 5px;
        }}
        
        .footer {{
            background: #f8f9fa;
            padding: 20px;
            text-align: center;
            color: #666;
            border-top: 1px solid #e9ecef;
        }}
        
        .badge {{
            display: inline-block;
            padding: 5px 10px;
            border-radius: 4px;
            font-size: 0.85em;
            font-weight: bold;
            margin-left: 10px;
        }}
        
        .badge.critical {{ background: #dc3545; color: white; }}
        .badge.high {{ background: #fd7e14; color: white; }}
        .badge.medium {{ background: #ffc107; color: #333; }}
        .badge.low {{ background: #28a745; color: white; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🔬 Audit System Test Report</h1>
            <p class="subtitle">Comprehensive Test Suite Results</p>
            <p class="subtitle">Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
        </div>

        <div class="summary">
            <div class="summary-card">
                <h3>Total Tests</h3>
                <div class="value">{summary['total_tests']}</div>
            </div>
            <div class="summary-card passed">
                <h3>Passed</h3>
                <div class="value">{summary['passed']}</div>
            </div>
            <div class="summary-card failed">
                <h3>Failed</h3>
                <div class="value">{summary['failed']}</div>
            </div>
            <div class="summary-card">
                <h3>Skipped</h3>
                <div class="value">{summary['skipped']}</div>
            </div>
            <div class="summary-card rate">
                <h3>Pass Rate</h3>
                <div class="value">{summary['pass_rate']:.1f}%</div>
            </div>
            <div class="summary-card">
                <h3>Duration</h3>
                <div class="value">{summary['total_duration']:.1f}s</div>
            </div>
        </div>

        <div class="content">
            <div class="section">
                <h2>📊 Module Results</h2>
"""

        # Add module results
        for module_name, results in self.results.items():
            if isinstance(results, dict) and "passed" in results:
                pass_color = "#28a745" if results["pass_rate"] >= 80 else "#ffc107" if results["pass_rate"] >= 50 else "#dc3545"
                
                html += f"""
                <div class="module-card">
                    <div class="module-header">
                        <div class="module-name">📦 {module_name}</div>
                        <div class="module-stats">
                            <span class="stat passed">✓ {results['passed']}</span>
                            <span class="stat failed">✗ {results['failed']}</span>
                            <span class="stat skipped">○ {results['skipped']}</span>
                        </div>
                    </div>
                    <div class="progress-bar">
                        <div class="progress-fill" style="width: {results['pass_rate']}%; background: {pass_color};"></div>
                    </div>
                    <p style="margin-top: 10px; color: #666; font-size: 0.9em;">
                        Pass Rate: <strong>{results['pass_rate']:.1f}%</strong> | 
                        Duration: {results['duration']:.2f}s | 
                        Total: {results['total']} tests
                    </p>
                </div>
"""

        # Add issues section if any
        if self.results.get("issues"):
            html += """
            <div class="section">
                <h2>⚠️ Issues Found</h2>
                <div class="issues">
"""
            for issue in self.results["issues"]:
                badge_class = issue["issue_type"].lower()
                html += f"""
                    <div class="issue-item">
                        <h4>{issue['module']} - {issue['test_name']} 
                            <span class="badge {badge_class}">{issue['issue_type']}</span>
                        </h4>
                        <p>{issue['description']}</p>
                        <div class="issue-meta">Timestamp: {issue['timestamp']}</div>
                    </div>
"""
            html += """
                </div>
            </div>
"""

        html += f"""
        </div>

        <div class="footer">
            <p>🚀 Audit System v4.1.0 | Comprehensive Test Suite</p>
            <p>Generated on {datetime.now().strftime('%Y-%m-%d at %H:%M:%S')}</p>
        </div>
    </div>
</body>
</html>
"""

        return html

    def generate_json_report(self) -> Dict[str, Any]:
        """Generate JSON test report"""
        return {
            "metadata": {
                "generated_at": datetime.now().isoformat(),
                "system_version": "4.1.0",
                "test_suite_version": "1.0.0",
            },
            "summary": self.generate_summary(),
            "modules": {k: v for k, v in self.results.items() if isinstance(v, dict) and "passed" in v},
            "issues": self.results.get("issues", []),
        }

    def generate_markdown_report(self) -> str:
        """Generate Markdown test report"""
        summary = self.generate_summary()
        
        md = f"""# 🔬 Audit System Test Report

**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  
**System Version:** 4.1.0  
**Test Suite Version:** 1.0.0

---

## 📊 Summary

| Metric | Value |
|--------|-------|
| Total Tests | {summary['total_tests']} |
| Passed | ✅ {summary['passed']} |
| Failed | ❌ {summary['failed']} |
| Skipped | ⏭️ {summary['skipped']} |
| Pass Rate | **{summary['pass_rate']:.1f}%** |
| Duration | {summary['total_duration']:.2f}s |
| Modules Tested | {summary['modules_tested']} |

---

## 📦 Module Results

"""

        for module_name, results in self.results.items():
            if isinstance(results, dict) and "passed" in results:
                status_emoji = "✅" if results["pass_rate"] >= 80 else "⚠️" if results["pass_rate"] >= 50 else "❌"
                md += f"""
### {status_emoji} {module_name}

| Metric | Value |
|--------|-------|
| Passed | ✅ {results['passed']} |
| Failed | ❌ {results['failed']} |
| Skipped | ⏭️ {results['skipped']} |
| Total | {results['total']} |
| Pass Rate | **{results['pass_rate']:.1f}%** |
| Duration | {results['duration']:.2f}s |

---

"""

        if self.results.get("issues"):
            md += """
## ⚠️ Issues Found

"""
            for issue in self.results["issues"]:
                md += f"""
### {issue['issue_type']}: {issue['module']} - {issue['test_name']}

**Description:** {issue['description']}

**Timestamp:** {issue['timestamp']}

---

"""

        md += """
## 📈 Performance Metrics

The test suite includes performance benchmarks for:
- Database query performance
- Cache operations
- Encryption/decryption
- Concurrent request handling

## 🎯 Test Coverage

The comprehensive test suite covers:

1. **Authentication & Authorization** - User registration, login, JWT tokens, RBAC
2. **Security & Encryption** - AES, Fernet, RSA, password hashing
3. **Database & ORM** - CRUD operations, queries, relationships
4. **Caching** - Set/get/delete, batch operations, decorators
5. **Document Processing** - Upload, parsing, analysis
6. **Bank Flow Analysis** - Data upload, analysis, anomaly detection
7. **AI Assistant** - Chat, suggestions, summarization
8. **Performance** - Concurrent requests, database performance, cache performance
9. **Edge Cases** - Error handling, boundary conditions, special cases
10. **Integration** - Complete workflows, multi-user scenarios

---

*Report generated by Audit System Test Reporter*
"""

        return md

    def save_reports(self, report_name: str = "test_report"):
        """Save all report formats"""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        base_name = f"{report_name}_{timestamp}"

        # HTML Report
        html_path = self.output_dir / f"{base_name}.html"
        with open(html_path, 'w', encoding='utf-8') as f:
            f.write(self.generate_html_report())
        print(f"✅ HTML report saved to: {html_path}")

        # JSON Report
        json_path = self.output_dir / f"{base_name}.json"
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(self.generate_json_report(), f, indent=2)
        print(f"✅ JSON report saved to: {json_path}")

        # Markdown Report
        md_path = self.output_dir / f"{base_name}.md"
        with open(md_path, 'w', encoding='utf-8') as f:
            f.write(self.generate_markdown_report())
        print(f"✅ Markdown report saved to: {md_path}")

        return {
            "html": str(html_path),
            "json": str(json_path),
            "markdown": str(md_path),
        }


def parse_pytest_output(output: str) -> Dict[str, Any]:
    """Parse pytest output and extract test results"""
    # This is a simplified parser
    # In production, you'd use pytest's JSON output plugin
    
    results = {
        "total": 0,
        "passed": 0,
        "failed": 0,
        "skipped": 0,
        "duration": 0,
    }
    
    lines = output.split('\n')
    for line in lines:
        if 'passed' in line and 'failed' in line:
            # Parse pytest summary line
            parts = line.split()
            for part in parts:
                if 'passed' in part:
                    results["passed"] = int(part.split()[0])
                elif 'failed' in part:
                    results["failed"] = int(part.split()[0])
                elif 'skipped' in part:
                    results["skipped"] = int(part.split()[0])
            results["total"] = results["passed"] + results["failed"] + results["skipped"]
    
    return results


if __name__ == "__main__":
    # Example usage
    generator = TestReportGenerator()
    
    # Add sample results
    generator.add_module_result("Authentication", 15, 2, 1, 5.2)
    generator.add_module_result("Security", 12, 0, 0, 3.8)
    generator.add_module_result("Database", 20, 1, 2, 8.5)
    generator.add_module_result("Caching", 10, 0, 0, 2.1)
    
    generator.add_issue("Authentication", "test_login_with_invalid_token", "MEDIUM", "Token validation not working with expired tokens")
    
    # Save reports
    generator.save_reports("sample_test_report")
    
    print("\n📊 Test Report Generated Successfully!")
    print(f"Summary: {generator.generate_summary()}")
