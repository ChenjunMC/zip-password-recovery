# -*- coding: utf-8 -*-
"""验证核心破解引擎：字典攻击 + 暴力破解，覆盖 AES 与 ZipCrypto。

v1.2 起额外覆盖：批量候选分发、未加密包识别、字典未命中的收敛。
v1.3 起额外覆盖：拖拽路径解析与命令行参数解析。
"""
import os
import sys
import time
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Windows 控制台默认 cp1252，直接输出中文会抛 UnicodeEncodeError，统一改为 UTF-8
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from zip_recover import (
    inspect_archive, PasswordSource, CrackEngine,
    dict_iterator, brute_iterator, ENCRYPT_AES, ENCRYPT_ZIPCRYPTO,
    parse_drop_paths, _initial_target_from_argv,
)

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples")


def run(path, source, threads=4, timeout=30, batch=256):
    count, etype, member = inspect_archive(path)
    ps = PasswordSource()
    ps.set(source)
    engine = CrackEngine(path, member, etype, ps, threads, batch)
    engine.start()
    end = time.time() + timeout
    while time.time() < end:
        s = engine.stats()
        if s["done"]:
            return s, etype, count
        time.sleep(0.02)
    engine.stop()
    return {"found": False, "pwd": None, "timed_out": True}, etype, count


def case(name, path, src, expect):
    s, etype, count = run(path, src)
    ok = s.get("found") and s.get("pwd") == expect
    print("[%s] %s | 类型=%s 加密文件=%d 找到=%s 用时=%.2fs 尝试=%d"
          % ("PASS" if ok else "FAIL", name, etype, count,
             s.get("pwd"), s.get("elapsed", 0), s.get("tried", 0)))
    return ok


def expect_not_found(name, path, src):
    s, etype, count = run(path, src)
    ok = (not s.get("found")) and s.get("done")
    print("[%s] %s | 类型=%s 找到=%s 已收敛=%s"
          % ("PASS" if ok else "FAIL", name, etype,
             s.get("found"), s.get("done")))
    return ok


results = []

# 1. AES + 字典攻击，密码 secret123（字典第 4 个）
results.append(case(
    "AES-字典攻击",
    os.path.join(BASE, "aes_secret123.zip"),
    dict_iterator(os.path.join(BASE, "dict.txt"), "utf-8"),
    "secret123",
))

# 2. ZipCrypto + 字典攻击，密码 abc（放在字典里）
with open(os.path.join(BASE, "dict2.txt"), "w", encoding="utf-8") as f:
    f.write("wrong\nnope\nabc\nzzz\n")
results.append(case(
    "ZipCrypto-字典攻击",
    os.path.join(BASE, "zipcrypto_abc.zip"),
    dict_iterator(os.path.join(BASE, "dict2.txt"), "utf-8"),
    "abc",
))

# 3. ZipCrypto + 暴力破解，密码 279（纯数字，长度 3）
results.append(case(
    "ZipCrypto-暴力破解",
    os.path.join(BASE, "zipcrypto_279.zip"),
    brute_iterator("0123456789", 3, 3),
    "279",
))

# 4. 字典未命中：应正常结束且 found=False
results.append(expect_not_found(
    "字典未命中",
    os.path.join(BASE, "aes_secret123.zip"),
    dict_iterator(os.path.join(BASE, "dict2.txt"), "utf-8"),
))

# 5. 未加密压缩包：inspect_archive 应返回 0 个加密文件
plain = os.path.join(BASE, "plain.zip")
with zipfile.ZipFile(plain, "w") as zf:
    zf.writestr("a.txt", "no password")
count, etype, member = inspect_archive(plain)
ok5 = count == 0 and etype is None
print("[%s] 未加密包识别 | count=%d type=%s"
      % ("PASS" if ok5 else "FAIL", count, etype))
results.append(ok5)

# 6. 批量候选源不丢不重
ps = PasswordSource()
ps.set(iter(range(1000)))
got = []
while True:
    chunk = ps.next_batch(64)
    if not chunk:
        break
    got.extend(chunk)
ok6 = got == list(range(1000))
print("[%s] 批量分发完整性 | 共 %d 条" % ("PASS" if ok6 else "FAIL", len(got)))
results.append(ok6)

# 7. 拖拽路径解析：花括号包裹、空格分隔、反斜杠转义
drop_cases = [
    ("{C:/a b/x.zip}", ["C:/a b/x.zip"]),
    ("/tmp/a.zip /tmp/b.txt", ["/tmp/a.zip", "/tmp/b.txt"]),
    ("{/tmp/a b.zip} {/tmp/c d.txt}", ["/tmp/a b.zip", "/tmp/c d.txt"]),
    ("/tmp/with\\ space.zip", ["/tmp/with space.zip"]),
    ("", []),
    ("{/tmp/unclosed.zip", ["/tmp/unclosed.zip"]),
]
ok7 = all(parse_drop_paths(src) == exp for src, exp in drop_cases)
bad = [(s, parse_drop_paths(s)) for s, e in drop_cases if parse_drop_paths(s) != e]
print("[%s] 拖拽路径解析 | %d 组用例%s"
      % ("PASS" if ok7 else "FAIL", len(drop_cases), "" if ok7 else " 异常: %s" % bad))
results.append(ok7)

# 8. 命令行参数（把文件拖到 exe 图标上启动）
sample_zip = os.path.join(BASE, "zipcrypto_abc.zip")
ok8 = (_initial_target_from_argv(["--flag", sample_zip]) == sample_zip
       and _initial_target_from_argv(["/no/such/file.zip"]) is None
       and _initial_target_from_argv([]) is None)
print("[%s] 命令行参数解析" % ("PASS" if ok8 else "FAIL"))
results.append(ok8)

print("\n总计: %d/%d 通过" % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)
