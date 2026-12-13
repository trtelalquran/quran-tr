#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""حارس ترتيل: خطاف PreToolUse لـ Claude Code يمنع كسر قواعد المشروع قبل وقوعه.

يقرأ إعدادات المستودع من .claude/guard.json ويرفض (بالخروج 2) ما يلي:
  protect_paths   نقل أو حذف أو إعادة تسمية ملف متتبَّع في git (rm, mv, git rm, git mv, unlink, rmdir، ومقابلاتها في PowerShell).
  block_push_main الدفع إلى main أو master (التغيير بفرع وطلب دمج فقط).
  secrets         كتابة مفتاح أو كلمة سر أو رمز وصول في ملف، أو إضافتها في commit.
  personal        كتابة بيانات المالك الشخصية (الاسم في الكود والتعليقات، اسم المستخدم، اسم الجهاز، المسارات الخاصة).
                  القائمة محفوظة بصمات (sha256 مملّحة) لا نصًا، فلا تكشف شيئًا في المستودع العام.
"""
import hashlib, json, os, re, shlex, subprocess, sys, unicodedata

SALT = "trtel-guard-v1:"
# بصمات كلمات خاصة. الأولى (الاسم) تُفحص في ملفات الكود والتوثيق فقط، لأن الاسم نفسه يرد في محتوى القرآن وأسماء القرّاء.
NAME_HASHES = {"51681d91283a645b9d8f"}
ID_HASHES = {"a5b04536c5b8a7ef5862", "5e13108b9b2fc43ba27b", "06f0740d08aef94a2e5e",
             "6e863409a4fe828cde48", "95a331163fe6c8f4d539", "d7d043a62adb11ff0aa9", "18106a5aaefc5ada29c7"}
NAME_OK_BEFORE = {"محمد", "د", "النبي", "نبي", "سورة"}  # أسماء القرّاء والأنبياء في المحتوى
CODE_EXT = {".py", ".js", ".mjs", ".ts", ".kt", ".kts", ".java", ".xml", ".yml", ".yaml", ".md", ".gradle",
            ".ps1", ".sh", ".css", ".toml", ".jsonc", ".properties", ".txt"}

SECRET_RES = [
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "مفتاح خاص"),
    (r"\bgh[pousr]_[A-Za-z0-9]{30,}", "رمز GitHub"),
    (r"\bgithub_pat_[A-Za-z0-9_]{40,}", "رمز GitHub"),
    (r"\bAKIA[0-9A-Z]{16}\b", "مفتاح AWS"),
    (r"\bsk-(ant-)?[A-Za-z0-9_-]{30,}", "مفتاح API"),
    (r"\bxox[abpr]-[A-Za-z0-9-]{10,}", "رمز Slack"),
    (r"\b\d{8,10}:AA[A-Za-z0-9_-]{30,}\b", "رمز بوت تليجرام"),
    (r"(?i)\b(keystore_password|store_?password|key_?password|api_?key|api_?token|secret|passwd|password)\b\s*[:=]\s*['\"][^\s'\"$<{]{6,}['\"]",
     "قيمة سر مكتوبة صراحة"),
]


def deny(msg):
    sys.stderr.write("حارس ترتيل: " + msg + "\n")
    sys.exit(2)


def load_cfg(root):
    try:
        with open(os.path.join(root, ".claude", "guard.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def norm(t):
    t = unicodedata.normalize("NFC", t.lower())
    return re.sub("[ً-ْٰـ]", "", t)


def h(t):
    return hashlib.sha256((SALT + norm(t)).encode("utf-8")).hexdigest()[:20]


def personal_hits(text, path):
    ext = os.path.splitext(path or "")[1].lower()
    toks = re.findall(r"[\w؀-ۿ]+", text)
    hits = set()
    for i, t in enumerate(toks):
        k = h(t)
        if k in ID_HASHES:
            hits.add("معرّف خاص")
        elif k in NAME_HASHES and (not path or ext in CODE_EXT):
            prev = norm(toks[i - 1]) if i else ""
            if prev not in NAME_OK_BEFORE:
                hits.add("اسم المالك")
    if re.search(r"[A-Za-z0-9._%+-]+@(gmail|hotmail|outlook|yahoo|icloud)\.com", text):
        hits.add("بريد شخصي")
    if re.search(r"(?i)\b[CDG]:\\\\?(users|ملفات)", text):
        hits.add("مسار من جهاز شخصي")
    return hits


def secret_hits(text):
    return {label for rx, label in SECRET_RES if re.search(rx, text)}


def check_text(cfg, text, path):
    probs = set()
    if cfg.get("secrets", True):
        probs |= secret_hits(text)
    if cfg.get("personal", False):
        probs |= personal_hits(text, path)
    if probs:
        where = f" في {os.path.basename(path)}" if path else ""
        deny("رُفضت الكتابة%s لأنها تحوي: %s. القاعدة: لا أسرار ولا بيانات شخصية في الكود أو التعليقات؛ "
             "الأسرار في الخزنة وأسرار GitHub، والإشارة للمالك بكلمة «المالك»." % (where, "، ".join(sorted(probs))))


def git(root, *a):
    return subprocess.run(["git", "-C", root, *a], capture_output=True, text=True, encoding="utf-8")


def tracked(root, p):
    r = git(root, "ls-files", "--", p)
    return bool(r.stdout.strip())


def segments(cmd):
    for part in re.split(r"&&|\|\||;|\|", cmd):
        try:
            yield shlex.split(part, posix=True)
        except ValueError:
            yield part.split()


# أوامر PowerShell: النقل والحذف بأسمائها واختصاراتها
PS_RM = {"remove-item", "ri", "rm", "del", "erase", "rd", "rmdir"}
PS_MV = {"move-item", "mi", "mv", "move", "rename-item", "rni", "ren"}
PS_SEP = {"&&", "||", ";", "|", "&", "\n", "{", "}", "(", ")"}
PS_TOKEN = re.compile(
    r"""@'\n.*?\n'@|@"\n.*?\n"@|'(?:[^']|'')*'|"(?:[^"`]|`.|"")*"|\#[^\n]*|&&|\|\||[;|&\n{}()]|[^\s;|&{}()'"]+""",
    re.S)


def ps_segments(cmd):
    """يقسم أمر PowerShell إلى أوامر، ويحوّل أوامر النقل والحذف إلى rm وmv ليفحصها check_command."""
    cmd = cmd.replace("\r\n", "\n").replace("`\n", " ")
    segs, cur = [], []
    for t in PS_TOKEN.findall(cmd):
        if t in PS_SEP:
            segs.append(cur)
            cur = []
        elif not t.startswith("#"):
            cur.append(t)
    segs.append(cur)
    for seg in segs:
        argv, skip = [], False
        for t in seg:
            if skip:
                skip = False
            elif re.match(r"^[\d*]?>", t):  # إعادة توجيه: 2>$null أو > out.txt
                skip = t.endswith(">")
            else:
                argv.append(t[1:-1] if t[0] in "'\"" else t)
        if len(argv) > 2 and argv[0].startswith("$") and argv[1] in ("=", "+="):  # $x = git push
            argv = argv[2:]
        if not argv:
            continue
        argv = [a.replace("\\", "/") for a in argv]
        prog = re.sub(r"\.exe$", "", argv[0].split("/")[-1].lower())
        if prog in PS_RM or prog in PS_MV:
            paths, dest, i = [], None, 1
            while i < len(argv):
                a = argv[i].lower()
                if a.startswith("-") and prog in PS_MV and re.match(r"^-(d|n)", a) and i + 1 < len(argv):
                    dest, i = argv[i + 1], i + 1  # -Destination أو -NewName
                elif not a.startswith("-"):
                    paths += [x.strip("'\"") for x in argv[i].split(",") if x]
                i += 1
            if prog in PS_MV:
                paths.append(dest) if dest else None
                yield ["mv"] + paths
            else:
                yield ["rm"] + paths
        else:
            yield [prog] + argv[1:]


def strip_git_opts(argv, root):
    """يزيل خيارات git العامة (-C و-c) ليظهر الأمر الفرعي. يعيد None إن كان -C يشير إلى مستودع آخر."""
    rest = argv[1:]
    while rest and rest[0] in ("-C", "-c"):
        if rest[0] == "-C" and len(rest) > 1:
            top = git(os.path.join(root, rest[1]), "rev-parse", "--show-toplevel").stdout.strip()
            if top and os.path.realpath(top) != os.path.realpath(root):
                return None
        rest = rest[2:]
    return argv[:1] + rest


def check_command(cfg, root, segs):
    for argv in segs:
        while argv and re.match(r"^\w+=", argv[0]):  # VAR=x cmd
            argv = argv[1:]
        if not argv:
            continue
        prog = os.path.basename(argv[0])
        if prog == "sudo":
            argv = argv[1:]
            prog = os.path.basename(argv[0]) if argv else ""
        if prog == "git":
            argv = strip_git_opts(argv, root)
            if argv is None:
                continue
        sub = argv[1] if prog == "git" and len(argv) > 1 else ""
        args = [a for a in argv[(2 if sub else 1):] if not a.startswith("-")]

        if cfg.get("protect_paths") and (prog in ("rm", "rmdir", "unlink", "mv") or sub in ("rm", "mv")):
            targets = args[:-1] if (prog == "mv" or sub == "mv") else args
            bad = [t for t in targets if tracked(root, t)]
            if bad:
                deny("ممنوع نقل أو حذف أو إعادة تسمية ملف قائم في هذا المستودع (الروابط والتطبيق تعتمد على المسارات): "
                     + "، ".join(bad[:5]) + ". أضف ملفًا جديدًا بدل ذلك، أو اطلب من المالك صراحة.")

        if cfg.get("block_push_main") and prog == "git" and sub == "push":
            refs = args[1:] if args else []
            cur = git(root, "branch", "--show-current").stdout.strip()
            targets = [r.split(":")[-1].replace("refs/heads/", "") for r in refs] or [cur]
            if any(t in ("main", "master") for t in targets) or ("HEAD" in targets and cur in ("main", "master")):
                deny("ممنوع الدفع المباشر إلى main. ادفع إلى فرع جديد وافتح طلب دمج، والدمج بيد المالك "
                     "(وفي التطبيق: لا دمج أثناء مراجعة قوقل).")

        if prog == "git" and sub == "commit":
            diff = git(root, "diff", "--cached", "-U0", "--no-color").stdout
            cur_file, added = "", {}
            for line in diff.splitlines():
                if line.startswith("+++ "):
                    cur_file = line[6:] if line.startswith("+++ b/") else ""
                elif line.startswith("+") and cur_file:
                    added.setdefault(cur_file, []).append(line[1:])
            for f, lines in added.items():
                check_text(cfg, "\n".join(lines), f)


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    root = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()
    cfg = load_cfg(root)
    tool, ti = data.get("tool_name", ""), data.get("tool_input", {}) or {}
    if tool == "Bash":
        check_command(cfg, root, segments(ti.get("command", "")))
    elif tool == "PowerShell":
        check_command(cfg, root, ps_segments(ti.get("command", "")))
    elif tool == "Write":
        check_text(cfg, ti.get("content", ""), ti.get("file_path", ""))
    elif tool == "Edit":
        check_text(cfg, ti.get("new_string", ""), ti.get("file_path", ""))
    elif tool == "MultiEdit":
        check_text(cfg, "\n".join(e.get("new_string", "") for e in ti.get("edits", [])), ti.get("file_path", ""))
    elif tool == "NotebookEdit":
        check_text(cfg, ti.get("new_source", ""), ti.get("notebook_path", ""))


if __name__ == "__main__":
    main()
