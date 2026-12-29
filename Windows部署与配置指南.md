# PLC 结构化文本智能编程助手部署与配置指南

本项目基于 Fast-Agent、AutoPLC MCP 和 CODESYS MCP 构建，提供 PLC 结构化文本（ST）代码生成、案例检索、API 知识库检索及 CODESYS 工程操作等功能。

本文介绍如何在新的 Windows 电脑上完成项目部署，无需重新编译或打包 MCP 服务器。

## 1. 环境要求

| 软件 | 要求 |
| --- | --- |
| 操作系统 | Windows 10/11 x64 |
| Python | 推荐 Python 3.12 |
| uv | Python 依赖管理工具 |
| CODESYS | 使用工程操作及编译功能时需要安装 |
| 大模型 API | 支持 OpenAI 兼容接口的模型服务 |

## 2. 下载项目

下载以下两个压缩包：

- [项目源码 v0.1.0](https://github.com/CH1806/CodesysAgentTest/archive/refs/tags/v0.1.0.zip)
- [MCP 服务器及本地模型](https://github.com/CH1806/CodesysAgentTest/releases/download/v0.1.0/MCP-Servers.zip)

首先解压项目源码，然后解压 MCP-Servers.zip，进入其中的 MCP-Servers 文件夹。

将里面的 dist 和 mcptoolkit-for-codesys 两个文件夹复制到项目根目录，与 app.py 保持同级。

最终目录结构如下：

```text
CodesysAgentTest/
├── .fast-agent/
├── autoplc_mcp/
├── codesys-app/
├── dist/
│   └── autoplc-mcp/
│       ├── autoplc-mcp.exe
│       └── _internal/
├── mcptoolkit-for-codesys/
│   ├── mcptoolkit-for-codesys.exe
│   └── _internal/
├── src/
├── app.py
├── pyproject.toml
└── uv.lock
```

注意：必须保留两个 MCP 服务器的完整 _internal 文件夹，不需要额外下载向量模型。

## 3. 安装运行环境

打开 PowerShell，安装 uv：

```powershell
winget install --id astral-sh.uv -e
```

重新打开终端，检查并安装 Python：

```powershell
uv --version
uv python install 3.12
```

## 4. 安装项目依赖

在包含 app.py 的项目根目录打开 PowerShell，执行：

```powershell
uv sync --locked --python 3.12
```

uv 将自动创建虚拟环境并安装项目依赖。首次安装需要联网，请耐心等待。

## 5. 启动项目

### 5.1 启动后端

在项目根目录执行：

```powershell
uv run python app.py
```

后端服务地址：http://127.0.0.1:8000

保持该终端运行。

### 5.2 启动前端

在项目根目录打开第二个终端，执行：

```powershell
uv run python -m http.server 1420 --bind 127.0.0.1 --directory codesys-app/src
```

浏览器访问：http://127.0.0.1:1420

## 6. 配置大模型

首次运行时，打开前端设置页面，填写：

- API Key：模型服务商提供的密钥。
- Base URL：模型服务商提供的 API 地址。
- Model Name：实际使用的模型名称。

配置保存后，返回后端终端，按 Ctrl+C 停止服务，再执行：

```powershell
uv run python app.py
```

刷新浏览器页面。

运行时配置位于 %LOCALAPPDATA%\codesys-app 目录，请勿公开其中的个人密钥和配置文件。

## 7. 验证服务

浏览器访问：

http://127.0.0.1:8000/api/status

检查 backend 是否为 online，以及 active_servers 中是否包含 codesys 和 autoplc。

可以输入以下测试需求：

> 请检索相关 PLC 案例，并使用 ST 语言编写一个电机延时启动程序，要求启动按钮按下 5 秒后电机启动。

确认模型对话、案例检索和代码生成功能正常。

涉及 CODESYS 工程修改及编译时，建议先使用测试工程验证。

## 8. 日常启动

完成首次安装后，无需重复安装依赖。

每次使用时，在项目根目录分别打开两个终端。

终端一：

```powershell
uv run python app.py
```

终端二：

```powershell
uv run python -m http.server 1420 --bind 127.0.0.1 --directory codesys-app/src
```

打开浏览器访问 http://127.0.0.1:1420 即可。

## 9. 常见问题

| 问题 | 解决方法 |
| --- | --- |
| 无法识别 uv | 检查 uv 是否安装并重新打开终端 |
| MCP 服务启动失败 | 检查两个 EXE 和配套目录的位置 |
| 本地模型加载失败 | 检查 AutoPLC 的 _internal 目录是否完整 |
| 大模型无法连接 | 检查 API Key、Base URL 和模型名称 |
| CODESYS 操作失败 | 检查 CODESYS 安装及工程配置 |
| 端口被占用 | 关闭占用 8000 或 1420 端口的程序 |
| 8000 端口只显示 JSON | 这是后端接口，请访问 1420 端口 |
