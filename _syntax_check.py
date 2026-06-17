import ast, pathlib, sys
errors = []
warnings = []
total = 0
for p in pathlib.Path('e:/audit/app').rglob('*.py'):
    total += 1
    try:
        text = p.read_text(encoding='utf-8')
    except UnicodeDecodeError:
        try:
            text = p.read_text(encoding='gbk')
        except Exception:
            warnings.append(str(p))
            continue
    try:
        ast.parse(text)
    except SyntaxError as e:
        errors.append(f"{p}: {e}")
for p in pathlib.Path('e:/audit/tests').rglob('*.py'):
    total += 1
    try:
        text = p.read_text(encoding='utf-8')
    except UnicodeDecodeError:
        try:
            text = p.read_text(encoding='gbk')
        except Exception:
            warnings.append(str(p))
            continue
    try:
        ast.parse(text)
    except SyntaxError as e:
        errors.append(f"{p}: {e}")
print(f"Total: {total} files")
print(f"Warnings: {len(warnings)}")
print(f"Errors: {len(errors)}")
for e in errors:
    print(f"  {e}")
if errors:
    sys.exit(1)