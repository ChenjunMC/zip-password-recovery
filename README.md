# 压缩包密码恢复工具

by ChenjunMC and workbuddy

一个带图形界面的 ZIP 密码恢复工具，支持字典攻击与多线程暴力破解。

> ⚠️ **合法使用声明**：本工具仅用于恢复您本人拥有、或已获得明确合法授权的压缩包密码。
> 未经授权破解他人文件可能违反法律，使用者需自行承担全部责任。

## 功能

- 支持 ZIP 传统加密（ZipCrypto）与 AES 加密（需 `pyzipper`）
- 字典攻击：加载本地字典，或从内置「在线公开字典库」一键下载 SecLists 公开字典
- 暴力破解：自定义字符集（数字/小写/大写/符号/自定义）与长度范围
- 多线程加速（1–32 线程），实时显示进度、速度与用时
- 内置离线常用密码字典，断网也能用
- Windows 高分屏 DPI 感知，界面清晰不模糊

## 运行

需要 Python 3.8+：

```bash
pip install pyzipper
python zip_recover.py
```

或直接运行 `dist/压缩包密码恢复工具.exe`（Windows 独立可执行文件，无需 Python）。

## 文件说明

| 文件 | 说明 |
| --- | --- |
| `zip_recover.py` | 程序主源码 |
| `make_samples.py` | 生成测试用加密样本 |
| `test_core.py` | 核心逻辑单元测试 |
| `samples/` | 已知密码的测试样本与字典 |
| `wordlists/builtin_common.txt` | 内置离线常用密码字典 |

## 测试

```bash
python test_core.py
```

## 许可证

仅供学习与合法密码恢复用途。
