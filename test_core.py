# -*- coding: utf-8 -*-
"""验证核心破解引擎：字典攻击 + 暴力破解，覆盖 AES 与 ZipCrypto。"""
import os
import sys
import zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from zip_recover import (
    inspect_archive, PasswordSource, CrackEngine,
    dict_iterator, brute_iterator, ENCRYPT_AES, ENCRYPT_ZIPCRYPTO,
)

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples")


def run(path, source, threads=4, timeout=30):
    count, etype, member = inspect_archive(path)
    ps = PasswordSource()
    ps.set(source)
    engine = CrackEngine(path, member, etype, ps, threads)
    engine.start()
    import time
    end = time.time() + timeout
    while time.time() < end:
        s = engine.stats()
        if s["done"]:
            return s, etype, count
        time.sleep(0.05)
    engine.stop()
    return {"found": False, "pwd": None, "timed_out": True}, etype, count


def case(name, path, src, expect):
    s, etype, count = run(path, src)
    ok = s.get("found") and s.get("pwd") == expect
    print("[%s] %s | 类型=%s 加密文件=%d 找到=%s 用时=%.2fs 尝试=%d"
          % ("PASS" if ok else "FAIL", name, etype, count,
             s.get("pwd"), s.get("elapsed", 0), s.get("tried", 0)))
    return ok


results = []
# 1. AES + 字典攻击，密码 secret123（字典第4个）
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
# 3. ZipCrypto + 暴力破解，密码 279（纯数字，长度3）
results.append(case(
    "ZipCrypto-暴力破解",
    os.path.join(BASE, "zipcrypto_279.zip"),
    brute_iterator("0123456789", 3, 3),
    "279",
))

print("\n总计: %d/%d 通过" % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)
