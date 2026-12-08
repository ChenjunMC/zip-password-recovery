# 压缩包密码恢复工具

by ChenjunMC and WorkBuddy

一个带图形界面的 ZIP 密码恢复工具，支持字典攻击与多线程暴力破解。
当前版本：**v1.3**

> ⚠️ **合法使用声明**：本工具仅用于恢复您本人拥有、或已获得明确合法授权的压缩包密码。
> 未经授权破解他人文件可能违反法律，使用者需自行承担全部责任。

## 功能

- **拖拽即用**：把 ZIP 直接拖进窗口就自动解析加密类型；拖 `.txt` 当作字典载入；也可以把 ZIP 拖到 exe 图标上启动
- 支持 ZIP 传统加密（ZipCrypto）与 AES 加密（128/192/256 位，需 `pyzipper`）
- **字典攻击**：加载本地字典（UTF-8 / GBK / Latin-1 / UTF-16），或从内置「在线公开字典库」一键下载 SecLists 公开字典
- **暴力破解**：自定义字符集（数字/小写/大写/符号/自定义）与长度范围（1–20 位）
- 多线程加速（1–32 线程），实时显示进度、速度、已尝试数量与剩余时间
- 自动挑选体积最小的加密文件作为校验目标，速度最快
- 内置离线常用密码字典，断网也能用
- Windows 高分屏 DPI 感知，界面清晰不模糊
- 记住上次使用的参数，破解完成后可直接重新开始

## v1.3 更新

- **拖拽载入**：把 `.zip` 拖到窗口任意位置即可自动解析，不用再点「浏览」；拖入 `.txt` 会当作密码字典（自动切到字典页）
- **拖到图标上启动**：把 ZIP 拖到 exe 图标（或快捷方式）上，程序启动后直接载入该文件
- 拖拽经过窗口时状态栏会提示「松开鼠标即可载入」，避免误操作
- 未安装 `tkinterdnd2` 时自动降级为无拖拽模式，其余功能不受影响

## v1.2 更新

性能与体验双优化，详见 [CHANGELOG.md](CHANGELOG.md)：

- **候选密码按批分发**：锁竞争从「每个密码一次」降到「每批一次」，多线程吞吐明显提升
- **两段式校验**：先只解密解压 1 字节，错误密码在压缩流处立即失败；通过后再整包校验 CRC/HMAC。旧版每个错误密码都要完整解压整个成员才能发现密码不对，大文件下白白耗时
- **滑动窗口测速 + 预计剩余时间（ETA）**：进度估算不再被启动初期拖慢
- **参数记忆**：线程数、字典路径、字符集、长度等自动保存到 `%APPDATA%\ZipRecover\settings.json`
- **修复**：找回密码后「开始」按钮永久不可用，只能重启程序的问题

实测（2 MB 加密 ZIP + 20 万条字典，8 线程，Linux / Python 3.11）：

| 版本 | 单次错误密码校验 | 整表 20 万条 |
|------|------------------|--------------|
| v1.0 | 3.18 ms（每次完整解压） | 约 8 分钟 |
| v1.2 | 0.028 ms（解 1 字节即淘汰） | 9.3 秒 |

## 下载

不想装 Python 的话，直接到 [Releases](https://github.com/ChenjunMC/zip-password-recovery/releases/latest) 下载 Windows 独立版：

- `zip-password-recovery-v1.3-win64.exe`（约 13.3 MB，免安装、无需 Python）

> 单文件 exe 由 PyInstaller 打包，部分杀毒软件会误报，可添加信任或改用源码运行。

## 运行

需要 Python 3.8+：

```bash
pip install -r requirements.txt
python zip_recover.py
```

或直接使用 Release 页下载的 `zip-password-recovery-v1.3-win64.exe`（Windows 独立可执行文件，无需 Python）。

## 使用说明

1. **载入目标压缩包**（三种方式任选）：
   - 把 `.zip` 直接**拖进窗口**，自动解析加密类型
   - 把 `.zip` **拖到 exe 图标**上启动，程序打开即载入
   - 点击「浏览...」选择文件
2. **选择破解方式**：
   - **字典攻击**：选择合适的字典文件。若不确定，先试「内置常用密码（离线）」或「常见密码 Top 10000」；中文密码字典注意选择正确的编码（GBK / UTF-8）。
   - **暴力破解**：勾选字符集并设置长度范围。注意组合数随长度指数增长：

     | 字符集 | 6 位 | 8 位 |
     |--------|------|------|
     | 纯数字 | 100 万 | 1 亿 |
     | 小写字母 | 3 亿 | 2000 亿 |
     | 小写+数字 | 20 亿 | 2.8 万亿 |

3. **设置线程数**：默认 8，一般设为 CPU 核心数的 1–2 倍；线程过多反而因抢锁变慢。
4. **点击「开始恢复」**，等待结果。找到密码后可一键复制。

> 提示：先字典后暴力。字典跑完没找到再考虑扩大暴力范围，比一上来就暴力更省时间。

## 构建 EXE

Windows 上执行：

```bat
build_exe.bat
```

或手动：

```bash
pip install -r requirements.txt
pyinstaller --noconfirm --clean zip_recover.spec
```

输出位于 `dist/zip_recover.exe`。

推送 `v*` 标签时，GitHub Actions 会自动在 Windows 环境构建 exe 并创建 Release，见 `.github/workflows/release.yml`。

## 文件说明

| 文件 | 说明 |
|------|------|
| `zip_recover.py` | 程序主源码（v1.3） |
| `make_samples.py` | 生成测试用 AES 加密样本 |
| `test_core.py` | 核心逻辑回归测试 |
| `tools/gui_smoke.py` | 界面冒烟测试（验证拖拽链路，开发用） |
| `samples/` | 已知密码的测试样本与字典 |
| `wordlists/builtin_common.txt` | 内置离线常用密码字典 |
| `build_exe.bat` / `zip_recover.spec` | PyInstaller 打包配置 |

## 测试

```bash
python test_core.py
```

覆盖 8 项用例：AES 字典攻击、ZipCrypto 字典攻击、ZipCrypto 暴力破解、字典未命中收敛、未加密包识别、批量分发完整性、拖拽路径解析、命令行参数解析。

界面拖拽链路另有冒烟测试（Linux 下用 `xvfb-run -a python tools/gui_smoke.py`，Windows 下直接 `python tools\gui_smoke.py`）：

```bash
python tools/gui_smoke.py
```

## 常见问题

**Q：提示「未找到匹配密码」怎么办？**
A：说明当前字典/字符集里没有正确密码。可以先扩大字典（Top 100000 / darkc0de），或确认密码长度范围是否覆盖。

**Q：AES 加密包破解很慢？**
A：AES 每个候选密码都要做一次 PBKDF2（1000 轮）密钥派生，速度天然比 ZipCrypto 慢一个数量级，属于正常现象。优先用字典而不是暴力破解。

**Q：为什么多线程提速不明显？**
A：Python 有 GIL，纯计算场景多线程收益有限；但本工具的瓶颈在解密与 IO（zipfile 的解密、PBKDF2 在 C 层执行时会释放 GIL），实测仍有明显加速。线程数建议不超过 CPU 核心数的 2 倍。

**Q：把 ZIP 拖进窗口没反应？**
A：先确认拖的是 `.zip` 文件本身（不是快捷方式）。若仍无效，通常是这两种情况：① 程序以「管理员身份运行」，Windows 的 UIPI 机制会拦截来自普通权限资源管理器的拖拽——用普通权限启动本程序即可；② 源码运行时缺少 `tkinterdnd2`，执行 `pip install tkinterdnd2` 后重启。此时仍可用「浏览...」按钮选文件。

**Q：拖入多个文件会怎样？**
A：优先取其中第一个 `.zip` 作为目标包；如果拖入的是 `.txt`，会当作密码字典载入并自动切到「字典攻击」页。

**Q：杀毒软件报毒？**
A：PyInstaller 打包的单文件 exe 常被误报。可改用源码运行方式，或在杀软中添加信任。

## 相关项目

- Android 版：[zip-password-recovery-android](https://github.com/ChenjunMC/zip-password-recovery-android)（Kotlin 原生重写）

## 许可证

仅供学习与合法密码恢复用途。
