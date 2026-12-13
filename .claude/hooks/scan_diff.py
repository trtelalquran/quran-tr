#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""فحص الخصوصية والأسرار على ما أُضيف في commit أو طلب دمج (يُشغَّل في GitHub Actions).
يستعمل قواعد الحارس نفسها (.claude/hooks/guard.py وإعداده guard.json) على الأسطر المضافة فقط،
فيلتقط ما كُتب من أي مكان: جلسة Claude أو محرر يدوي أو جهاز بلا بايثون.
التشغيل: python3 .claude/hooks/scan_diff.py <المرجع الأساس>   يخرج 1 عند وجود مشكلة.
"""
import json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import guard  # noqa: E402

root = os.path.dirname(os.path.dirname(HERE))
cfg = guard.load_cfg(root)
base = sys.argv[1] if len(sys.argv) > 1 else "HEAD~1"
diff = subprocess.run(["git", "-C", root, "diff", f"{base}...HEAD", "-U0", "--no-color"],
                      capture_output=True, text=True, encoding="utf-8").stdout
added, cur = {}, ""
for line in diff.splitlines():
    if line.startswith("+++ "):
        cur = line[6:] if line.startswith("+++ b/") else ""
    elif line.startswith("+") and cur and not cur.startswith(".claude/hooks/"):
        added.setdefault(cur, []).append(line[1:])
bad = []
for f, lines in added.items():
    text = "\n".join(lines)
    hits = set()
    if cfg.get("secrets", True):
        hits |= guard.secret_hits(text)
    if cfg.get("personal", False):
        hits |= guard.personal_hits(text, f)
    if hits:
        bad.append(f"- `{f}`: {'، '.join(sorted(hits))}")
if bad:
    print("فحص الخصوصية: وُجد ما لا يجوز نشره (الإشارة للمالك بكلمة «المالك»، والأسرار في أسرار GitHub):")
    print("\n".join(bad))
    sys.exit(1)
print(f"فحص الخصوصية: سليم ({len(added)} ملفًا فُحص).")
