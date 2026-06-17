import py_compile, os, sys
from pathlib import Path

results = {'passed': [], 'failed': []}

dirs = [
    ('app', Path(r'e:\audit\app')),
    ('tests', Path(r'e:\audit\tests')),
    ('scripts', Path(r'e:\audit\scripts')),
]

for label, base_dir in dirs:
    if not base_dir.exists():
        print(f'  [SKIP] {label}/ directory not found')
        continue
    for py_file in sorted(base_dir.rglob('*.py')):
        if '__pycache__' in str(py_file):
            continue
        try:
            py_compile.compile(str(py_file), doraise=True)
            results['passed'].append(py_file)
        except py_compile.PyCompileError as e:
            results['failed'].append((str(py_file), str(e)))

print('=' * 70)
print('Python Syntax Validation Report')
print('=' * 70)
total_pass = len(results['passed'])
total_fail = len(results['failed'])
total = total_pass + total_fail
print(f'\n  PASSED: {total_pass} files')
print(f'  FAILED: {total_fail} files')
print(f'  TOTAL:  {total} files')
pass_rate = (total_pass / total * 100) if total > 0 else 0
print(f'  PASS RATE: {pass_rate:.1f}%')

if results['failed']:
    print('\n--- Failed Files ---')
    for f, err in results['failed']:
        print(f'\n  FAIL: {f}')
        print(f'        {err[:300]}')
else:
    print('\n[OK] All Python files passed syntax check!')

print()
