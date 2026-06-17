import os
import sys

os.environ["ENV"] = "testing"
os.environ["SECRET_KEY"] = "test-secret-key-for-testing-only-32chars!!!"

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from app.core.security_scanner_v2 import SecurityScannerV2

def main():
    print("=" * 60)
    print("Security Scanner V2.0 - Full Scan")
    print("=" * 60)
    print(f"Project Root: {project_root}")
    
    try:
        scanner = SecurityScannerV2(project_root=project_root)
        result = scanner.run_full_scan()
        
        print(f"\nSecurity Score: {result.security_score}/100")
        print(f"Total Findings: {result.total_findings}")
        
        critical = len([f for f in result.findings if f.severity == "CRITICAL"])
        high = len([f for f in result.findings if f.severity == "HIGH"])
        medium = len([f for f in result.findings if f.severity == "MEDIUM"])
        low = len([f for f in result.findings if f.severity == "LOW"])
        
        print(f"\nSeverity Breakdown:")
        print(f"  CRITICAL: {critical}")
        print(f"  HIGH:     {high}")
        print(f"  MEDIUM:   {medium}")
        print(f"  LOW:      {low}")
        
        if result.findings:
            print(f"\nTop Findings (max 10):")
            for finding in result.findings[:10]:
                desc = getattr(finding, 'description', str(getattr(finding, 'title', 'Unknown')))[:80]
                sev = getattr(finding, 'severity', 'UNKNOWN')
                title = getattr(finding, 'title', 'Unknown')
                print(f"  [{sev}] {title}: {desc}")
        
        print(f"\n{'=' * 60}")
        if result.security_score >= 80:
            print("Status: PASS (Score >= 80)")
        else:
            print("Status: WARNING (Score < 80, review recommended)")
        print(f"{'=' * 60}")
        
    except Exception as e:
        print(f"Error running security scan: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
