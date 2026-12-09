# -*- coding: utf-8 -*-
"""
压缩包密码恢复工具 v1.5
支持 ZIP (ZipCrypto / AES) 的字典攻击与多线程暴力破解。

v1.5 更新：
  - 打包配置去除 UPX 压缩，补齐版本信息资源、应用清单与图标，
    减少 Windows Defender / SmartScreen 的误报（UPX 是误报重灾区）
  - 新增免安装文件夹版（onedir）：不落临时目录、启动更快、误报更低
  - 窗口与任务栏使用自己的图标，不再是 Python 默认图标
  - 应用清单显式声明 asInvoker，运行时不触发 UAC

v1.4 更新：
  - 自实现 ZipCrypto 校验：只解 12 字节头比对校验位，大字典速度提升约 3 倍
  - 校验目标改为优先 deflate 条目，并用 zlib 试解做二次筛选，
    避免 1/256 的预筛误判反复整包解压（这是「跑大字典像卡住」的根因）
  - 同一压缩包有多个加密条目时，借其他条目的校验位做联合判定，
    STORE 场景整包校验次数从数百降到个位数
  - AES 改用 hashlib 的 C 实现 PBKDF2，省掉每密码重建解密器的开销
  - ZipCrypto 自动使用单线程：纯 Python 计算受 GIL 限制，多线程反而更慢
  - STORE 大文件单条目的极端场景会在载入时给出提示

v1.3 更新：
  - 支持把 ZIP 直接拖进窗口载入并自动解析；拖 .txt 则作为字典载入
  - 支持把 ZIP 拖到 exe 图标上启动即载入（命令行参数）

v1.2 更新：
  - 候选密码按批分发，消除逐条加锁的线程争用，多核吞吐显著提升
  - 两段式校验：先解密 1 字节做头部预筛，通过后再整包校验 CRC/HMAC
  - 滑动窗口测速 + 预计剩余时间（ETA）
  - 记住上次使用的参数（线程数、字典、字符集、长度）
  - 破解完成后可直接重新开始，无需重启程序
  - 修复：结果出来后「开始」按钮永久置灰的问题

重要：本工具仅用于恢复您本人拥有、或已获得明确合法授权的压缩包密码。
未经授权破解他人文件可能违反法律，使用者需自行承担全部责任。
"""

import ctypes
import gzip
import hashlib
import itertools
import json
import os
import shutil
import struct
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
import zipfile
import zlib

try:
    import pyzipper
except ImportError:
    pyzipper = None

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

# 拖拽支持：tkinterdnd2 基于 Tcl 的 tkdnd 扩展。
# 未安装时程序照常运行，只是不支持拖拽（可用「浏览...」按钮选文件）。
try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    HAS_DND = True
except Exception:  # ImportError 或 tkdnd 库加载失败
    DND_FILES = None
    TkinterDnD = None
    HAS_DND = False

VERSION = "1.5"
APP_TITLE = "压缩包密码恢复工具 v%s" % VERSION
AUTHOR = "by ChenjunMC"

ENCRYPT_AES = "AES"
ENCRYPT_ZIPCRYPTO = "ZipCrypto"

# 每批分发给工作线程的候选密码数量：
# 批量越大，加锁次数越少，但停止响应与进度精度略降
DICT_BATCH = 256
BRUTE_BATCH = 2048

CONFIG_DIR_NAME = "ZipRecover"
CONFIG_FILE_NAME = "settings.json"


def app_dir():
    """程序所在目录（兼容 PyInstaller 打包后的运行环境）。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def config_path():
    """配置文件放在 %APPDATA%/ZipRecover（非 Windows 回退到用户目录）。"""
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, CONFIG_DIR_NAME, CONFIG_FILE_NAME)


def load_settings():
    try:
        with open(config_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_settings(data):
    try:
        path = config_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def enable_dpi_awareness():
    """声明 DPI 感知，避免高分屏上界面被系统位图拉伸而模糊。"""
    if sys.platform != "win32":
        return
    try:
        # Win10 1607+ : Per-Monitor v2
        ctypes.windll.shcore.SetProcessDpiAwarenessContext(-4)
        return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PER_MONITOR_AWARE
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()  # Win7/Vista 兜底
    except Exception:
        pass

# 公开密码字典源（安全行业通用资源，如 SecLists / OWASP 项目）
# 每项: (显示名, url, 编码提示, 说明)
ONLINE_DICTS = [
    ("常见密码 Top 1000",
     "https://raw.githubusercontent.com/danielmiessler/SecLists/master/"
     "Passwords/Common-Credentials/10-million-password-list-top-1000.txt",
     "utf-8", "1000 个最常见密码，体积小巧，首选"),
    ("常见密码 Top 10000",
     "https://raw.githubusercontent.com/danielmiessler/SecLists/master/"
     "Passwords/Common-Credentials/10-million-password-list-top-10000.txt",
     "utf-8", "1 万条常见密码，覆盖更广"),
    ("常见密码 Top 100000",
     "https://raw.githubusercontent.com/danielmiessler/SecLists/master/"
     "Passwords/Common-Credentials/10-million-password-list-top-100000.txt",
     "utf-8", "10 万条常见密码，耗时更长（约数 MB）"),
    ("darkc0de 字典",
     "https://raw.githubusercontent.com/danielmiessler/SecLists/master/Passwords/darkc0de.txt",
     "latin-1", "经典黑客字典，约 150 万条"),
    ("John the Ripper 默认字典",
     "https://raw.githubusercontent.com/danielmiessler/SecLists/master/"
     "Passwords/Software/john-the-ripper.txt",
     "latin-1", "JtR 内置密码列表"),
]

# 内置离线兜底字典（网络不可用时仍可用）
BUILTIN_COMMON = """123456
password
abc
12345678
123456789
12345
qwerty
1234567
111111
123123
abc123
000000
iloveyou
admin
666666
1234567890
letmein
password1
admin123
root
toor
welcome
monkey
dragon
sunshine
princess
football
baseball
trustno1
master
hello
freedom
whatever
zaq12wsx
1q2w3e4r
qwerty123
654321
secret
"""

# ---------------------------------------------------------------- 核心逻辑

def inspect_archive(path):
    """检查压缩包，返回 (加密文件数, 加密类型, 用于校验的成员名)。"""
    with zipfile.ZipFile(path) as zf:
        infos = zf.infolist()
    encrypted = [i for i in infos if i.flag_bits & 0x1]
    if not encrypted:
        return 0, None, None
    is_aes = any(i.compress_type == 99 for i in encrypted)
    # 优先挑 deflate 条目：拿到候选密码后可以先用 zlib 试解一段，
    # 把 ZipCrypto 1/256 的误判再筛掉两三个数量级，避免反复整包校验。
    # 同等条件下挑压缩后体积最小的，完整校验读的就是这么多字节。
    cands = [i for i in encrypted if i.file_size > 0 and i.compress_size > 0] or encrypted
    test_member = min(
        cands,
        key=lambda i: (0 if i.compress_type == zipfile.ZIP_DEFLATED else 1, i.compress_size),
    ).filename
    return len(encrypted), (ENCRYPT_AES if is_aes else ENCRYPT_ZIPCRYPTO), test_member


# ---------------------------------------------------------------- ZipCrypto 快速校验
#
# zipfile 自带的解密路径每个密码都要新建解密器 + ZipExtFile，而且 read(1)
# 之后必须把整个成员读完才知道对不对。10MB 的包在几十万候选下就是几百 GB
# 的解密量，这正是 v1.3 之前跑大字典时"卡住不动"的原因。
# 下面直接照 ZipCrypto 算法实现 12 字节头的校验位比对，密码错误时 255/256
# 在这里就返回，单核可达每秒十万次量级。

def _build_crc_table():
    table = []
    for n in range(256):
        c = n
        for _ in range(8):
            c = (0xEDB88320 ^ (c >> 1)) if (c & 1) else (c >> 1)
        table.append(c & 0xFFFFFFFF)
    return table


_CRC_TABLE = _build_crc_table()


def _zc_init_keys(pwd_bytes, _ct=_CRC_TABLE):
    """ZipCrypto 密钥初始化：查表代替 zlib.crc32 调用，少一半函数开销。"""
    k0 = 0x12345678
    k1 = 0x23456789
    k2 = 0x34567890
    for c in pwd_bytes:
        k0 = ((k0 >> 8) ^ _ct[(k0 ^ c) & 0xFF]) & 0xFFFFFFFF
        k1 = ((k1 + (k0 & 0xFF)) * 134775813 + 1) & 0xFFFFFFFF
        k2 = ((k2 >> 8) ^ _ct[(k2 ^ (k1 >> 24)) & 0xFF]) & 0xFFFFFFFF
    return k0, k1, k2


def _zc_check(pwd_bytes, header, check_byte, _ct=_CRC_TABLE):
    """解 12 字节加密头并比对校验位；返回 True 表示"可能正确"。"""
    k0 = 0x12345678
    k1 = 0x23456789
    k2 = 0x34567890
    for c in pwd_bytes:
        k0 = ((k0 >> 8) ^ _ct[(k0 ^ c) & 0xFF]) & 0xFFFFFFFF
        k1 = ((k1 + (k0 & 0xFF)) * 134775813 + 1) & 0xFFFFFFFF
        k2 = ((k2 >> 8) ^ _ct[(k2 ^ (k1 >> 24)) & 0xFF]) & 0xFFFFFFFF
    last = 0
    for b in header:
        t = (k2 | 2) & 0xFFFF
        last = b ^ (((t * (t ^ 1)) >> 8) & 0xFF)
        k0 = ((k0 >> 8) ^ _ct[(k0 ^ last) & 0xFF]) & 0xFFFFFFFF
        k1 = ((k1 + (k0 & 0xFF)) * 134775813 + 1) & 0xFFFFFFFF
        k2 = ((k2 >> 8) ^ _ct[(k2 ^ (k1 >> 24)) & 0xFF]) & 0xFFFFFFFF
    return last == check_byte


def _zc_decrypt(pwd_bytes, data, _ct=_CRC_TABLE):
    """解密一段 ZipCrypto 密文（含开头 12 字节头），返回明文。"""
    k0, k1, k2 = _zc_init_keys(pwd_bytes, _ct)
    out = bytearray(len(data))
    i = 0
    for b in data:
        t = (k2 | 2) & 0xFFFF
        plain = b ^ (((t * (t ^ 1)) >> 8) & 0xFF)
        out[i] = plain
        i += 1
        k0 = ((k0 >> 8) ^ _ct[(k0 ^ plain) & 0xFF]) & 0xFFFFFFFF
        k1 = ((k1 + (k0 & 0xFF)) * 134775813 + 1) & 0xFFFFFFFF
        k2 = ((k2 >> 8) ^ _ct[(k2 ^ (k1 >> 24)) & 0xFF]) & 0xFFFFFFFF
    return out


AES_SALT_LEN = {1: 8, 2: 12, 3: 16}
AES_KEY_LEN = {1: 16, 2: 24, 3: 32}


def inspect_detail(path):
    """inspect_archive 的扩展版，额外告知是否存在「慢速校验」路径。

    STORE 条目没有压缩冗余可以做二次排除，ZipCrypto 固有的 1/256 预筛
    误判只能靠整包 CRC 排除；若压缩包里又没有别的加密条目可以借来做
    联合判定，大字典下会明显变慢，界面需要提前说明。
    """
    with zipfile.ZipFile(path) as zf:
        infos = zf.infolist()
    encrypted = [i for i in infos if i.flag_bits & 0x1]
    if not encrypted:
        return 0, None, None, False
    is_aes = any(i.compress_type == 99 for i in encrypted)
    cands = [i for i in encrypted if i.file_size > 0 and i.compress_size > 0] or encrypted
    best = min(
        cands,
        key=lambda i: (0 if i.compress_type == zipfile.ZIP_DEFLATED else 1, i.compress_size),
    )
    others = [i for i in encrypted if i.filename != best.filename and i.file_size > 0]
    slow = (
        not is_aes
        and best.compress_type != zipfile.ZIP_DEFLATED
        and best.file_size > 262144
        and not others
    )
    return (
        len(encrypted),
        ENCRYPT_AES if is_aes else ENCRYPT_ZIPCRYPTO,
        best.filename,
        slow,
    )


class PasswordChecker:
    """每个工作线程独占一套状态，反复尝试密码。

    ZipCrypto：自实现 12 字节预筛 + deflate 二阶筛选 + CRC 整包复核。
    AES：hashlib 的 C 版 PBKDF2 比 pyzipper 每次都重建解密器快一截。
    """

    def __init__(self, path, member, etype):
        self.path, self.member, self.etype = path, member, etype
        if etype == ENCRYPT_AES:
            if pyzipper is None:
                raise RuntimeError("缺少 pyzipper 库，无法处理 AES 加密包")
            self.zf = pyzipper.AESZipFile(path, "r")
        else:
            self.zf = zipfile.ZipFile(path, "r")

        self.info = self.zf.getinfo(member)
        self._prefix = b""
        self._check_byte = 0
        self._data_offset = 0
        self._is_deflate = self.info.compress_type == zipfile.ZIP_DEFLATED
        self._salt_len = 0
        self._key_len = 0
        self._joint = []

        if etype == ENCRYPT_AES:
            self._prep_aes()
        else:
            self._prep_zipcrypto()
            # 只有"大体积 STORE 条目"才需要额外借别的条目做联合判定
            if not self._is_deflate and self.info.file_size > 262144:
                self._joint = self._collect_joint_checks()

    def _local_data_offset(self):
        """读本地文件头算出加密数据的绝对偏移（中央目录里的 extra 长度可能不同）。"""
        return self._data_offset_of(self.info)

    def _collect_joint_checks(self, limit=2):
        """借同一压缩包里其他加密条目的校验字节做联合判定。

        STORE 条目没有压缩冗余可以二次排除，命中率就是 ZipCrypto 固有的
        1/256。多看一个条目的校验字节，两条同时命中的概率降到 1/65536，
        20 万字典下需要整包算 CRC 的次数从数百降到个位数。
        """
        checks = []
        try:
            infos = self.zf.infolist()
        except Exception:
            return checks
        cands = []
        for info in infos:
            if info.is_dir() or info.filename == self.member:
                continue
            if not (info.flag_bits & 0x1) or info.file_size <= 0:
                continue
            cands.append(info)
        cands.sort(key=lambda i: i.compress_size)
        for info in cands[:limit]:
            try:
                off = self._data_offset_of(info)
                with open(self.path, "rb") as f:
                    f.seek(off)
                    prefix = f.read(12)
                if len(prefix) < 12:
                    continue
                if info.flag_bits & 0x8:
                    _y, _mo, _d, h, mi, sec = info.date_time
                    dos_time = (h << 11) | (mi << 5) | (sec // 2)
                    check_byte = (dos_time >> 8) & 0xFF
                else:
                    check_byte = (info.CRC >> 24) & 0xFF
                checks.append((prefix, check_byte))
            except Exception:
                continue
        return checks

    def _data_offset_of(self, info):
        with open(self.path, "rb") as f:
            f.seek(info.header_offset)
            hdr = f.read(30)
            if len(hdr) < 30 or hdr[:4] != b"PK\x03\x04":
                raise RuntimeError("本地文件头损坏：%s" % info.filename)
            name_len, extra_len = struct.unpack("<HH", hdr[26:30])
            return info.header_offset + 30 + name_len + extra_len

    def _prep_zipcrypto(self):
        info = self.info
        self._data_offset = self._local_data_offset()
        with open(self.path, "rb") as f:
            f.seek(self._data_offset)
            self._prefix = f.read(12)
        if len(self._prefix) < 12:
            raise RuntimeError("加密数据不足 12 字节：%s" % self.member)
        if info.flag_bits & 0x8:
            # 有数据描述符时 CRC 写在数据后面，校验位改用 DOS 时间高字节
            _y, _mo, _d, h, mi, s = info.date_time
            dos_time = (h << 11) | (mi << 5) | (s // 2)
            self._check_byte = (dos_time >> 8) & 0xFF
        else:
            self._check_byte = (info.CRC >> 24) & 0xFF

    def _prep_aes(self):
        strength = getattr(self.info, "wz_aes_strength", 3) or 3
        self._salt_len = AES_SALT_LEN.get(strength, 16)
        self._key_len = AES_KEY_LEN.get(strength, 32)
        self._data_offset = self._local_data_offset()
        with open(self.path, "rb") as f:
            f.seek(self._data_offset)
            self._prefix = f.read(self._salt_len + 2)

    # ------------------------------------------------------------ 单次尝试

    def check(self, pwd):
        pwd_bytes = pwd.encode("utf-8")
        if self.etype == ENCRYPT_AES:
            if not self._check_aes(pwd_bytes):
                return False
            return self._confirm_aes(pwd_bytes)
        if not _zc_check(pwd_bytes, self._prefix, self._check_byte):
            return False
        for prefix, check_byte in self._joint:
            if not _zc_check(pwd_bytes, prefix, check_byte):
                return False
        return self._confirm_zipcrypto(pwd_bytes)

    def _check_aes(self, pwd_bytes):
        n = 2 * self._key_len
        if self._salt_len + 2 > len(self._prefix):
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha1", pwd_bytes, self._prefix[: self._salt_len], 1000, dklen=n + 2,
        )
        return dk[n:n + 2] == self._prefix[self._salt_len:self._salt_len + 2]

    def _confirm_aes(self, pwd_bytes):
        """AES 的 2 字节验证码误判率 1/65536，交给 pyzipper 做 HMAC 复核。"""
        try:
            self.zf.read(self.member, pwd=pwd_bytes)
            return True
        except Exception:
            return False

    def _confirm_zipcrypto(self, pwd_bytes):
        """预筛通过后的二次确认。

        小文件直接整包算 CRC 最省事。大文件且是 deflate 时先试解 2KB：
        密码错误时解出来的是随机比特流，几乎必然在几十字节内就触发
        DataFormat 错误；能连续解出 64 字节以上真实内容的，误判概率已经
        低到可以直接定案，不必再付整包解压的代价。
        store 没有压缩冗余可用，只能整包算 CRC。
        """
        if self.info.file_size <= 4096 or not self._is_deflate:
            return self._full_zipcrypto(pwd_bytes)

        probe = min(self.info.compress_size, 12 + 2048)
        try:
            with open(self.path, "rb") as f:
                f.seek(self._data_offset)
                raw = f.read(probe)
            plain = _zc_decrypt(pwd_bytes, raw)[12:]
            out = zlib.decompressobj(-15).decompress(bytes(plain))
        except (zlib.error, OSError):
            return False
        return len(out) >= 64

    def _full_zipcrypto(self, pwd_bytes):
        """整包解密并核对 CRC32，杜绝 1/256 预筛带来的误报。"""
        try:
            self.zf.read(self.member, pwd=pwd_bytes)
            return True
        except Exception:
            return False

    def close(self):
        try:
            self.zf.close()
        except Exception:
            pass


class PasswordSource:
    """线程安全的密码候选源，惰性生成，按批分发。

    逐条加锁会让几十个线程在 GIL 上互相争抢，成为瓶颈；
    改为每次领取一批候选，锁只在批次边界出现一次。
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._it = None
        self._done = False

    def set(self, iterator):
        with self._lock:
            self._it = iterator
            self._done = False

    def next_batch(self, size):
        with self._lock:
            if self._done or self._it is None:
                return []
            out = []
            append = out.append
            it = self._it
            try:
                for _ in range(size):
                    append(next(it))
            except StopIteration:
                self._done = True
            return out

    def finish(self):
        with self._lock:
            self._done = True


def dict_iterator(path, encoding):
    with open(path, "r", encoding=encoding, errors="ignore") as f:
        for line in f:
            yield line.rstrip("\r\n")


def brute_iterator(chars, min_len, max_len):
    chars = "".join(dict.fromkeys(chars))  # 去重保序
    for length in range(min_len, max_len + 1):
        for combo in itertools.product(chars, repeat=length):
            yield "".join(combo)


def download_dict(url, dest_path, progress_cb=None, timeout=25, retries=3):
    """从公开 URL 下载字典到 dest_path，带超时与重试。返回保存的文件路径。"""
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            if progress_cb:
                progress_cb("第 %d/%d 次尝试连接…" % (attempt, retries))
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                total = int(resp.headers.get("Content-Length") or 0)
                data = bytearray()
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    data.extend(chunk)
                    if progress_cb and total:
                        progress_cb("下载中 %d%%（%d/%d 字节）"
                                    % (min(100, len(data) * 100 // total), len(data), total))
            # 部分源是 .gz 压缩
            if url.endswith(".gz"):
                data = bytearray(gzip.decompress(bytes(data)))
            with open(dest_path, "wb") as f:
                f.write(data)
            if progress_cb:
                progress_cb("下载完成")
            return dest_path
        except Exception as e:
            last_err = e
            if progress_cb:
                progress_cb("失败：%s" % str(e)[:60])
            time.sleep(0.6)
    raise RuntimeError("下载失败（已重试 %d 次）：%s" % (retries, last_err))


def wordlist_dir():
    """字典目录：优先程序目录，不可写时回退到 %APPDATA%/ZipRecover/wordlists。"""
    primary = os.path.join(app_dir(), "wordlists")
    try:
        os.makedirs(primary, exist_ok=True)
        probe = os.path.join(primary, ".write_probe")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(probe)
        return primary
    except Exception:
        fallback = os.path.join(os.path.dirname(config_path()), "wordlists")
        os.makedirs(fallback, exist_ok=True)
        return fallback


def ensure_builtin_dict():
    """确保内置离线字典存在，返回其路径。"""
    folder = wordlist_dir()
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "builtin_common.txt")
    # 内容变化时自动刷新（便于程序升级字典后更新缓存）
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(BUILTIN_COMMON)
    else:
        try:
            with open(path, "r", encoding="utf-8") as f:
                if f.read() != BUILTIN_COMMON:
                    with open(path, "w", encoding="utf-8") as f2:
                        f2.write(BUILTIN_COMMON)
        except Exception:
            pass
    return path


class CrackEngine:
    def __init__(self, path, member, etype, source, num_threads, batch_size=DICT_BATCH):
        self.path, self.member, self.etype = path, member, etype
        self.source = source
        self.batch_size = max(16, int(batch_size))
        self.num_threads = max(1, min(32, num_threads))
        if etype != ENCRYPT_AES:
            # ZipCrypto 的预筛与解密都是纯 Python 字节运算，全程持有 GIL，
            # 多开线程只会互相抢时间片；单线程反而更快更省电。
            self.num_threads = 1
        self.stop_event = threading.Event()
        self.found_event = threading.Event()
        self.found_pwd = None
        self._tried = 0
        self._lock = threading.Lock()
        self._threads = []
        self._start_time = None
        # 滑动窗口测速：只保留最近几秒的采样点
        self._samples = []

    def start(self):
        self._start_time = time.time()
        self._samples = [(self._start_time, 0)]
        for _ in range(self.num_threads):
            t = threading.Thread(target=self._worker, daemon=True)
            t.start()
            self._threads.append(t)

    def _worker(self):
        checker = None
        try:
            checker = PasswordChecker(self.path, self.member, self.etype)
            while not self.stop_event.is_set() and not self.found_event.is_set():
                batch = self.source.next_batch(self.batch_size)
                if not batch:
                    break
                local = 0
                for pwd in batch:
                    if self.stop_event.is_set() or self.found_event.is_set():
                        break
                    local += 1
                    if checker.check(pwd):
                        self.found_pwd = pwd
                        self.found_event.set()
                        self.stop_event.set()
                        break
                if local:
                    with self._lock:
                        self._tried += local
        finally:
            if checker:
                checker.close()

    def stop(self):
        self.stop_event.set()
        self.source.finish()

    def _speed(self, now, tried):
        """用最近 3 秒的采样计算瞬时速度，避免均值被启动初期拖慢。"""
        self._samples.append((now, tried))
        cutoff = now - 3.0
        while len(self._samples) > 2 and self._samples[0][0] < cutoff:
            self._samples.pop(0)
        t0, n0 = self._samples[0]
        dt = now - t0
        return (tried - n0) / dt if dt > 0.2 else 0.0

    def stats(self):
        now = time.time()
        elapsed = now - self._start_time if self._start_time else 0.0
        with self._lock:
            tried = self._tried
        speed = self._speed(now, tried) if elapsed > 0.3 else 0.0
        alive = any(t.is_alive() for t in self._threads) if self._threads else False
        done = self.found_event.is_set() or (bool(self._threads) and not alive)
        return {"tried": tried, "elapsed": elapsed, "speed": speed,
                "done": done, "found": self.found_event.is_set(),
                "pwd": self.found_pwd}


# ---------------------------------------------------------------- GUI

def parse_drop_paths(data):
    """解析 tkdnd 拖拽事件里的路径串。

    tkdnd 用空格分隔多个文件，含空格/花括号的路径会用 {} 包起来，
    少数平台还会用反斜杠转义。这里按它的规则还原成路径列表。
    """
    paths = []
    buf = []
    i = 0
    n = len(data)
    while i < n:
        ch = data[i]
        if ch == "{":
            end = data.find("}", i + 1)
            if end == -1:  # 花括号不配对，剩下的整体当作一个路径
                buf.append(data[i + 1:])
                i = n
            else:
                paths.append(data[i + 1:end])
                i = end + 1
        elif ch == " ":
            if buf:
                paths.append("".join(buf))
                buf = []
            i += 1
        elif ch == "\\" and i + 1 < n and data[i + 1] in " {}":
            buf.append(data[i + 1])  # 转义的空格/花括号
            i += 2
        else:
            buf.append(ch)
            i += 1
    if buf:
        paths.append("".join(buf))
    return [p for p in (s.strip() for s in paths) if p]


def resource_path(*parts):
    """打包成 exe 后资源在 _MEIPASS 下，源码运行时在同目录。"""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *parts)


def create_root():
    """优先用支持拖拽的根窗口，失败则退回普通 Tk。"""
    root = None
    if HAS_DND:
        try:
            root = TkinterDnD.Tk()
        except Exception:
            root = None
    if root is None:
        root = tk.Tk()
    try:
        ico = resource_path("assets", "app.ico")
        if os.path.exists(ico):
            root.iconbitmap(default=ico)
    except Exception:
        pass
    return root


class App:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("760x700")
        self.root.minsize(700, 640)
        self.engine = None
        self.total = 0
        self.zip_path = ""
        self._info_before_drag = None
        self._ui_finished = False
        self.settings = load_settings()

        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background="#f4f6fa")
        style.configure("Card.TLabelframe", background="#ffffff")
        style.configure("Card.TLabelframe.Label", background="#ffffff",
                        foreground="#1e293b", font=("Microsoft YaHei UI", 10, "bold"))
        style.configure("TLabel", background="#f4f6fa", foreground="#1e293b",
                        font=("Microsoft YaHei UI", 10))
        style.configure("Title.TLabel", background="#f4f6fa", foreground="#1d4ed8",
                        font=("Microsoft YaHei UI", 17, "bold"))
        style.configure("Watermark.TLabel", background="#f4f6fa", foreground="#94a3b8",
                        font=("Microsoft YaHei UI", 10, "italic"))
        style.configure("Hint.TLabel", background="#f4f6fa", foreground="#64748b",
                        font=("Microsoft YaHei UI", 9))
        style.configure("Warn.TLabel", background="#fef2f2", foreground="#b91c1c",
                        font=("Microsoft YaHei UI", 9))
        style.configure("Result.TLabel", background="#f0fdf4", foreground="#15803d",
                        font=("Consolas", 15, "bold"))
        style.configure("Start.TButton", font=("Microsoft YaHei UI", 11, "bold"),
                        foreground="#ffffff", background="#2563eb", padding=8)
        style.map("Start.TButton", background=[("active", "#1d4ed8"), ("disabled", "#93c5fd")])
        style.configure("Stop.TButton", font=("Microsoft YaHei UI", 11), padding=8)

        self._build_ui()
        self._restore_settings()
        self._enable_dnd()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(120, self._refresh)

    def _build_ui(self):
        root = self.root
        main = ttk.Frame(root, padding=14)
        main.pack(fill="both", expand=True)

        # 标题行（左：标题  右：作者水印）
        title_row = ttk.Frame(main, style="TFrame")
        title_row.pack(fill="x")
        ttk.Label(title_row, text="🔐 " + APP_TITLE, style="Title.TLabel").pack(side="left")
        ttk.Label(title_row, text=AUTHOR, style="Watermark.TLabel").pack(side="right")

        # 合法声明
        ttk.Label(main,
                  text="⚠ 合法使用声明：本工具仅用于恢复您本人拥有、或已获明确合法授权的压缩包密码。",
                  style="Warn.TLabel").pack(fill="x", pady=(6, 2), ipady=4, ipadx=6)
        ttk.Label(main,
                  text="     未经授权破解他人文件可能违法，使用者需自行承担全部责任。",
                  style="Hint.TLabel").pack(anchor="w")

        # --- 目标文件 ---
        f1 = ttk.LabelFrame(main, text=" ① 目标压缩包（把 ZIP 拖进窗口即可载入） ",
                            style="Card.TLabelframe", padding=10)
        f1.pack(fill="x", pady=(12, 0))
        self.var_path = tk.StringVar()
        ttk.Entry(f1, textvariable=self.var_path, font=("Microsoft YaHei UI", 10)).pack(
            side="left", fill="x", expand=True, ipady=4)
        ttk.Button(f1, text="浏览...", command=self._choose_file).pack(side="left", padx=(8, 0))
        self.var_info = tk.StringVar(
            value="尚未选择文件（支持 .zip；拖入 .txt 可当作字典）")
        ttk.Label(f1, textvariable=self.var_info, style="Hint.TLabel").pack(
            fill="x", pady=(6, 0))

        # --- 破解方式 ---
        f2 = ttk.LabelFrame(main, text=" ② 破解方式 ", style="Card.TLabelframe", padding=10)
        f2.pack(fill="x", pady=(10, 0))
        nb = ttk.Notebook(f2)
        nb.pack(fill="both", expand=True)

        # 字典攻击页
        p_dict = ttk.Frame(nb, padding=10, style="TFrame")
        nb.add(p_dict, text="  字典攻击  ")
        self.var_dict = tk.StringVar()
        row = ttk.Frame(p_dict, style="TFrame")
        row.pack(fill="x")
        ttk.Entry(row, textvariable=self.var_dict, font=("Microsoft YaHei UI", 10)).pack(
            side="left", fill="x", expand=True, ipady=3)
        ttk.Button(row, text="选择字典", command=self._choose_dict).pack(side="left", padx=(8, 0))
        row2 = ttk.Frame(p_dict, style="TFrame")
        row2.pack(fill="x", pady=(8, 0))
        ttk.Label(row2, text="字典编码：").pack(side="left")
        self.var_enc = ttk.Combobox(row2, values=["utf-8", "gbk", "latin-1", "utf-16"],
                                    state="readonly", width=12)
        self.var_enc.set("utf-8")
        self.var_enc.pack(side="left")
        ttk.Label(row2, text="  （逐行读取密码，适合已知习惯/泄露字典）",
                  style="Hint.TLabel").pack(side="left")

        # 在线公开字典库
        online = ttk.LabelFrame(p_dict, text=" 在线公开字典库 ", padding=8)
        online.pack(fill="x", pady=(10, 0))
        row_on = ttk.Frame(online, style="TFrame")
        row_on.pack(fill="x")
        ttk.Label(row_on, text="选择字典：").pack(side="left")
        self.var_online = ttk.Combobox(
            row_on,
            values=[d[0] for d in ONLINE_DICTS] + ["内置常用密码（离线）"],
            state="readonly", width=24)
        self.var_online.current(len(ONLINE_DICTS))  # 默认选中内置离线
        self.var_online.pack(side="left")
        ttk.Button(row_on, text="⬇ 下载并加载", command=self._download_dict).pack(side="left", padx=(8, 0))
        self.var_online_hint = tk.StringVar(value="提示：在线字典来自公开的 SecLists 项目，需联网；内置字典无需联网")
        ttk.Label(online, textvariable=self.var_online_hint,
                  style="Hint.TLabel", wraplength=660, justify="left").pack(
            fill="x", pady=(6, 0))

        # 暴力破解页
        p_brute = ttk.Frame(nb, padding=10, style="TFrame")
        nb.add(p_brute, text="  暴力破解  ")
        ttk.Label(p_brute, text="字符集：").pack(anchor="w")
        cs = ttk.Frame(p_brute, style="TFrame")
        cs.pack(fill="x", pady=(4, 0))
        self.v_digit = tk.BooleanVar(value=True)
        self.v_lower = tk.BooleanVar(value=True)
        self.v_upper = tk.BooleanVar(value=False)
        self.v_sym = tk.BooleanVar(value=False)
        for text, var in [("数字 0-9", self.v_digit), ("小写 a-z", self.v_lower),
                          ("大写 A-Z", self.v_upper), ("符号", self.v_sym)]:
            ttk.Checkbutton(cs, text=text, variable=var).pack(side="left", padx=(0, 14))
        row3 = ttk.Frame(p_brute, style="TFrame")
        row3.pack(fill="x", pady=(8, 0))
        ttk.Label(row3, text="自定义字符：").pack(side="left")
        self.var_custom = tk.StringVar()
        ttk.Entry(row3, textvariable=self.var_custom, width=28).pack(side="left")
        row4 = ttk.Frame(p_brute, style="TFrame")
        row4.pack(fill="x", pady=(8, 0))
        ttk.Label(row4, text="密码长度：从").pack(side="left")
        self.var_min = ttk.Spinbox(row4, from_=1, to=20, width=4)
        self.var_min.set("1")
        self.var_min.pack(side="left", padx=4)
        ttk.Label(row4, text="到").pack(side="left")
        self.var_max = ttk.Spinbox(row4, from_=1, to=20, width=4)
        self.var_max.set("6")
        self.var_max.pack(side="left", padx=4)
        ttk.Label(row4, text="位  （长度越大组合数呈指数增长）",
                  style="Hint.TLabel").pack(side="left")
        self.var_nb = nb
        self.page_dict, self.page_brute = p_dict, p_brute

        # --- 控制 ---
        f3 = ttk.LabelFrame(main, text=" ③ 开始 ", style="Card.TLabelframe", padding=10)
        f3.pack(fill="x", pady=(10, 0))
        row5 = ttk.Frame(f3, style="TFrame")
        row5.pack(fill="x")
        ttk.Label(row5, text="线程数：").pack(side="left")
        self.var_threads = ttk.Spinbox(row5, from_=1, to=32, width=5)
        self.var_threads.set("8")
        self.var_threads.pack(side="left")
        ttk.Label(row5, text="  （线程越多越快，占用 CPU 越高）",
                  style="Hint.TLabel").pack(side="left")
        self.btn_start = ttk.Button(row5, text="▶ 开始恢复", style="Start.TButton",
                                    command=self._start)
        self.btn_start.pack(side="right")
        self.btn_stop = ttk.Button(row5, text="■ 停止", style="Stop.TButton",
                                   command=self._stop, state="disabled")
        self.btn_stop.pack(side="right", padx=(0, 8))

        # --- 进度 ---
        f4 = ttk.LabelFrame(main, text=" 运行状态 ", style="Card.TLabelframe", padding=10)
        f4.pack(fill="x", pady=(10, 0))
        self.var_status = tk.StringVar(value="就绪")
        ttk.Label(f4, textvariable=self.var_status).pack(anchor="w")
        self.pb = ttk.Progressbar(f4, mode="determinate", maximum=100)
        self.pb.pack(fill="x", pady=(8, 4))
        self.var_stat = tk.StringVar(value="已尝试: 0    速度: 0 次/秒    用时: 00:00:00")
        ttk.Label(f4, textvariable=self.var_stat, style="Hint.TLabel").pack(anchor="w")

        # --- 结果 ---
        f5 = ttk.LabelFrame(main, text=" 恢复结果 ", style="Card.TLabelframe", padding=12)
        f5.pack(fill="x", pady=(10, 0))
        self.var_result = tk.StringVar(value="（等待破解）")
        self.lbl_result = ttk.Label(f5, textvariable=self.var_result, style="Result.TLabel")
        self.lbl_result.pack(side="left", fill="x", expand=True, ipady=6, ipadx=8)
        self.btn_copy = ttk.Button(f5, text="复制密码", command=self._copy, state="disabled")
        self.btn_copy.pack(side="left", padx=(8, 0))

    # ------------------------------------------------------------ 设置

    def _restore_settings(self):
        s = self.settings
        try:
            if s.get("threads"):
                self.var_threads.set(str(s["threads"]))
            if s.get("dict_path") and os.path.isfile(s["dict_path"]):
                self.var_dict.set(s["dict_path"])
            if s.get("encoding"):
                self.var_enc.set(s["encoding"])
            self.v_digit.set(bool(s.get("charset_digit", True)))
            self.v_lower.set(bool(s.get("charset_lower", True)))
            self.v_upper.set(bool(s.get("charset_upper", False)))
            self.v_sym.set(bool(s.get("charset_symbol", False)))
            if s.get("custom"):
                self.var_custom.set(s["custom"])
            if s.get("min_len"):
                self.var_min.set(str(s["min_len"]))
            if s.get("max_len"):
                self.var_max.set(str(s["max_len"]))
            if s.get("mode") == "brute":
                self.var_nb.select(self.page_brute)
            elif s.get("mode") == "dict":
                self.var_nb.select(self.page_dict)
        except Exception:
            pass

    def _collect_settings(self):
        return {
            "threads": self.var_threads.get(),
            "dict_path": self.var_dict.get().strip(),
            "encoding": self.var_enc.get(),
            "charset_digit": self.v_digit.get(),
            "charset_lower": self.v_lower.get(),
            "charset_upper": self.v_upper.get(),
            "charset_symbol": self.v_sym.get(),
            "custom": self.var_custom.get(),
            "min_len": self.var_min.get(),
            "max_len": self.var_max.get(),
            "mode": "brute" if self.var_nb.index(self.var_nb.select()) == 1 else "dict",
        }

    def _on_close(self):
        save_settings(self._collect_settings())
        self._stop()
        self.root.destroy()

    # ------------------------------------------------------------ 事件
    def _choose_file(self):
        p = filedialog.askopenfilename(
            title="选择加密的 ZIP 压缩包",
            filetypes=[("ZIP 压缩包", "*.zip"), ("所有文件", "*.*")])
        if p:
            self.load_file(p)

    def load_file(self, path):
        """解析并载入目标压缩包；浏览按钮、拖拽、命令行参数共用此入口。"""
        if self._is_running():
            messagebox.showwarning("正在破解",
                                  "请先点击「停止」结束当前任务，再更换文件。")
            return False
        path = (path or "").strip().strip('"')
        if not path or not os.path.isfile(path):
            messagebox.showerror("文件不存在", "找不到该文件：\n%s" % path)
            return False
        if pyzipper is None:
            messagebox.showwarning("依赖缺失", "未安装 pyzipper，AES 加密包将无法处理。")
        try:
            count, etype, member, slow = inspect_detail(path)
        except Exception as e:
            messagebox.showerror("无法读取", "该文件不是有效的 ZIP 压缩包：\n%s" % e)
            return False
        if count == 0:
            messagebox.showinfo("未加密", "该压缩包没有密码保护，无需恢复。")
            return False
        self.zip_path = path
        self.var_path.set(path)
        self.var_info.set("加密类型: %s   |   加密文件数: %d   |   校验目标: %s"
                          % (etype, count, member))
        if slow:
            self.var_status.set(
                "提示：该包为 STORE 存储且只有一个加密条目，校验会明显偏慢，建议用精确字典"
            )
        return True

    def load_dict_file(self, path):
        """把拖进来的文本文件当作密码字典。"""
        path = (path or "").strip().strip('"')
        if not path or not os.path.isfile(path):
            return False
        self.var_dict.set(path)
        try:
            self.var_nb.select(self.page_dict)
        except Exception:
            pass
        self.var_status.set("已载入字典：%s" % os.path.basename(path))
        return True

    def _is_running(self):
        try:
            return str(self.btn_stop["state"]) == "normal"
        except Exception:
            return False

    # ------------------------------------------------------------ 拖拽
    def _enable_dnd(self):
        """把整个窗口注册成拖放目标。

        ttk 的每个控件都是独立窗口，拖到子控件上时事件由子控件接收，
        所以需要递归注册，才能做到「拖到界面任意位置都生效」。
        """
        if not HAS_DND:
            return
        self._info_before_drag = None
        for widget in self._walk_widgets(self.root):
            try:
                widget.drop_target_register(DND_FILES)
                widget.dnd_bind("<<Drop>>", self._on_drop)
                widget.dnd_bind("<<DropEnter>>", self._on_drag_enter)
                widget.dnd_bind("<<DropLeave>>", self._on_drag_leave)
            except Exception:
                continue

    def _walk_widgets(self, widget):
        yield widget
        try:
            children = widget.winfo_children()
        except Exception:
            return
        for child in children:
            yield from self._walk_widgets(child)

    def _on_drag_enter(self, event):
        if self._info_before_drag is None:
            self._info_before_drag = self.var_info.get()
        self.var_info.set("松开鼠标即可载入（ZIP 作为目标包，TXT 作为字典）")

    def _on_drag_leave(self, event):
        if self._info_before_drag is not None:
            self.var_info.set(self._info_before_drag)
            self._info_before_drag = None

    def _on_drop(self, event):
        if self._info_before_drag is not None:
            self.var_info.set(self._info_before_drag)
            self._info_before_drag = None

        paths = parse_drop_paths(event.data or "")
        if not paths:
            return
        if self._is_running():
            messagebox.showwarning("正在破解",
                                  "请先点击「停止」结束当前任务，再拖入新文件。")
            return

        # 第一个 .zip 作为目标包；没有 zip 时把文本文件当字典
        target = next((p for p in paths if p.lower().endswith(".zip")), None)
        if target:
            self.load_file(target)
            return
        text = next((p for p in paths
                     if p.lower().endswith((".txt", ".dic", ".lst"))), None)
        if text:
            self.load_dict_file(text)
            return
        messagebox.showinfo("不支持的文件",
                            "请拖入 .zip 压缩包（作为目标），或 .txt 字典文件。")

    def _choose_dict(self):
        p = filedialog.askopenfilename(title="选择密码字典", filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")])
        if p:
            self.var_dict.set(p)

    def _download_dict(self):
        idx = self.var_online.current()
        if idx < 0:
            messagebox.showwarning("提示", "请先选择一个字典源")
            return
        folder = wordlist_dir()
        if idx >= len(ONLINE_DICTS):  # 内置离线字典
            path = ensure_builtin_dict()
            self.var_dict.set(path)
            self.var_enc.set("utf-8")
            self.var_online_hint.set("已加载内置离线字典（%s）" % os.path.basename(path))
            messagebox.showinfo("完成", "已加载内置常用密码字典（无需联网）")
            return

        name, url, enc, desc = ONLINE_DICTS[idx]
        safe = "".join(ch for ch in name if ch.isalnum() or ch in "-_") or "dict"
        dest = os.path.join(folder, safe + ".txt")

        # 已下载过则直接复用
        if os.path.exists(dest) and os.path.getsize(dest) > 0:
            self.var_dict.set(dest)
            self.var_enc.set(enc)
            self.var_online_hint.set("已加载本地缓存：%s（如需更新可删除该文件后重试）" % dest)
            return

        self.btn_start.config(state="disabled")
        self.var_online_hint.set("正在下载 %s …" % name)

        def work():
            try:
                download_dict(url, dest, progress_cb=lambda m: self.root.after(
                    0, lambda msg=m: self.var_online_hint.set(msg)))
                self.root.after(0, lambda: self._on_download_done(dest, enc, name))
            except Exception as e:
                self.root.after(0, lambda err=e: self._on_download_fail(err))

        threading.Thread(target=work, daemon=True).start()

    def _on_download_done(self, dest, enc, name):
        self.var_dict.set(dest)
        self.var_enc.set(enc)
        self.var_online_hint.set("✅ 已下载并加载「%s」：%s" % (name, dest))
        self.btn_start.config(state="normal")
        messagebox.showinfo("下载完成", "字典已保存到：\n%s\n\n已自动设为当前字典。" % dest)

    def _on_download_fail(self, err):
        self.var_online_hint.set("❌ 下载失败：%s" % str(err)[:120])
        self.btn_start.config(state="normal")
        messagebox.showerror("下载失败",
                             "%s\n\n可能原因：网络不通 / 无法访问 GitHub。\n"
                             "可改用「内置常用密码（离线）」，或手动下载字典后点「选择字典」加载。" % err)

    def _build_source(self):
        page = self.var_nb.index(self.var_nb.select())
        if page == 0:  # 字典
            path = self.var_dict.get().strip()
            if not path or not os.path.isfile(path):
                raise ValueError("请先选择一个有效的密码字典文件")
            enc = self.var_enc.get()
            try:
                with open(path, "r", encoding=enc, errors="ignore") as f:
                    self.total = sum(1 for _ in f)
            except Exception as e:
                raise ValueError("无法读取字典：%s" % e)
            if self.total == 0:
                raise ValueError("字典文件为空")
            return dict_iterator(path, enc), DICT_BATCH
        else:  # 暴力
            chars = ""
            if self.v_digit.get():
                chars += "0123456789"
            if self.v_lower.get():
                chars += "abcdefghijklmnopqrstuvwxyz"
            if self.v_upper.get():
                chars += "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
            if self.v_sym.get():
                chars += "!@#$%^&*()-_=+[]{};:'\",.<>/?\\|`~"
            chars += self.var_custom.get()
            chars = "".join(dict.fromkeys(chars))
            if not chars:
                raise ValueError("请至少选择一种字符集或输入自定义字符")
            try:
                lo, hi = int(self.var_min.get()), int(self.var_max.get())
            except ValueError:
                raise ValueError("密码长度必须是数字")
            if not (1 <= lo <= hi <= 20):
                raise ValueError("密码长度范围需在 1~20 之间，且最小值不大于最大值")
            self.total = sum(len(chars) ** n for n in range(lo, hi + 1))
            return brute_iterator(chars, lo, hi), BRUTE_BATCH

    def _start(self):
        if not self.zip_path:
            messagebox.showwarning("提示", "请先选择目标压缩包")
            return
        try:
            src, batch_size = self._build_source()
        except ValueError as e:
            messagebox.showwarning("参数错误", str(e))
            return
        _, etype, member = inspect_archive(self.zip_path)
        try:
            threads = int(self.var_threads.get())
        except ValueError:
            threads = 8
        source = PasswordSource()
        source.set(src)
        self.engine = CrackEngine(self.zip_path, member, etype, source, threads, batch_size)
        try:
            self.engine.start()
        except Exception as e:
            messagebox.showerror("启动失败", str(e))
            self.engine = None
            return
        self._ui_finished = False
        save_settings(self._collect_settings())
        self.pb["value"] = 0
        if self.engine.num_threads == 1 and threads > 1:
            self.var_status.set("正在恢复密码…（ZipCrypto 为纯 Python 计算，已自动单线程）")
        else:
            self.var_status.set("正在恢复密码…")
        self.var_result.set("（破解中…）")
        self.btn_copy.config(state="disabled")
        self.btn_start.config(state="disabled")
        self.btn_stop.config(state="normal")

    def _stop(self):
        if self.engine:
            self.engine.stop()
            self.var_status.set("已手动停止")
            self.btn_start.config(state="normal")
            self.btn_stop.config(state="disabled")

    def _copy(self):
        pwd = self.engine.found_pwd if self.engine else None
        if pwd:
            self.root.clipboard_clear()
            self.root.clipboard_append(pwd)
            self.var_status.set("密码已复制到剪贴板")

    def _refresh(self):
        if self.engine:
            s = self.engine.stats()
            tried = s["tried"]
            eta = ""
            if self.total and s["speed"] > 1:
                remain = max(0, self.total - tried) / s["speed"]
                eta = "    预计剩余: %s" % self._fmt_time(remain)
            total_txt = ""
            if self.total:
                total_txt = " / %,d (%.2f%%)" % (self.total, min(100.0, tried / self.total * 100)) \
                    if self.total else ""
            self.var_stat.set("已尝试: %s%s    速度: %s 次/秒    用时: %s%s"
                              % (f"{tried:,}", total_txt, f"{s['speed']:,.0f}",
                                 self._fmt_time(s["elapsed"]), eta))
            if self.total:
                pct = min(100.0, tried / self.total * 100)
                self.pb["value"] = pct
            if s["found"]:
                if not self._ui_finished:
                    self._ui_finished = True
                    self.var_status.set("✅ 密码已找到！")
                    self.var_result.set("密码: " + s["pwd"])
                    self.btn_copy.config(state="normal")
                    self.btn_start.config(state="normal")
                    self.btn_stop.config(state="disabled")
                    self.pb["value"] = 100
            elif s["done"]:
                if not self._ui_finished:
                    self._ui_finished = True
                    if self.var_status.get() != "已手动停止":
                        self.var_status.set("❌ 未找到匹配密码，可调整字典/字符集后重试")
                    self.btn_start.config(state="normal")
                    self.btn_stop.config(state="disabled")
        self.root.after(120, self._refresh)

    @staticmethod
    def _fmt_time(sec):
        sec = int(sec)
        return "%02d:%02d:%02d" % (sec // 3600, (sec % 3600) // 60, sec % 60)


def _initial_target_from_argv(argv):
    """把文件拖到 exe 图标上启动时，文件路径会作为命令行参数传进来。"""
    for arg in argv:
        if arg.startswith("-"):
            continue
        candidate = arg.strip().strip('"')
        if os.path.isfile(candidate):
            return candidate
    return None


def main():
    if sys.platform == "win32":
        enable_dpi_awareness()
    root = create_root()
    try:
        root.iconname(APP_TITLE)
    except Exception:
        pass
    app = App(root)
    initial = _initial_target_from_argv(sys.argv[1:])
    if initial:
        root.after(200, lambda: app.load_file(initial))
    root.mainloop()


if __name__ == "__main__":
    main()
