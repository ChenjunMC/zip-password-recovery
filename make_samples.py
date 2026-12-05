# -*- coding: utf-8 -*-
"""生成已知密码的加密测试样本（AES + ZipCrypto）。"""
import os
import pyzipper

BASE = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.join(BASE, "samples")
os.makedirs(SAMPLES, exist_ok=True)

# AES 加密 zip，密码 secret123
aes_path = os.path.join(SAMPLES, "aes_secret123.zip")
with pyzipper.AESZipFile(aes_path, "w", encryption=pyzipper.WZ_AES) as zf:
    zf.setpassword(b"secret123")
    zf.writestr("flag.txt", "SUCCESS-AES")

# 字典：前几个是错的，后面才是正确密码
dict_path = os.path.join(SAMPLES, "dict.txt")
with open(dict_path, "w", encoding="utf-8") as f:
    f.write("123456\npassword\nletmein\nsecret123\nadmin\n")

# 暴力测试样本：3 位纯数字密码 2 7 9，字符集只用数字，长度 3
brute_src = os.path.join(SAMPLES, "payload.txt")
with open(brute_src, "w", encoding="utf-8") as f:
    f.write("BRUTE-OK")

for p in [aes_path, dict_path, brute_src]:
    print("created:", p, os.path.getsize(p), "bytes")
