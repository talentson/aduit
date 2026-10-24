"""Redact any bearer-looking token from a lab output file (keep len= so the reading stays checkable)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

p = Path(sys.argv[1])
txt = p.read_text(encoding="utf-8")
# JWT-ish: eyJ followed by base64url segments
pat = re.compile(r"eyJ[A-Za-z0-9_\-\.]{10,}")
found = pat.findall(txt)
lens = [len(f) for f in found]
txt2 = pat.sub(lambda m: f"<REDACTED-JWT len={len(m.group(0))}>", txt)
p.write_text(txt2, encoding="utf-8")
print(f"redacted {len(found)} token-shaped strings, lens={lens}")
