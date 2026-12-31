# 构建和本地测试

源码运行只需要 Windows x64、Python 3.13 和 [依赖列表](../app/requirements.txt)。以下命令均在仓库根目录的 PowerShell 里执行。

## 测试

```powershell
py -3.13 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r app\requirements.txt
& $py -I -B -X utf8 tests\check.py
& $py -I -B -X utf8 tests\ui.py
```

测试使用临时目录、模拟账户和本机回环 HTTPS 服务。它们会检查对话确认、表单确认、预算冻结、提交去重、过期、撤销、远端日志同步和访问密码。无需填写真实 API Key。界面测试使用 Qt 的 offscreen 平台。

## Windows 便携包

1. 从 [v3.1.0](https://github.com/Hhw03/LabAPI/releases/tag/v3.1.0) 下载 Windows 压缩包，核对 SHA-256 后解压。取其中的 `runtime` 目录放到仓库根目录。只运行源码和上面的测试时不需要这一步。
2. 使用 .NET Framework 4.x 的 C# 编译器构建启动器。运行启动器测试后再打包。

```powershell
$py = ".\runtime\python.exe"
& $py -I -B -X utf8 tests\build_icon.py
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /platform:x64 /win32icon:LabAPI.ico /out:LabAPI.exe Launcher.cs
& $py -I -B -X utf8 tests\launcher.py
& $py -I -B -X utf8 package.py
```

输出目录为 `dist`。打包脚本只包含明确列出的文件，按 [SHA-256 清单](../packaging/runtime-sha256.json) 核对运行时。运行时来自 CPython 嵌入包和裁剪后的依赖，版本与上游文件摘要见 [packages.tsv](../packaging/packages.tsv)。校验清单仅用于官方便携包，用户可以在解压后独立更换兼容的 Qt 动态库。启动器不会在启动时校验或阻止替换。

## 重新生成文档演示

在上述虚拟环境中安装 Pillow，依次运行 `tests/preview.py` 和 `tests/animate.py`。前者只用临时账户和生成的调用记录渲染界面，后者将实际窗口帧合成为动图。
