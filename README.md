# 压缩包密码恢复工具

by ChenjunMC and WorkBuddy

一个带图形界面的 ZIP 密码恢复工具，支持字典攻击与多线程暴力破解。
当前版本：**v1.5**

> ⚠️ **合法使用声明**：本工具仅用于恢复您本人拥有、或已获得明确合法授权的压缩包密码。
> 未经授权破解他人文件可能违反法律，使用者需自行承担全部责任。

## 功能

- **拖拽即用**：把 ZIP 直接拖进窗口就自动解析加密类型；拖 `.txt` 当作字典载入；也可以把 ZIP 拖到 exe 图标上启动
- 支持 ZIP 传统加密（ZipCrypto）与 AES 加密（128/192/256 位，需 `pyzipper`）
- **字典攻击**：加载本地字典（UTF-8 / GBK / Latin-1 / UTF-16），或从内置「在线公开字典库」一键下载 SecLists 公开字典
- **暴力破解**：自定义字符集（数字/小写/大写/符号/自定义）与长度范围（1–20 位）
- 多线程加速（AES 走多线程；ZipCrypto 自动单线程，见 FAQ），实时显示进度、速度、已尝试数量与剩余时间
- 自动挑选校验代价最小的加密文件作为目标（优先 deflate、其次体积最小），速度最快
- 内置离线常用密码字典，断网也能用
- Windows 高分屏 DPI 感知，界面清晰不模糊
- 记住上次使用的参数，破解完成后可直接重新开始

## v1.5 更新

**打包专项：让 Windows 少弹几次「未知发布者」**

上一个版本不少反馈是「Edge 下载要确认三次，运行还要确认三次」。那不是程序有病毒，
是未签名的 exe 在 Windows 上的固有待遇。这一版把能免费改善的部分都做了：

- **显式关闭 UPX**：UPX 压缩特征是被杀软重点盯上的对象。CI 环境本来就没装 UPX，所以这回体积没变（13.3 MB）；但本地装了 UPX 的人构建时 PyInstaller 会自动压缩，那一版才是误报重灾区，现在配置里彻底关掉
- **补齐版本资源**：exe 属性里终于有产品名、公司、版本、版权，不再是「一片空白」
- **自带启动清单**：显式声明 `asInvoker`，运行时不请求管理员权限，也就不会弹 UAC（顺带避免了提权后拖拽失效）
- **自己的图标**：不再是 PyInstaller 默认图标
- **新增免安装文件夹版**：直接运行、不往临时目录解压，启动从 3 秒降到 1 秒内，误报率也更低
- 发布时附带 `SHA256SUMS.txt`，可自行校验文件完整性

> 说明：**代码签名证书是唯一能彻底消除提示的办法**，个人项目通常不买（每年几百到几千元）。
> 上面这些改动能把「确认三次」压到「一次」，剩下的那一次是 SmartScreen 对未签名程序的固定动作，
> 详见下方 [Windows 安全提示](#windows-安全提示)。

## v1.4 更新

**性能专项：大字典不再「像卡住」**

- **自实现 ZipCrypto 校验**：只解 12 字节加密头比对校验位，密码错误时 255/256 在这里就返回，不再走 `zipfile.open()` 那套「建解密器 → 读流 → 整包解压」的路径
- **校验目标优先 deflate 条目**：拿到候选密码后先用 zlib 试解一小段，错误密码的随机流几乎立刻报错，把 ZipCrypto 固有的 1/256 误判再筛掉两三个数量级，避免反复整包解压
- **多条目联合判定**：同一压缩包里有多个加密条目时，借其他条目的校验位一起判断，STORE 场景整包 CRC 次数从数百降到个位数
- **AES 提速 4.5 倍**：改用 `hashlib` 的 C 实现 PBKDF2，省掉每密码重建解密器的开销
- **ZipCrypto 自动单线程**：预筛是纯 Python 字节运算，全程持有 GIL，多开线程只会互相抢时间片
- STORE 大文件单条目这类极端情况会在载入时给出提示

实测（20 万条字典，10MB 加密 ZIP，Python 3.11 / 5 核）：

| 场景 | v1.3 | v1.4 | 提升 |
|------|------|------|------|
| ZipCrypto · 2KB 小包 | 5.9 秒 | 1.9 秒 | 3.0× |
| ZipCrypto · 10MB 压缩包 | 5.9 秒 | 2.5 秒 | 2.4× |
| ZipCrypto · 10MB 未压缩包 | 约 100 秒 | 6.4 秒 | 15× |
| AES-256 · 10MB（2 万条） | 17.3 秒 | 3.9 秒 | 4.5× |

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
| v1.4 | 0.010 ms（解 12 字节头即淘汰） | 1.9 秒 |

## 下载

不想装 Python 的话，直接到 [Releases](https://github.com/ChenjunMC/zip-password-recovery/releases/latest) 下载 Windows 独立版：

| 文件 | 大小 | 说明 |
|------|------|------|
| `zip-password-recovery-v1.5-win64.zip` | 约 14 MB | **推荐**。免安装文件夹版，解压即用，启动快、误报少 |
| `zip-password-recovery-v1.5-win64.exe` | 约 13.3 MB | 单文件版，方便携带；每次启动要解压到临时目录，慢 2–4 秒 |
| `SHA256SUMS.txt` | 1 KB | 两个产物的 SHA-256，可校验完整性 |

两者功能完全一样。文件夹版压缩包里带有 `README-FIRST.txt`，写清了被 Windows 拦下来时怎么放行。

> 本程序是开源项目、没有购买代码签名证书，Windows 首次运行时会提示「未知发布者」。
> 这是所有未签名程序的固定待遇，不代表文件有问题。放行方法见 [Windows 安全提示](#windows-安全提示)。

## Windows 安全提示

### 为什么会被拦

Windows 有两个独立机制：

- **SmartScreen**：看「这个 exe 有没有数字签名 + 有没有足够的下载声誉」。未签名的新文件一律提示，跟内容无关
- **Defender 启发式**：看「像不像恶意软件」。PyInstaller 单文件版会把自己解压到临时目录再执行，UPX 压缩同样是被重点盯上的特征

三个现实因素叠加，就变成了「下载确认三次、运行再确认三次」：

1. 没有代码签名证书
2. 每个版本重新构建，哈希变了，之前积累的声誉清零
3. 下载量远达不到「被广泛使用」的阈值

v1.5 已经把第 2、3 点之外能做的都做了（关 UPX、补版本资源、加清单、换图标、提供文件夹版）。
**剩下那一两次提示只有签名证书能彻底消掉。**

### 怎么放行

| 场景 | 操作 |
|------|------|
| Edge 下载时提示「不常下载」 | 下载项右侧「…」→「保留」→ 确认「仍然保留」 |
| 双击时提示「Windows 已保护你的电脑」 | 「更多信息」→「仍要运行」 |
| 文件被 Defender 直接隔离 | 安全中心 → 病毒和威胁防护 → 保护历史记录 → 找到该文件 →「操作」→「允许在设备上保留」 |

### 一次性跳过（推荐）

下载完 zip 后**先别解压**：右键 zip →「属性」→ 最下方勾选「解除锁定」→ 确定，然后再解压。

这样解压出来的文件不带「来自 Internet」标记（Mark-of-the-Web），SmartScreen 不会再检查，
以后每次打开都不会提示。已经解压的，对单个 exe 做同样操作也有效。

### 想彻底解决

开源项目可以申请免费或低价的代码签名：

- [SignPath Foundation](https://signpath.org/)：面向开源项目的免费签名服务，需要项目有一定活跃度
- [Certum Open Source Code Signing](https://certum.store/)：约 €29/年，专供开源项目

拿到证书后在 CI 里加一步 `signtool sign`，SmartScreen 提示就会消失（EV 证书即时生效，
OV 证书仍需积累一段时间声誉）。

## 运行

需要 Python 3.8+：

```bash
pip install -r requirements.txt
python zip_recover.py
```

或直接使用 Release 页下载的 Windows 独立版（无需 Python）。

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

Windows 上执行 `build_exe.bat` 会依次构建两种产物并自检。

手动构建：

```bash
pip install -r requirements.txt

# 单文件版 → dist/onefile/zip_recover.exe
pyinstaller --noconfirm --clean --distpath dist/onefile --workpath build/onefile zip_recover.spec

# 免安装文件夹版 → dist/onedir/zip_recover/（Windows 用 set ZR_ONEDIR=1）
ZR_ONEDIR=1 pyinstaller --noconfirm --clean --distpath dist/onedir --workpath build/onedir zip_recover.spec
```

构建后建议跑一遍产物自检，它会把「图标没了 / 版本资源没写进去 / 又悄悄启用了 UPX /
tkdnd 漏打包」这类不会报错但会坑人的问题直接点出来：

```bash
python tools/verify_exe.py dist/onefile/zip_recover.exe --mode onefile
python tools/verify_exe.py dist/onedir/zip_recover/zip_recover.exe --mode onedir
```

推送 `v*` 标签时，GitHub Actions 会自动在 Windows 环境构建两种产物、自检、打包并创建 Release，
见 `.github/workflows/release.yml`。

## 文件说明

| 文件 | 说明 |
|------|------|
| `zip_recover.py` | 程序主源码（v1.5） |
| `make_samples.py` | 生成测试用 AES 加密样本 |
| `test_core.py` | 核心逻辑回归测试 |
| `tools/gui_smoke.py` | 界面冒烟测试（验证拖拽链路，开发用） |
| `tools/verify_exe.py` | 构建产物自检（版本资源 / 清单 / UPX / tkdnd） |
| `samples/` | 已知密码的测试样本与字典 |
| `wordlists/builtin_common.txt` | 内置离线常用密码字典 |
| `zip_recover.spec` | PyInstaller 打包配置（支持单文件 / 文件夹两种模式） |
| `app.manifest` | 应用清单，声明 asInvoker 与 DPI 感知 |
| `version_info.txt` | Windows 版本资源（产品名、版本、版权） |
| `assets/app.ico` | 程序与窗口图标 |
| `README-FIRST.txt` | 随发布包分发，说明被拦截时如何放行 |

## 测试

```bash
python test_core.py
```

覆盖 10 项用例：AES 字典攻击、ZipCrypto 字典攻击、ZipCrypto 暴力破解、字典未命中收敛、未加密包识别、批量分发完整性、拖拽路径解析、命令行参数解析、慢速路径判定、ZipCrypto 自动单线程。

界面拖拽链路另有冒烟测试（Linux 下用 `xvfb-run -a python tools/gui_smoke.py`，Windows 下直接 `python tools\gui_smoke.py`）：

```bash
python tools/gui_smoke.py
```

## 常见问题

**Q：提示「未找到匹配密码」怎么办？**
A：说明当前字典/字符集里没有正确密码。可以先扩大字典（Top 100000 / darkc0de），或确认密码长度范围是否覆盖。

**Q：AES 加密包破解很慢？**
A：AES 每个候选密码都要做一次 PBKDF2（1000 轮）密钥派生，速度天然比 ZipCrypto 慢一个数量级，属于正常现象。优先用字典而不是暴力破解。

**Q：为什么调线程数对 ZipCrypto 没用？**
A：ZipCrypto 的预筛是纯 Python 字节运算，全程持有 GIL，多开线程只会互相抢时间片，实测反而更慢，所以程序对 ZipCrypto 自动用单线程。AES 的 PBKDF2 在 C 层执行时会释放 GIL，多线程才有收益，线程数建议设为 CPU 核心数。

**Q：为什么有的包校验特别慢？**
A：如果压缩包里唯一的加密条目是「未压缩（STORE）」且体积很大，ZipCrypto 的 1/256 预筛误判没有压缩冗余可以排除，只能整包算 CRC。程序会在载入时提示这种情况，建议改用更精确的字典缩小候选范围。

**Q：把 ZIP 拖进窗口没反应？**
A：先确认拖的是 `.zip` 文件本身（不是快捷方式）。若仍无效，通常是这两种情况：① 程序以「管理员身份运行」，Windows 的 UIPI 机制会拦截来自普通权限资源管理器的拖拽——用普通权限启动本程序即可；② 源码运行时缺少 `tkinterdnd2`，执行 `pip install tkinterdnd2` 后重启。此时仍可用「浏览...」按钮选文件。

**Q：拖入多个文件会怎样？**
A：优先取其中第一个 `.zip` 作为目标包；如果拖入的是 `.txt`，会当作密码字典载入并自动切到「字典攻击」页。

**Q：Edge 下载提示风险、运行时提示「Windows 已保护你的电脑」？**
A：这是 SmartScreen 对**未签名可执行文件**的固定提示，与文件是否有害无关，所有个人开发的小工具都会遇到。
具体放行步骤见 [Windows 安全提示](#windows-安全提示)。想一次性避免，下载 zip 后先右键 → 属性 → 勾选「解除锁定」再解压。

**Q：杀毒软件真的报毒了？**
A：v1.5 起已关闭 UPX 压缩、补齐版本资源与清单，误报率比之前低很多。若仍被拦，请把文件提交到
[微软误报分析](https://www.microsoft.com/en-us/wdsi/filesubmission)（选「软件开发者」→ 说明这是开源工具），
一般 1–3 个工作日会解除误判。也可以直接用源码运行，完全绕过打包产物。

## 相关项目

- Android 版：[zip-password-recovery-android](https://github.com/ChenjunMC/zip-password-recovery-android)（Kotlin 原生重写）

## 许可证

仅供学习与合法密码恢复用途。
