# 开发文档

面向修改代码、构建发布物的人。只想用工具的话看 [README.md](README.md)。

## 环境

Python 3.8+，Windows / Linux / macOS 均可运行源码（打包 exe 需要 Windows）。

```bash
pip install -r requirements.txt
python zip_recover.py
```

Linux 上跑界面需要图形环境，无头环境可用 `xvfb-run -a python zip_recover.py`。

## 构建

Windows 上执行 `build_exe.bat`，会依次构建两种产物并自动自检。

手动：

```bash
pip install -r requirements.txt

# 单文件版 → dist/onefile/zip_recover.exe
pyinstaller --noconfirm --clean --distpath dist/onefile --workpath build/onefile zip_recover.spec

# 免安装文件夹版 → dist/onedir/zip_recover/
# Windows 用 set ZR_ONEDIR=1，Linux/macOS 用 ZR_ONEDIR=1 前缀
ZR_ONEDIR=1 pyinstaller --noconfirm --clean --distpath dist/onedir --workpath build/onedir zip_recover.spec
```

`zip_recover.spec` 用环境变量 `ZR_ONEDIR` 切换模式：未设置走 onefile，设为 `1` 走 onedir。

## 打包参数为什么这么设

| 配置 | 取值 | 理由 |
|------|------|------|
| `upx` | `False` | UPX 压缩过的可执行文件是杀软启发式的重点怀疑对象，大量恶意样本靠它藏身。CI 环境没装 UPX 所以体积不变，但本地装了 UPX 的机器上 PyInstaller 会自动压缩，必须显式关掉 |
| `version` | `version_info.txt` | 没有版本资源的 exe 在属性里一片空白，观感和信誉都吃亏 |
| `manifest` | `app.manifest` | 显式 `asInvoker`，不请求管理员权限，运行时不弹 UAC；提权后拖拽还会因 UIPI 失效，所以更不能用管理员 |
| `icon` | `assets/app.ico` | 默认的 PyInstaller 图标辨识度低，也不利于建立信任 |
| `console` | `False` | GUI 程序不弹黑框 |
| `excludes` | numpy / pandas / matplotlib / PIL / scipy | 减少体积与打包时间，这些库在密码校验路径上完全用不到 |

`app.manifest` 里还声明了 `dpiAware=permonitorv2`，与代码中 `SetProcessDpiAwarenessContext(-4)` 保持一致，
高分屏下界面不会模糊。`activeCodePage` 没有声明成 UTF-8，避免影响依赖 ANSI 代码页的第三方库。

### 两种产物的差别

| | onefile | onedir |
|---|---|---|
| 形态 | 单个 exe | exe + `_internal/` 目录 |
| 启动 | 每次把自身解压到 `%TEMP%\_MEIxxxx`，慢 2–4 秒 | 直接运行，1 秒内 |
| 杀软观感 | 「落地再执行」是启发式重点关注的形态 | 与普通程序无异，误报明显更低 |

onefile 的自解压行为是误报的主要来源，所以 onedir 是推荐的发布形态。

## 产物自检

```bash
python tools/verify_exe.py dist/onefile/zip_recover.exe --mode onefile
python tools/verify_exe.py dist/onedir/zip_recover/zip_recover.exe --mode onedir
```

检查项：版本资源是否写入、清单里有没有 `asInvoker`、有没有 UPX 特征、tkdnd 二进制与 Tcl 脚本是否齐全。

这几项**失效时构建不会报错**，只会静默地把问题带到用户手里（比如拖拽悄悄不能用、exe 属性空白），
所以 CI 里是硬性门槛，任一项不合规直接失败。

> 踩过的坑：tkdnd 的 dll 在 Windows 上叫 `libtkdnd2.10.3.dll`，带 `lib` 前缀，
> 最初用 `tkdnd*.dll` 通配匹配不到，导致 onedir 自检误报失败。现在按「路径含 tkdnd + 二进制后缀」判断。

## 测试

```bash
python test_core.py
```

10 项用例：AES 字典攻击、ZipCrypto 字典攻击、ZipCrypto 暴力破解、字典未命中收敛、未加密包识别、
批量分发完整性、拖拽路径解析、命令行参数解析、慢速路径判定、ZipCrypto 自动单线程。

界面拖拽链路的冒烟测试：

```bash
python tools/gui_smoke.py            # Windows / macOS
xvfb-run -a python tools/gui_smoke.py  # Linux 无头环境
```

## 目录结构

| 文件 | 说明 |
|------|------|
| `zip_recover.py` | 程序主源码 |
| `zip_recover.spec` | PyInstaller 配置，支持单文件 / 文件夹两种模式 |
| `app.manifest` | 应用清单：asInvoker、DPI 感知、系统兼容性 |
| `version_info.txt` | Windows 版本资源：产品名、版本、版权 |
| `assets/app.ico` | 程序与窗口图标 |
| `README-FIRST.txt` | 随发布包分发，给最终用户看的放行说明 |
| `test_core.py` | 核心逻辑回归测试 |
| `make_samples.py` | 生成测试用加密样本 |
| `tools/gui_smoke.py` | 界面冒烟测试 |
| `tools/verify_exe.py` | 构建产物自检 |
| `samples/` | 已知密码的测试样本与字典 |
| `wordlists/builtin_common.txt` | 内置离线字典 |

## 发布流程

推送 `v*` 标签即触发 [`.github/workflows/release.yml`](.github/workflows/release.yml)：

```bash
git tag -a v1.6 -m "v1.6" && git push origin v1.6
```

工作流在 windows-latest 上依次：跑测试 → 构建 onefile → 构建 onedir → 自检两个产物 →
打 zip（含 `README-FIRST.txt`）→ 生成 `SHA256SUMS.txt` → 创建 Release（正文取 `RELEASE_NOTES.md`）。

发版前记得同步改这几处版本号：

- `zip_recover.py` 的 `VERSION` 与文件头说明
- `version_info.txt` 的 `filevers` / `prodvers` / `FileVersion` / `ProductVersion`
- `RELEASE_NOTES.md`、`CHANGELOG.md`、README 的版本与下载文件名

## 代码签名

当前产物**未签名**，所以 Windows 首次运行会提示「未知发布者」。这是 SmartScreen 对未签名程序的
固定行为，改代码无法消除。开源项目有几条可选路径：

| 方案 | 成本 | 说明 |
|------|------|------|
| [SignPath Foundation](https://signpath.org/) | 免费 | 面向开源项目，需要一定活跃度，审核周期较长 |
| [Certum Open Source Code Signing](https://certum.store/) | 约 €29/年 | 专供开源项目，性价比最高 |
| 商业 OV / EV 证书 | 数百至数千元/年 | EV 可即时获得 SmartScreen 信任，OV 仍需积累声誉 |

拿到证书后在构建流程里加一步：

```powershell
signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 /f cert.pfx /p $env:CERT_PASSWORD dist\zip_recover.exe
```

注意时间戳服务器必须带，否则证书过期后签名会失效。

## 性能演进

### v1.4：重写 ZipCrypto 校验路径

旧实现的关键问题不是「算得慢」，而是**每个候选密码都要重建一遍解密环境**：

- `zipfile.open()` 每次都要建解密器、包成流对象
- ZipCrypto 只有 1 字节头部校验，命中后（1/256 概率）必须整包解压才能排除
- 10MB 的包配 20 万条字典，等于把 780 次 × 10MB 反复解一遍

改法：

| 改动 | 效果 |
|------|------|
| 只解 12 字节加密头比对校验位 | 单次尝试 74µs → 1.5µs |
| 校验目标优先 deflate 条目，命中后用 zlib 试解一段 | 1/256 的误判再筛掉三个数量级，整包 CRC 次数从数百降到个位数 |
| 多条目时借第二个条目的校验位联合判定 | STORE 场景整包校验再降一个数量级 |
| AES 改用 `hashlib.pbkdf2_hmac`（C 实现） | 省掉每密码重建 `AESZipDecrypter`，提速 4.5 倍 |
| ZipCrypto 自动单线程 | 纯 Python 字节运算全程持有 GIL，多线程只增加切换开销 |

实测（20 万条字典，10MB 加密 ZIP，Python 3.11 / 5 核）：

| 场景 | v1.3 | v1.4 | 提升 |
|------|------|------|------|
| ZipCrypto · 2KB 小包 | 5.9 秒 | 1.9 秒 | 3.0× |
| ZipCrypto · 10MB 压缩包 | 5.9 秒 | 2.5 秒 | 2.4× |
| ZipCrypto · 10MB 未压缩包 | 约 100 秒 | 6.4 秒 | 15× |
| AES-256 · 10MB（2 万条） | 17.3 秒 | 3.9 秒 | 4.5× |

### v1.2：批量分发与两段式校验

- 候选密码按批（字典 256 条 / 暴力 2048 条）分发，锁竞争从「每个密码一次」降到「每批一次」
- 先只解 1 字节判断，错误密码在压缩流处立即失败
- 滑动窗口测速，ETA 不被启动初期拖慢

| 版本 | 单次错误密码校验 | 20 万条整表 |
|------|------------------|-------------|
| v1.0 | 3.18 ms（每次完整解压） | 约 8 分钟 |
| v1.2 | 0.028 ms（解 1 字节即淘汰） | 9.3 秒 |
| v1.4 | 0.010 ms（解 12 字节头即淘汰） | 1.9 秒 |

### 已知的性能边界

- **AES 无法再快**：每个候选都要做 1000 轮 PBKDF2，这是格式规定，绕不过去
- **单个大文件 + 未压缩（STORE）**：1/256 的误判没有压缩冗余可以排除，只能整包算 CRC。
  包内若没有其他加密条目可借来做联合判定，速度会明显下降，载入时程序会提示
