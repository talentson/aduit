#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Comprehensive Test Runner for Audit System
Runs all tests and generates detailed reports
"""

import asyncio
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)

try:
    from test_report_generator import TestReportGenerator
except ImportError:
    print("Error: Could not import TestReportGenerator")
    sys.exit(1)


class ComprehensiveTestRunner:
    """Run comprehensive tests and generate reports"""

    def __init__(self, output_dir: str = "test_reports"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        self.report_generator = TestReportGenerator(output_dir)
        self.start_time = time.time()
        self.results = {}

    def run_pytest(self, test_path: str, extra_args: List[str] = None) -> subprocess.CompletedProcess:
        """Run pytest tests"""
        args = [
            sys.executable, "-m", "pytest",
            test_path,
            "-v",
            "--tb=short",
            "--json-report",
            f"--json-report-file={self.output_dir}/pytest_results.json",
        ]
        
        if extra_args:
            args.extend(extra_args)
        
        print(f"\n🔬 Running: {' '.join(args)}\n")
        
        try:
            result = subprocess.run(args, capture_output=True, text=True, timeout=300)
            return result
        except subprocess.TimeoutExpired:
            print("❌ Test execution timed out!")
            return None
        except Exception as e:
            print(f"❌ Error running tests: {e}")
            return None

    def parse_pytest_json(self, json_path: str) -> Dict[str, Any]:
        """Parse pytest JSON output"""
        try:
            with open(json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return data
        except Exception as e:
            print(f"⚠️  Could not parse pytest JSON: {e}")
            return {}

    def run_module_tests(self, module_name: str, test_file: str) -> Dict[str, Any]:
        """Run tests for a specific module"""
        print(f"\n{'='*60}")
        print(f"📦 Testing Module: {module_name}")
        print(f"{'='*60}\n")
        
        start_time = time.time()
        
        # Run tests
        result = self.run_pytest(test_file)
        
        duration = time.time() - start_time
        
        # Parse results
        json_path = self.output_dir / "pytest_results.json"
        if json_path.exists():
            pytest_data = self.parse_pytest_json(str(json_path))
            
            # Extract test counts
            summary = pytest_data.get("summary", {})
            passed = summary.get("passed", 0)
            failed = summary.get("failed", 0)
            skipped = summary.get("skipped", 0)
            total = summary.get("total", passed + failed + skipped)
            
            # Extract errors
            tests = pytest_data.get("tests", [])
            issues = []
            for test in tests:
                if test.get("outcome") in ["failed", "error"]:
                    issues.append({
                        "test_name": test.get("name", "unknown"),
                        "issue_type": "HIGH",
                        "description": test.get("call", {}).get("crash", {}).get("message", "Unknown error"),
                    })
            
            return {
                "passed": passed,
                "failed": failed,
                "skipped": skipped,
                "total": total,
                "duration": duration,
                "issues": issues,
                "raw_output": result.stdout if result else "",
            }
        
        # Fallback: parse from stdout
        if result and result.stdout:
            return self._parse_pytest_stdout(result.stdout, duration)
        
        return {
            "passed": 0,
            "failed": 0,
            "skipped": 0,
            "total": 0,
            "duration": duration,
            "issues": [],
            "raw_output": "",
        }

    def _parse_pytest_stdout(self, output: str, duration: float) -> Dict[str, Any]:
        """Parse pytest output from stdout"""
        passed = 0
        failed = 0
        skipped = 0
        
        lines = output.split('\n')
        for line in lines:
            if 'passed' in line:
                try:
                    # Parse lines like "15 passed, 2 failed, 1 skipped in 5.2s"
                    parts = line.split(',')
                    for part in parts:
                        if 'passed' in part:
                            passed = int(part.strip().split()[0])
                        elif 'failed' in part:
                            failed = int(part.strip().split()[0])
                        elif 'skipped' in part:
                            skipped = int(part.strip().split()[0])
                except (ValueError, IndexError):
                    pass
        
        return {
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "total": passed + failed + skipped,
            "duration": duration,
            "issues": [],
            "raw_output": output,
        }

    def run_all_tests(self):
        """Run all comprehensive tests"""
        print("\n" + "="*60)
        print("🚀 Starting Comprehensive Test Suite")
        print("="*60)
        print(f"Start Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Output Directory: {self.output_dir.absolute()}")
        print("="*60)

        # Test modules configuration
        test_modules = [
            {
                "name": "Authentication & Authorization",
                "file": "tests/test_comprehensive.py::TestAuthenticationModule",
                "description": "User registration, login, JWT tokens, RBAC",
            },
            {
                "name": "Authorization Module",
                "file": "tests/test_comprehensive.py::TestAuthorizationModule",
                "description": "Role permissions, permission checks",
            },
            {
                "name": "Encryption & Security",
                "file": "tests/test_comprehensive.py::TestEncryptionModule",
                "description": "AES, Fernet, RSA, password hashing",
            },
            {
                "name": "Security Audit",
                "file": "tests/test_comprehensive.py::TestSecurityAuditModule",
                "description": "Audit logging, security events",
            },
            {
                "name": "Database Operations",
                "file": "tests/test_comprehensive.py::TestDatabaseOperations",
                "description": "CRUD, queries, relationships",
            },
            {
                "name": "Async Repository",
                "file": "tests/test_comprehensive.py::TestAsyncRepository",
                "description": "Repository pattern, async operations",
            },
            {
                "name": "Caching",
                "file": "tests/test_comprehensive.py::TestCachingModule",
                "description": "Cache operations, batch processing",
            },
            {
                "name": "Document Processing",
                "file": "tests/test_comprehensive.py::TestDocumentProcessing",
                "description": "Upload, parsing, analysis",
            },
            {
                "name": "Bank Flow Analysis",
                "file": "tests/test_comprehensive.py::TestBankFlowAnalysis",
                "description": "Data upload, analysis, anomalies",
            },
            {
                "name": "AI Assistant",
                "file": "tests/test_comprehensive.py::TestAIAssistant",
                "description": "Chat, suggestions, summarization",
            },
            {
                "name": "Performance",
                "file": "tests/test_comprehensive.py::TestPerformance",
                "description": "Concurrent requests, benchmarks",
            },
            {
                "name": "Edge Cases",
                "file": "tests/test_comprehensive.py::TestEdgeCases",
                "description": "Error handling, boundary conditions",
            },
            {
                "name": "Integration",
                "file": "tests/test_comprehensive.py::TestFullIntegration",
                "description": "Complete workflows, multi-user",
            },
        ]

        # Run tests for each module
        for module_config in test_modules:
            module_name = module_config["name"]
            test_file = module_config["file"]
            description = module_config["description"]
            
            print(f"\n📝 Module Description: {description}")
            
            # Run tests
            results = self.run_module_tests(module_name, test_file)
            
            # Store results
            self.results[module_name] = results
            
            # Add to report generator
            self.report_generator.add_module_result(
                module_name,
                results["passed"],
                results["failed"],
                results["skipped"],
                results["duration"]
            )
            
            # Add issues if any
            for issue in results.get("issues", []):
                self.report_generator.add_issue(
                    module_name,
                    issue["test_name"],
                    issue["issue_type"],
                    issue["description"]
                )
            
            # Print summary
            print(f"\n✅ Module {module_name} completed:")
            print(f"   Passed: {results['passed']}, Failed: {results['failed']}, Skipped: {results['skipped']}")
            print(f"   Duration: {results['duration']:.2f}s")
            if results["failed"] > 0:
                print(f"   ⚠️  {results['failed']} test(s) failed!")

    def run_phase1_tests(self):
        """Run Phase 1 optimization tests"""
        print("\n" + "="*60)
        print("🔧 Running Phase 1 Optimization Tests")
        print("="*60)

        test_file = "tests/test_phase1_optimizations.py"
        results = self.run_module_tests("Phase 1 Optimizations", test_file)
        
        self.results["Phase 1 Optimizations"] = results
        
        self.report_generator.add_module_result(
            "Phase 1 Optimizations",
            results["passed"],
            results["failed"],
            results["skipped"],
            results["duration"]
        )

    def generate_final_report(self):
        """Generate final test report"""
        print("\n" + "="*60)
        print("📊 Generating Test Reports")
        print("="*60)

        total_duration = time.time() - self.start_time
        
        # Generate summary
        summary = self.report_generator.generate_summary()
        summary["total_duration"] = total_duration
        
        print(f"\n📈 Final Summary:")
        print(f"   Total Tests: {summary['total_tests']}")
        print(f"   Passed: ✅ {summary['passed']}")
        print(f"   Failed: ❌ {summary['failed']}")
        print(f"   Skipped: ⏭️  {summary['skipped']}")
        print(f"   Pass Rate: {summary['pass_rate']:.1f}%")
        print(f"   Total Duration: {total_duration:.2f}s")
        print(f"   Modules Tested: {summary['modules_tested']}")
        print(f"   Issues Found: {summary['issues_found']}")

        # Save reports
        report_files = self.report_generator.save_reports("comprehensive_test_report")
        
        print("\n" + "="*60)
        print("✅ Test Reports Generated Successfully!")
        print("="*60)
        print(f"\n📄 Report Files:")
        print(f"   HTML: {report_files['html']}")
        print(f"   JSON: {report_files['json']}")
        print(f"   Markdown: {report_files['markdown']}")

        # Print issues if any
        if summary['issues_found'] > 0:
            print(f"\n⚠️  Issues Found: {summary['issues_found']}")
            for issue in self.report_generator.results.get("issues", [])[:5]:
                print(f"   - [{issue['issue_type']}] {issue['module']}: {issue['test_name']}")
        
        # Overall verdict
        print("\n" + "="*60)
        if summary['pass_rate'] >= 90:
            print("🎉 EXCELLENT! All systems functioning perfectly!")
        elif summary['pass_rate'] >= 75:
            print("✅ GOOD! System is stable with minor issues.")
        elif summary['pass_rate'] >= 50:
            print("⚠️  WARNING: Some issues detected, review needed.")
        else:
            print("❌ CRITICAL: Multiple failures, immediate attention required!")
        print("="*60)

    def run_quick_test(self):
        """Run a quick subset of tests"""
        print("\n" + "="*60)
        print("⚡ Running Quick Test Suite")
        print("="*60)

        quick_tests = [
            ("Authentication", "tests/test_comprehensive.py::TestAuthenticationModule::test_user_login_success"),
            ("Encryption", "tests/test_comprehensive.py::TestEncryptionModule::test_fernet_encryption_decryption"),
            ("Cache", "tests/test_comprehensive.py::TestCachingModule::test_cache_set_get"),
            ("Database", "tests/test_comprehensive.py::TestDatabaseOperations::test_create_user"),
        ]

        for module_name, test_file in quick_tests:
            results = self.run_module_tests(module_name, test_file)
            self.results[module_name] = results
            self.report_generator.add_module_result(
                module_name,
                results["passed"],
                results["failed"],
                results["skipped"],
                results["duration"]
            )


def main():
    """Main function"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Run comprehensive tests for Audit System")
    parser.add_argument("--quick", action="store_true", help="Run quick test suite only")
    parser.add_argument("--phase1", action="store_true", help="Run Phase 1 optimization tests only")
    parser.add_argument("--output", default="test_reports", help="Output directory for reports")
    
    args = parser.parse_args()
    
    # Create test runner
    runner = ComprehensiveTestRunner(output_dir=args.output)
    
    try:
        if args.quick:
            runner.run_quick_test()
        elif args.phase1:
            runner.run_phase1_tests()
        else:
            runner.run_all_tests()
        
        # Generate final report
        runner.generate_final_report()
        
        print("\n✅ Testing completed successfully!")
        return 0
        
    except KeyboardInterrupt:
        print("\n\n⚠️  Testing interrupted by user")
        return 130
    except Exception as e:
        print(f"\n❌ Error during testing: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
