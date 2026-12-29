import logging
import os
import re
import shutil
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional, TextIO

import yaml
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from fast_agent import FastAgent
from fast_agent.commands.command_catalog import (
    format_unknown_command_action,
    normalize_command_action,
)
from fast_agent.commands.command_discovery import (
    parse_commands_discovery_arguments,
    render_command_detail_markdown,
    render_commands_index_markdown,
    render_commands_json,
)
from fast_agent.commands.renderers.skills_markdown import render_skills_by_directory
from fast_agent.skills.command_support import skills_usage_lines
from fast_agent.skills.registry import SkillRegistry
from fast_agent.utils.slash_commands import parse_slash_command_line


# 在开发阶段拿到app.py路径，打包之后拿到binaries路径
def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


# 拿到系统用户目录，然后拼接上codesys-app，作为运行时目录
# 这里可以写入，同时不会被tauri监视。
def get_runtime_dir() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "codesys-app"
    return Path.home() / "AppData" / "Local" / "codesys-app"


BASE_DIR = get_base_dir()

# 拿到最初的配置文件，这个是在tauri监视的路径中的
BUNDLED_CONFIG_DIR = BASE_DIR / ".fast-agent"
BUNDLED_CONFIG_PATH = BUNDLED_CONFIG_DIR / "fast-agent.yaml"
# Skill 模板目录和运行时 Skill 目录
BUNDLED_SKILLS_DIR = BUNDLED_CONFIG_DIR / "skills"


# MCP配置文件和运行时会写入的文件，都写到用户目录下，不放在被tauri监视的路径中，避免反复重启。
RUNTIME_DIR = get_runtime_dir()
RUNTIME_CONFIG_DIR = RUNTIME_DIR / ".fast-agent"
RUNTIME_CONFIG_PATH = RUNTIME_CONFIG_DIR / "fast-agent.yaml"
RUNTIME_HOME_DIR = RUNTIME_DIR / "fast-agent-home"
WORKDIR_DIR = RUNTIME_DIR / "workdir"
LOG_PATH = RUNTIME_DIR / "backend.log"
LOG_FILE = open(LOG_PATH, "a", encoding="utf-8", errors="replace", buffering=1)
RUNTIME_SKILLS_DIR = RUNTIME_CONFIG_DIR / "skills"

ANSI_ESCAPE_RE = re.compile(
    r"\x1b(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))"
)
TERMINAL_LINE_RESET_RE = re.compile(r"\r|\x1b\[(?:[0-?]*[ -/]*)?(?:G|K)")
CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
LOG_LINE_START_RE = re.compile(r"^(?:\d{4}-\d{2}-\d{2} |INFO:|ERROR:|WARNING:|\u258e[\u25b6\u25c0])")

BUNDLED_SECRETS_PATH = BUNDLED_CONFIG_DIR / "fast-agent.secrets.yaml"
RUNTIME_SECRETS_PATH = RUNTIME_HOME_DIR / "fast-agent.secrets.yaml"

# 确保所有运行时目录存在
RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
RUNTIME_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
RUNTIME_HOME_DIR.mkdir(parents=True, exist_ok=True)
WORKDIR_DIR.mkdir(parents=True, exist_ok=True)


class TeeStream:
    def __init__(self, console_stream: TextIO, log_file: TextIO) -> None:
        self.console_stream = console_stream
        self.log_file = log_file
        self.log_line_buffer = ""

    def write(self, data: str) -> int:
        # 🟢 保护控制台写入，防止 console_stream 为 None 或报错导致文件写不进去
        if self.console_stream is not None:
            try:
                self.console_stream.write(data)
                self.console_stream.flush()
            except Exception:
                pass  # 控制台写不了就算了，不要中断程序
        
        # 🟢 无论控制台是否报错，必须往下执行，把日志写进文件
        self.write_log(data)
        self.log_file.flush()
        return len(data)  # 返回字符长度

    def flush(self) -> None:
        if self.console_stream is not None:
            try:
                self.console_stream.flush()
            except Exception:
                pass
                
        self.flush_log_line()
        self.log_file.flush()

    def isatty(self) -> bool:
        if self.console_stream is not None:
            try:
                return self.console_stream.isatty()
            except Exception:
                pass
        return False

    def write_log(self, data: str) -> None:
        for part in split_terminal_output(normalize_terminal_line_resets(data)):
            if part == "\n":
                self.flush_log_line(newline=True)
            elif part == "\r":
                if self.log_line_buffer.strip():
                    self.flush_log_line(newline=True)
            else:
                cleaned = clean_terminal_output(part)
                if not cleaned:
                    continue
                if self.log_line_buffer and LOG_LINE_START_RE.match(cleaned.lstrip()):
                    self.flush_log_line(newline=True)
                self.log_line_buffer += cleaned

    def flush_log_line(self, newline: bool = False) -> None:
        line = self.log_line_buffer.rstrip()
        if line:
            self.log_file.write(line)
            if newline:
                self.log_file.write("\n")
        self.log_line_buffer = ""

def split_terminal_output(data: str) -> list[str]:
    parts: list[str] = []
    current = ""
    for char in data:
        if char in {"\r", "\n"}:
            if current:
                parts.append(current)
                current = ""
            parts.append(char)
        else:
            current += char
    if current:
        parts.append(current)
    return parts


def normalize_terminal_line_resets(data: str) -> str:
    return TERMINAL_LINE_RESET_RE.sub("\r", data)


def clean_terminal_output(data: str) -> str:
    cleaned = ANSI_ESCAPE_RE.sub("", data)
    return CONTROL_CHARS_RE.sub("", cleaned)


def redirect_terminal_output_to_log() -> None:
    sys.stdout = TeeStream(sys.__stdout__, LOG_FILE)  # type: ignore[assignment]
    sys.stderr = TeeStream(sys.__stderr__, LOG_FILE)  # type: ignore[assignment]


redirect_terminal_output_to_log()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    stream=sys.stdout,
    force=True,
)
logger = logging.getLogger("codesys-backend")


def read_yaml_file(path: Path) -> dict:
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def write_yaml_file(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True)


def ensure_skills() -> None:
    """
    将打包目录中的 Skill 同步到用户运行时目录。

    打包后的只读资源位于：
        <backend>/.fast-agent/skills

    应用实际读取：
        %LOCALAPPDATA%/codesys-app/.fast-agent/skills
    """
    RUNTIME_SKILLS_DIR.mkdir(parents=True, exist_ok=True)

    if not BUNDLED_SKILLS_DIR.exists():
        logger.warning("打包 Skill 目录不存在: %s", BUNDLED_SKILLS_DIR)
        return

    shutil.copytree(
        BUNDLED_SKILLS_DIR,
        RUNTIME_SKILLS_DIR,
        dirs_exist_ok=True,
    )
    logger.info("Skill 已同步到运行时目录: %s", RUNTIME_SKILLS_DIR)


"""
检查用户目录下fast-agent.yaml和fast-agent-home中的fast-agent.secrets.yaml是否存在
若不存在则创建   fast-agent.yaml从打包目录复制,fast-agent.secrets.yaml创建空文件

检查fast-agent.yaml中的codesys、autoplc的配置是否与当前环境一致,若不一致则更新

"""
def ensure_mcp_config() -> None:
    """
    确保配置文件存在且 MCP 路径正确。
    1. 如果运行时配置不存在，从模板复制一份。
    2. 如果已存在，检查 command 和 workdir 是否与当前环境一致，若不一致才更新。
    """
    # ---- 第1步：如果运行时配置不存在，从模板复制 ----
    if not RUNTIME_CONFIG_PATH.exists():
        if BUNDLED_CONFIG_PATH.exists():
            shutil.copy2(BUNDLED_CONFIG_PATH, RUNTIME_CONFIG_PATH)
            logger.info(f"已从模板初始化运行时配置: {RUNTIME_CONFIG_PATH}")
        else:
            logger.warning("模板配置文件不存在，请确保 .fast-agent/fast-agent.yaml 已打包")
            return

    if not RUNTIME_SECRETS_PATH.exists():
        RUNTIME_SECRETS_PATH.parent.mkdir(parents=True, exist_ok=True)
        write_yaml_file(RUNTIME_SECRETS_PATH, {"generic": {}})
        logger.info("已初始化空运行时 secrets: %s", RUNTIME_SECRETS_PATH)


    # ---- 第2步：读取运行时配置 ----
    with open(RUNTIME_CONFIG_PATH, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f) or {}

    # 确保嵌套结构存在
    # dict.setdefault 方法可以确保字典中存在一个键，如果不存在则创建一个空键。
    config.setdefault("mcp", {}) 
    config["mcp"].setdefault("servers", {})
    config["mcp"]["servers"].setdefault("codesys", {})
    autoplc = config["mcp"]["servers"].setdefault("autoplc", {})
    if getattr(sys, "frozen", False):
        autoplc_command = str(BASE_DIR / "autoplc-mcp" / "autoplc-mcp.exe")
        autoplc_args = []
    else:
        autoplc_command = str(BASE_DIR/"dist"/"autoplc-mcp"/"autoplc-mcp.exe")
        autoplc_args = []

    # 构造期望的路径
    mcp_exe_path = BASE_DIR / "mcptoolkit-for-codesys" / "mcptoolkit-for-codesys.exe"
    expected_command = str(mcp_exe_path)
    expected_workdir = str(WORKDIR_DIR)

    # 获取当前值
    current_command = config["mcp"]["servers"]["codesys"].get("command")
    current_env = config["mcp"]["servers"]["codesys"].get("env", {})
    current_workdir = current_env.get("MCPTOOLKIT_WORKDIR")

    # 检查是否需要更新
    need_update = False
    if current_command != expected_command:
        need_update = True
        logger.info("command 需要更新: %s -> %s", current_command, expected_command)
    if current_workdir != expected_workdir:
        need_update = True
        logger.info("workdir 需要更新: %s -> %s", current_workdir, expected_workdir)
    autoplc_env = autoplc.get("env", {}) if isinstance(autoplc.get("env"), dict) else {}
    if getattr(sys, "frozen", False):
        expected_autoplc_config_path = str(RUNTIME_CONFIG_PATH)
        expected_autoplc_secrets_path = str(RUNTIME_SECRETS_PATH)
    else:
        expected_autoplc_config_path = str(BUNDLED_CONFIG_PATH)
        expected_autoplc_secrets_path = str(BUNDLED_SECRETS_PATH)
    if (
        autoplc.get("command") != autoplc_command
        or autoplc.get("args") != autoplc_args
        or autoplc_env.get("AUTOPLC_CONFIG_PATH") != expected_autoplc_config_path
        or autoplc_env.get("AUTOPLC_SECRETS_PATH") != expected_autoplc_secrets_path
    ):
        need_update = True

    # ---- 第3步：仅当需要时才写入 ----
    if not need_update:
        logger.info("MCP 配置已是最新，无需更新")
        return

    # 更新配置
    config["mcp"]["servers"]["codesys"]["command"] = expected_command
    if "env" not in config["mcp"]["servers"]["codesys"]:
        config["mcp"]["servers"]["codesys"]["env"] = {}
    config["mcp"]["servers"]["codesys"]["env"]["MCPTOOLKIT_WORKDIR"] = expected_workdir
    autoplc["command"] = autoplc_command
    autoplc["args"] = autoplc_args
    autoplc["env"] = {
        **autoplc_env,
        "AUTOPLC_CONFIG_PATH": expected_autoplc_config_path,
        "AUTOPLC_SECRETS_PATH": expected_autoplc_secrets_path,
    }
    autoplc.pop("cwd", None)

    # 删除可能残留的 cwd
    if "cwd" in config["mcp"]["servers"]["codesys"]:
        del config["mcp"]["servers"]["codesys"]["cwd"]

    # 写回文件
    with open(RUNTIME_CONFIG_PATH, "w", encoding="utf-8") as f:
        yaml.dump(config, f, default_flow_style=False, allow_unicode=True)

    logger.info("MCP 配置已更新: command=%s", expected_command)


# ---- 以下为 FastAPI 相关代码 ----
class ChatRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    response: str


class CommandRequest(BaseModel):
    command: str


class StatusResponse(BaseModel):
    backend: str
    mcp_ready: bool
    active_servers: List[str]
    error: Optional[str] = None


class SettingsResponse(BaseModel):
    api_key: str
    base_url: str
    model_name: str


class SettingsUpdateRequest(BaseModel):
    api_key: str
    base_url: str
    model_name: str

class ConfigStatusResponse(BaseModel):
    configured: bool


def is_llm_configured() -> bool:
    config = read_yaml_file(RUNTIME_CONFIG_PATH)
    secrets = read_yaml_file(RUNTIME_SECRETS_PATH)

    generic_config = config.get("generic", {})
    generic_secrets = secrets.get("generic", {})

    if not isinstance(generic_config, dict) or not isinstance(generic_secrets, dict):
        return False

    default_model = str(config.get("default_model", "")).strip()
    base_url = str(generic_config.get("base_url", "")).strip()
    api_key = str(generic_secrets.get("api_key", "")).strip()

    return bool(default_model and base_url and api_key)


def _model_name_from_default_model(default_model: str | None) -> str:
    if not default_model:
        return ""
    prefix = "generic."
    if default_model.startswith(prefix):
        return default_model[len(prefix) :]
    return default_model


def _default_model_from_model_name(model_name: str) -> str:
    model_name = model_name.strip()
    if not model_name:
        return ""
    return f"generic.{model_name}"


def _commands_response(arguments: str) -> str:
    request = parse_commands_discovery_arguments(arguments)

    if request.as_json:
        return render_commands_json(
            command_name=request.command_name,
            action_name=request.action_name,
        )

    if request.command_name is None:
        return render_commands_index_markdown()

    detail = render_command_detail_markdown(request.command_name, request.action_name)
    if detail is not None:
        return detail

    return (
        "# commands\n\n"
        f"Unknown command: `/{request.command_name}`\n\n"
        "Use `/commands` to see all available commands."
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("[*] 正在初始化 FastAgent 引擎...")

    # 确保配置文件存在且正确
    ensure_mcp_config()
    ensure_skills()

    if not is_llm_configured():
        logger.warning("LLM 配置不完整，跳过 FastAgent 初始化")
        app.state.agents = None
        app.state.backend_error = "LLM 配置不完整，请先填写 API Key、Base URL 和模型名称。"
        yield
        return

    # ---- 合并 secrets 到 config ----
    config = read_yaml_file(RUNTIME_CONFIG_PATH)
    secrets = read_yaml_file(RUNTIME_SECRETS_PATH)

    # 如果 secrets 中有 api_key，合并到 config 中
    if secrets.get("generic", {}).get("api_key"):
        config.setdefault("generic", {})
        config["generic"]["api_key"] = secrets["generic"]["api_key"]
        # 写回 config 文件，让 FastAgent 能读取到
        write_yaml_file(RUNTIME_CONFIG_PATH, config)
        logger.info("已从 secrets 合并 api_key 到 config")
    # ---- 合并结束 ----

    # 创建 FastAgent 实例，使用运行时配置文件
    fast = FastAgent(
        "codesys-assistant-api",
        config_path=str(RUNTIME_CONFIG_PATH),
        home=str(RUNTIME_HOME_DIR),
        skills_directory=str(RUNTIME_SKILLS_DIR),
        parse_cli_args=False,
    )

    @fast.agent(
        name="codesys_helper",
        instruction=(
            "你是一个 CODESYS 自动化专家助手，必须使用中文。"
            "所有 PLC、CODESYS 和 Structured Text 任务必须严格遵循以下流程："
            "第一步，检查用户需求是否完整。"
            "如果缺少实现所需的关键信息，必须先提出澄清问题，并立即停止本轮处理。"
            "需求不完整时，禁止调用 AutoPLC 工具，禁止检索相似案例，禁止推荐 API，禁止生成完整代码。"
            "第二步，需求完整后，先规范化原始需求，保留用户意图并整理任务、输入、输出和 POU 类型。"
            "第三步，先调用 AutoPLC 检索相似案例，再结合原始需求和相似案例生成逻辑规划；"
            "逻辑规划需明确输入、输出、状态、启动停止条件、故障保护、复位逻辑和反馈处理。"
            "逻辑规划完成后，不要等待用户确认，也不要询问用户是否认可规划，必须自动继续后续流程。"
            "第四步，按照以下顺序自动执行：推荐 ST API、生成完整 ST 代码。"
            "如果用户要求验证代码，或提供了现有 CODESYS 项目上下文，则继续执行写入、编译和诊断修复流程。"
            "没有项目上下文时，可以生成示例代码，但必须明确说明代码尚未经过 CODESYS 编译验证。"
            "只有在创建 POU、写入文件、修改现有项目或执行其他项目变更操作之前，才需要用户明确确认。"
            "不得跳过需求澄清、逻辑规划、相似案例检索和 API 推荐。"
        ),
        servers=["codesys", "autoplc"],
        default=True,
    )
    async def agent_definition():
        pass

    try:
        async with fast.run() as agents:
            app.state.agents = agents
            logger.info("[+] 引擎已就绪，等待连接。")
            yield
    except Exception as e:
        logger.error("[!] 引擎初始化失败: %s", e, exc_info=True)
        app.state.agents = None
        app.state.backend_error = str(e)
        yield

    logger.info("[*] 正在关闭引擎...")


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    return {"message": "后端 API 运行中，前端请访问 http://localhost:1420"}


@app.get("/api/config-status", response_model=ConfigStatusResponse)
async def config_status():
    ensure_mcp_config()
    return ConfigStatusResponse(configured=is_llm_configured())


@app.get("/api/status", response_model=StatusResponse)
async def get_status():
    if not hasattr(app.state, "agents") or app.state.agents is None:
        error_msg = getattr(app.state, "backend_error", "未知错误")
        logger.error("状态检测失败: %s", error_msg)
        return StatusResponse(
            backend="error",
            mcp_ready=False,
            active_servers=[],
            error=error_msg,
        )

    try:
        servers = await app.state.agents.list_attached_mcp_servers("codesys_helper")
        return StatusResponse(
            backend="online",
            mcp_ready="codesys" in servers,
            active_servers=servers,
        )
    except Exception as e:
        logger.error("状态检查异常: %s", e, exc_info=True)
        return StatusResponse(
            backend="online",
            mcp_ready=False,
            active_servers=[],
            error=str(e),
        )


def _local_skill_response(arguments: str) -> str:
    """
    处理本地 Skill 命令。

    支持：
        /skills
        /skills list
        /skills help
    """
    parts = arguments.split(maxsplit=1)
    action = parts[0] if parts else ""
    action_argument = parts[1] if len(parts) > 1 else ""

    canonical_action = normalize_command_action(
        "skills",
        action or None,
    )

    if canonical_action == "help":
        return "\n".join(skills_usage_lines())

    if canonical_action == "list":
        registry = SkillRegistry(
            base_dir=BASE_DIR,
            directories=[RUNTIME_SKILLS_DIR],
        )
        manifests = registry.load_manifests()

        return render_skills_by_directory(
            {RUNTIME_SKILLS_DIR: manifests},
            heading="skills",
            cwd=BASE_DIR,
        )

    if action_argument:
        return format_unknown_command_action("skills", action)

    return format_unknown_command_action("skills", action or "unknown")


async def _handle_command(command_line: str) -> str:
    parsed = parse_slash_command_line(command_line)

    if parsed is None:
        raise ValueError("命令必须以 / 开头")

    command_name, arguments = parsed
    command_name = command_name.strip().lower()

    if not command_name:
        return render_commands_index_markdown()

    if command_name == "commands":
        return _commands_response(arguments)

    if command_name == "skills":
        return _local_skill_response(arguments)

    return (
        "# command\n\n"
        f"Unknown command: `/{command_name}`\n\n"
        "Use `/commands` to see all available commands."
    )


@app.post("/api/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    if not hasattr(app.state, "agents") or app.state.agents is None:
        raise HTTPException(status_code=503, detail="系统正在启动中，请稍候...")

    try:
        result = await app.state.agents.send(req.message)
        return ChatResponse(response=str(result))
    except Exception as e:
        logger.error("聊天请求出错: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/command", response_model=ChatResponse)
async def command(req: CommandRequest):
    if not hasattr(app.state, "agents") or app.state.agents is None:
        raise HTTPException(
            status_code=503,
            detail="系统正在启动中，请稍候...",
        )

    try:
        response = await _handle_command(req.command)
        return ChatResponse(response=response)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("命令请求出错: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/settings", response_model=SettingsResponse)
async def get_settings():
    config = read_yaml_file(RUNTIME_CONFIG_PATH)
    secrets = read_yaml_file(RUNTIME_SECRETS_PATH)

    generic_config = config.get("generic", {}) if isinstance(config.get("generic"), dict) else {}
    generic_secrets = secrets.get("generic", {}) if isinstance(secrets.get("generic"), dict) else {}

    return SettingsResponse(
        api_key=str(generic_secrets.get("api_key", "")),
        base_url=str(generic_config.get("base_url", "")),
        model_name=_model_name_from_default_model(str(config.get("default_model", ""))),
    )


@app.post("/api/settings", response_model=SettingsResponse)
async def save_settings(req: SettingsUpdateRequest):
    config = read_yaml_file(RUNTIME_CONFIG_PATH)
    secrets = read_yaml_file(RUNTIME_SECRETS_PATH)

    config.setdefault("generic", {})
    if not isinstance(config["generic"], dict):
        config["generic"] = {}

    secrets.setdefault("generic", {})
    if not isinstance(secrets["generic"], dict):
        secrets["generic"] = {}

    # 写入 base_url 和 model_name
    config["generic"]["base_url"] = req.base_url.strip()
    config["default_model"] = _default_model_from_model_name(req.model_name)

    # ⬇️ 关键：同时将 api_key 写入 config（FastAgent 读取的文件）
    api_key = req.api_key.strip()
    if api_key:
        config["generic"]["api_key"] = api_key
    else:
        config["generic"].pop("api_key", None)  # 如果清空了就删除

    # 同时保存到 secrets（用于前端显示）
    if api_key:
        secrets["generic"]["api_key"] = api_key
    else:
        secrets["generic"].pop("api_key", None)

    write_yaml_file(RUNTIME_CONFIG_PATH, config)
    write_yaml_file(RUNTIME_SECRETS_PATH, secrets)

    logger.info("settings 已更新")
    return SettingsResponse(
        api_key=str(secrets["generic"].get("api_key", "")),
        base_url=str(config["generic"].get("base_url", "")),
        model_name=_model_name_from_default_model(str(config.get("default_model", ""))),
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["--autoplc-mcp"]:
        from autoplc_mcp.server import main

        main()
        sys.exit(0)

    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
