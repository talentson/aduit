import sys
path = r"E:\audit\app\services\vector_index.py"
with open(path, "r", encoding="utf-8") as f:
    lines = f.readlines()
for i, line in enumerate(lines):
    if 255 <= i+1 <= 265:
        print(f"  Line {i+1}: [{len(line)}] {repr(line)}")
print("---")
# Check for mixed tabs/spaces around update_vector
for i, line in enumerate(lines):
    if '\t' in line and '    ' in line and i+1 > 250 and i+1 < 265:
        print(f"MIXED at line {i+1}: {repr(line)}")