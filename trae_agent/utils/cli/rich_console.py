# Copyright (c) 2025 ByteDance Ltd. and/or its affiliates
# SPDX-License-Identifier: MIT

"""Rich CLI Console implementation using Textual TUI."""

import asyncio
import os
from typing import override

from rich.panel import Panel
from rich.table import Table
from rich.columns import Columns
from rich.box import ROUNDED
from rich.text import Text
from textual import on
from textual.app import App, ComposeResult
from textual.containers import Container
from textual.reactive import reactive
from textual.suggester import SuggestFromList
from textual.widgets import Footer, Header, Input, RichLog, Static

from trae_agent.agent.agent_basics import AgentExecution, AgentStep, AgentStepState
from trae_agent.utils.cli.cli_console import (
    AGENT_STATE_INFO,
    CLIConsole,
    ConsoleMode,
    ConsoleStep,
    generate_agent_step_table,
)
from trae_agent.utils.config import LakeviewConfig


class TokenDisplay(Static):
    """Bottom status bar: tokens + model/provider + project + must_patch."""

    total_tokens: reactive[int] = reactive(0)
    input_tokens: reactive[int] = reactive(0)
    output_tokens: reactive[int] = reactive(0)
    provider: reactive[str] = reactive("")
    model: reactive[str] = reactive("")
    project: reactive[str] = reactive("")
    must_patch: reactive[bool] = reactive(False)

    @override
    def render(self) -> Text:
        """Render the token display."""
        meta = []
        if self.provider:
            meta.append(f"{self.provider}:{self.model}" if self.model else self.provider)
        if self.project:
            meta.append(self.project)
        meta.append(f"must_patch={self.must_patch}")

        token_str = (
            f"Tokens {self.total_tokens:,} (in {self.input_tokens:,} / out {self.output_tokens:,})"
            if self.total_tokens > 0
            else "Tokens 0"
        )
        return Text(" | ".join([" ".join(meta), token_str]), style="bold blue")

    def update_tokens(self, agent_execution: AgentExecution):
        """Update token counts from agent execution."""
        if agent_execution and agent_execution.total_tokens:
            self.input_tokens = agent_execution.total_tokens.input_tokens
            self.output_tokens = agent_execution.total_tokens.output_tokens
            self.total_tokens = self.input_tokens + self.output_tokens

    def update_status_info(
        self, *, provider: str | None = None, model: str | None = None, project: str | None = None, must_patch: bool | None = None
    ) -> None:
        if provider is not None:
            self.provider = provider
        if model is not None:
            self.model = model
        if project is not None:
            self.project = project
        if must_patch is not None:
            self.must_patch = must_patch


class Sidebar(Static):
    """Right-side info panel similar to gemini-cli summary pane."""

    provider: reactive[str] = reactive("")
    model: reactive[str] = reactive("")
    project: reactive[str] = reactive("")
    must_patch: reactive[bool] = reactive(False)

    def compose(self) -> ComposeResult:  # type: ignore[override]
        yield Static("Sidebar", id="sidebar_title")
        with Container(id="sidebar_body"):
            yield Static(id="sb_model", classes="sidebar_kv")
            yield Static(id="sb_project", classes="sidebar_kv")
            yield Static(id="sb_hint", classes="sidebar_kv")

    def on_mount(self) -> None:
        self.update_info()

    def update_info(
        self,
        *,
        provider: str | None = None,
        model: str | None = None,
        project: str | None = None,
        must_patch: bool | None = None,
    ) -> None:
        if provider is not None:
            self.provider = provider
        if model is not None:
            self.model = model
        if project is not None:
            self.project = project
        if must_patch is not None:
            self.must_patch = must_patch
        try:
            self.query_one("#sb_model", Static).update(
                Panel(
                    f"Provider: [bold]{self.provider}[/]\nModel: [bold]{self.model}[/]\nMust_patch: [bold]{self.must_patch}[/]",
                    title="Model",
                    border_style="magenta",
                )
            )
            self.query_one("#sb_project", Static).update(
                Panel(f"{self.project}", title="Project", border_style="blue")
            )
            self.query_one("#sb_hint", Static).update(
                "[dim]F2 toggle sidebar | 'wd <abs_path>' to set dir | 'mustpatch on|off' to toggle[/dim]"
            )
        except Exception:
            pass


class RichConsoleApp(App[None]):
    """Textual app for the rich console."""

    CSS_PATH = "rich_console.tcss"

    BINDINGS = [
        ("ctrl+c", "quit", "Quit"),
        ("ctrl+q", "quit", "Quit"),
        ("up", "scroll_line_up", "▲"),
        ("down", "scroll_line_down", "▼"),
        ("pageup", "scroll_page_up", "PgUp"),
        ("pagedown", "scroll_page_down", "PgDn"),
        ("home", "scroll_home", "Home"),
        ("end", "scroll_end", "End"),
        ("f2", "toggle_sidebar", "Sidebar"),
        ("m", "toggle_must_patch", "MustPatch"),
    ]

    def __init__(self, console_impl: "RichCLIConsole"):
        super().__init__()
        self.console_impl: "RichCLIConsole" = console_impl
        self.execution_log: RichLog | None = None
        self.task_input: Input | None = None
        self.task_display: Static | None = None
        self.token_display: TokenDisplay | None = None
        self.current_task: str | None = None
        self.is_running_task: bool = False
        self.sidebar: Sidebar | None = None

        # 交互命令提示（简单命令模式，易于在 Windows 终端使用）
        # 新增：wd <绝对路径> 设置工作目录；mustpatch on/off 切换强制生成补丁
        self.options: list[str] = [
            "help",
            "exit",
            "status",
            "clear",
            "wd",
            "mustpatch",
        ]

        # 工作目录与 must_patch 运行时配置
        self.project_path: str | None = None
        self.must_patch: bool = False

    @override
    def compose(self) -> ComposeResult:
        """Compose the UI layout."""
        yield Header(show_clock=True)

        # Top container for agent execution
        with Container(id="execution_container"):
            yield RichLog(id="execution_log", wrap=True, markup=True)

        # Bottom container for input/task display
        with Container(id="input_container"):
            if self.console_impl.mode == ConsoleMode.INTERACTIVE:
                yield Input(
                    placeholder="Enter your task...",
                    id="task_input",
                    suggester=SuggestFromList(self.options, case_sensitive=True),
                )
                yield Static("", id="task_display", classes="task_display")
            else:
                yield Static("", id="task_display", classes="task_display")

        # Footer container for token usage
        with Container(id="footer_container"):
            yield TokenDisplay(id="token_display")

        # Sidebar (dock right via CSS)
        with Container(id="sidebar_container"):
            yield Sidebar(id="sidebar")

        yield Footer()

    def on_mount(self) -> None:
        """Called when the app is mounted."""
        self.title = "Trae Agent CLI"

        self.execution_log = self.query_one("#execution_log", RichLog)
        self.token_display = self.query_one("#token_display", TokenDisplay)
        self.task_display = self.query_one("#task_display", Static)
        self.sidebar = self.query_one("#sidebar", Sidebar)

        if self.console_impl.mode == ConsoleMode.INTERACTIVE:
            self.task_input = self.query_one("#task_input", Input)
            _ = self.task_input.focus()

        # 初始化状态栏模型与工作目录信息
        try:
            if self.console_impl and self.console_impl.trae_agent_config and self.token_display:
                model_cfg = self.console_impl.trae_agent_config.model
                provider = model_cfg.model_provider.provider
                model = model_cfg.model
                project = os.getcwd()
                must_patch = self.console_impl.app.must_patch if hasattr(self, "app") else False
                self.token_display.update_status_info(provider=provider, model=model, project=project, must_patch=must_patch)
                if self.sidebar:
                    self.sidebar.update_info(provider=provider, model=model, project=project, must_patch=must_patch)
        except Exception:
            pass

        # Show initial task in RUN mode
        if self.console_impl.mode == ConsoleMode.RUN and self.console_impl.initial_task:
            self.task_display.update(
                Panel(self.console_impl.initial_task, title="Task", border_style="blue")
            )

        # 初始状态提示
        if self.execution_log:
            # 简易 ASCII Banner（避免依赖额外字体/库）
            # 注意：Rich Markup 中，如果开启了组合样式（如 "bold #8be9fd"），需要用 [/]
            # 作为通用闭合标签，不能用 [/bold]。否则会抛出 MarkupError。
            self.execution_log.write(
                "[bold #8be9fd]>[/] [#bd93f9]TRAE[/] [#ff79c6]AGENT[/]"
            )
            self.execution_log.write(
                Panel(
                    "使用命令：\n"
                    "• status - 查看当前模型/目录/must_patch\n"
                    "• wd <绝对路径> - 设置工作目录\n"
                    "• mustpatch on|off - 切换是否强制输出补丁\n"
                    "• clear - 清屏；help - 帮助；exit/quit - 退出",
                    title="Tips",
                    border_style="yellow",
                )
            )

    # --- Scroll actions for RichLog ---
    def action_scroll_line_up(self) -> None:
        if self.execution_log:
            self.execution_log.scroll_up(1)
            try:
                self.execution_log.auto_scroll = False  # type: ignore[attr-defined]
            except Exception:
                pass

    def action_scroll_line_down(self) -> None:
        if self.execution_log:
            self.execution_log.scroll_down(1)

    def action_scroll_page_up(self) -> None:
        if self.execution_log:
            self.execution_log.scroll_up(10)

    def action_scroll_page_down(self) -> None:
        if self.execution_log:
            self.execution_log.scroll_down(10)

    def action_scroll_home(self) -> None:
        if self.execution_log:
            self.execution_log.scroll_home()
            try:
                self.execution_log.auto_scroll = False  # type: ignore[attr-defined]
            except Exception:
                pass

    def action_scroll_end(self) -> None:
        if self.execution_log:
            self.execution_log.scroll_end(animate=False)
            try:
                self.execution_log.auto_scroll = True  # type: ignore[attr-defined]
            except Exception:
                pass

    def action_toggle_sidebar(self) -> None:
        if self.sidebar:
            self.sidebar.display = not self.sidebar.display

    def action_toggle_must_patch(self) -> None:
        self.must_patch = not self.must_patch
        if self.token_display:
            self.token_display.update_status_info(must_patch=self.must_patch)
        if self.sidebar:
            self.sidebar.update_info(must_patch=self.must_patch)

    @on(Input.Submitted, "#task_input")
    def handle_task_input(self, event: Input.Submitted) -> None:
        """Handle task input submission in interactive mode."""
        if self.is_running_task:
            return

        task = event.value.strip()
        if not task:
            return

        # 解析命令
        lowered = task.strip().lower()
        if lowered in ["exit", "quit"]:
            self._exit_handler()
            return
        if lowered == "help":
            self._help_handler(event)
            return
        if lowered == "clear":
            self._clear_handler(event)
            return
        if lowered == "status":
            self._status_handler(event)
            return
        if lowered.startswith("expand "):
            try:
                num = int(lowered.split()[1])
                # type: ignore[attr-defined]
                self.console_impl._toggle_step_expand(num, True)
            except Exception:
                pass
            event.input.value = ""
            return
        if lowered.startswith("collapse "):
            try:
                num = int(lowered.split()[1])
                self.console_impl._toggle_step_expand(num, False)  # type: ignore[attr-defined]
            except Exception:
                pass
            event.input.value = ""
            return
        if lowered.startswith("toggle "):
            try:
                num = int(lowered.split()[1])
                self.console_impl._toggle_step_expand(num, None)  # type: ignore[attr-defined]
            except Exception:
                pass
            event.input.value = ""
            return
        if lowered.startswith("wd "):
            # 设置工作目录
            new_path = task.strip()[3:].strip()
            if os.path.isabs(new_path) and os.path.isdir(new_path):
                self.project_path = new_path
                if self.token_display:
                    self.token_display.update_status_info(project=new_path)
                if self.sidebar:
                    self.sidebar.update_info(project=new_path)
                if self.execution_log:
                    self.execution_log.write(
                        Panel(f"工作目录已设置为:\n{new_path}", title="Working Dir", border_style="blue")
                    )
            else:
                if self.execution_log:
                    self.execution_log.write(
                        Panel(
                            f"无效路径: {new_path}\n请提供存在的绝对路径。",
                            title="Working Dir",
                            border_style="red",
                        )
                    )
            event.input.value = ""
            return
        if lowered.startswith("mustpatch "):
            arg = task.strip().split(maxsplit=1)[1].strip().lower()
            if arg in ["on", "true", "1"]:
                self.must_patch = True
            elif arg in ["off", "false", "0"]:
                self.must_patch = False
            if self.token_display:
                self.token_display.update_status_info(must_patch=self.must_patch)
            if self.sidebar:
                self.sidebar.update_info(must_patch=self.must_patch)
            if self.execution_log:
                self.execution_log.write(
                    Panel(
                        f"must_patch = {self.must_patch}",
                        title="Config",
                        border_style="magenta",
                    )
                )
            event.input.value = ""
            return

        # Execute the task
        self.current_task = task
        if self.task_display:
            _ = self.task_display.update(Panel(task, title="Current Task", border_style="green"))
        event.input.value = ""
        self.is_running_task = True

        # Start task execution
        _ = asyncio.create_task(self._execute_task(task))

    # -------- Rendering helpers --------
    def _tool_emoji(self, name: str) -> str:
        mapping = {
            "bash": "🛠️",
            "str_replace_based_edit_tool": "✏️",
            "json_edit_tool": "🧩",
            "sequentialthinking": "🧠",
            "task_done": "✅",
        }
        return mapping.get(name.lower(), "🔧")

    def _truncate(self, txt: str, max_lines: int = 16, max_chars: int = 4000) -> str:
        if not txt:
            return ""
        if len(txt) > max_chars:
            txt = txt[:max_chars] + "\n… (truncated)"
        lines = txt.splitlines()
        if len(lines) > max_lines:
            return "\n".join(lines[:max_lines]) + "\n… (truncated)"
        return txt

    def _render_step_card(self, step: AgentStep, expanded: bool) -> Panel:
        color, emoji = AGENT_STATE_INFO.get(step.state, ("white", "❓"))
        title = f"{emoji} Step {step.step_number}: {step.state.value.title()}"

        # 左列：Status / Tools
        left = Table.grid(expand=True)
        # 明确至少有一列且 ratio>0，避免 Rich 的“Sum of ratios must be > 0”异常
        try:
            left.add_column(ratio=1)
        except Exception:
            pass
        left.add_row(Text("Status", style="bold cyan"))
        left.add_row(Text(step.state.value.title()))
        tools_names = ", ".join([f"{self._tool_emoji(c.name)} {c.name}" for c in (step.tool_calls or [])])
        left.add_row(Text("\nTools", style="bold cyan"))
        left.add_row(Text(tools_names or "-"))

        # 右列：LLM / Tool results（可折叠）
        right = Table.grid(expand=True)
        try:
            right.add_column(ratio=1)
        except Exception:
            pass
        if step.llm_response and step.llm_response.content:
            right.add_row(Text("LLM", style="bold green"))
            content = step.llm_response.content if expanded else self._truncate(step.llm_response.content)
            right.add_row(Panel(content, border_style="green", box=ROUNDED))

        if step.tool_calls:
            for call in step.tool_calls:
                res = ""
                for tr in (step.tool_results or []):
                    if tr.call_id == call.call_id:
                        res = tr.result or tr.error or ""
                        break
                right.add_row(Text(f"{self._tool_emoji(call.name)} {call.name}", style="bold yellow"))
                body = res if expanded else self._truncate(res)
                right.add_row(Panel(body, border_style="yellow", box=ROUNDED))

        cols = Columns(
            [
                Panel(left, title="Status / Tools", border_style="cyan", box=ROUNDED),
                Panel(right, title="Output", border_style="magenta", box=ROUNDED),
            ],
            expand=True,
            equal=True,
        )

        return Panel(cols, title=title, border_style=color, box=ROUNDED)

    async def _execute_task(self, task: str):
        """Execute a task using the agent."""
        try:
            if not hasattr(self.console_impl, "agent") or not self.console_impl.agent:
                if self.execution_log:
                    _ = self.execution_log.write("[red]Error: Agent not available[/red]")
                return

            # Get working directory
            working_dir = os.getcwd()
            if self.console_impl.mode == ConsoleMode.INTERACTIVE:
                # For interactive mode, we might want to ask for working directory
                # For now, use current directory
                pass

            # 使用用户设置的工作目录/开关
            project_dir = self.project_path or working_dir
            task_args = {
                "project_path": project_dir,
                "issue": task,
                "must_patch": "true" if self.must_patch else "false",
            }

            if self.execution_log:
                _ = self.execution_log.write(
                    Panel(
                        f"Task: {task}\nProject: {project_dir}\nMust_patch: {self.must_patch}",
                        title="Executing",
                        border_style="blue",
                    )
                )
            if self.token_display:
                self.token_display.update_status_info(project=project_dir, must_patch=self.must_patch)
            if self.sidebar:
                self.sidebar.update_info(project=project_dir, must_patch=self.must_patch)

            # Execute the task
            _ = await self.console_impl.agent.run(task, task_args)

            if self.execution_log:
                _ = self.execution_log.write("[green]Task completed successfully![/green]")

        except Exception as e:
            if self.execution_log:
                _ = self.execution_log.write(f"[red]Error executing task: {e}[/red]")
        finally:
            self.is_running_task = False
            if self.console_impl.mode == ConsoleMode.RUN:
                # In run mode, exit after task completion
                await asyncio.sleep(1)  # Brief pause to show completion
                _ = self.exit()
            else:
                # In interactive mode, clear task display and re-enable input
                if self.task_display:
                    _ = self.task_display.update("")
                if self.task_input:
                    # 重新聚焦输入框，确保可以继续输入
                    _ = self.task_input.focus()

    def log_agent_step(self, agent_step: AgentStep):
        """Log an agent step to the execution log."""
        color, _ = AGENT_STATE_INFO.get(agent_step.state, ("white", "❓"))

        # Create step display
        step_content = generate_agent_step_table(agent_step)

        if self.execution_log:
            _ = self.execution_log.write(
                Panel(step_content, title=f"Step {agent_step.step_number}", border_style=color)
            )

    def _help_handler(self, event: Input.Submitted):
        if self.execution_log:
            self.execution_log.write(
                Panel(
                    """[bold]Available Commands:[/bold]

• Type any task description to execute it
• 'status' - Show agent status
• 'clear' - Clear the execution log
• 'exit' or 'quit' - End the session""",
                    title="Help",
                    border_style="yellow",
                )
            )
        event.input.value = ""

    def _clear_handler(self, event: Input.Submitted):
        if self.execution_log:
            _ = self.execution_log.clear()
        event.input.value = ""

    def _status_handler(self, event: Input.Submitted):
        if hasattr(self.console_impl, "agent") and self.console_impl.agent:
            agent_info = getattr(self.console_impl.agent, "agent_config", None)
            if agent_info and self.execution_log:
                _ = self.execution_log.write(
                    Panel(
                        f"""[bold]Provider:[/bold] {agent_info.model.model_provider.provider}
[bold]Model:[/bold] {agent_info.model.model}
[bold]Working Directory:[/bold] {self.project_path or os.getcwd()}
[bold]Must_patch:[/bold] {self.must_patch}""",
                        title="Agent Status",
                        border_style="blue",
                    )
                )
        else:
            if self.execution_log:
                _ = self.execution_log.write("[yellow]Agent not initialized[/yellow]")
        event.input.value = ""

    def _exit_handler(self):
        self.exit()

    async def action_quit(self) -> None:
        """Quit the application."""
        self.console_impl.should_exit = True
        _ = self.exit()


class RichCLIConsole(CLIConsole):
    """Rich CLI console using Textual for TUI interface."""

    def __init__(
        self, mode: ConsoleMode = ConsoleMode.RUN, lakeview_config: LakeviewConfig | None = None
    ):
        """Initialize the rich CLI console."""
        super().__init__(mode, lakeview_config)
        self.app: RichConsoleApp | None = None
        self.should_exit: bool = False
        self.initial_task: str | None = None
        self._is_running: bool = False

        # Agent context for interactive mode
        self.agent = None
        self.trae_agent_config = None
        self.config_file = None
        self.trajectory_file = None

    @override
    async def start(self):
        """Start the rich console application."""
        # Prevent multiple starts of the same app
        if self._is_running:
            return

        self._is_running = True

        try:
            if self.app is None:
                self.app = RichConsoleApp(self)

            # Run the textual app
            await self.app.run_async()
        finally:
            self._is_running = False

    @override
    def update_status(
        self, agent_step: AgentStep | None = None, agent_execution: AgentExecution | None = None
    ):
        """Update the console with agent status."""
        if agent_step and self.app:
            # 初始化步骤历史
            if agent_step.step_number not in self.console_step_history:
                self.console_step_history[agent_step.step_number] = ConsoleStep(agent_step)

            step_hist = self.console_step_history[agent_step.step_number]

            # 及时反馈：首次看到该 step 时，立即打印“Step N started/Thinking”
            if (
                not step_hist.agent_step_started_printed
                and agent_step.state in [AgentStepState.THINKING, AgentStepState.CALLING_TOOL]
            ):
                if self.app.execution_log:
                    status = (
                        "Thinking…" if agent_step.state == AgentStepState.THINKING else "Calling tool…"
                    )
                    self.app.execution_log.write(
                        Panel(
                            f"Status: {status}",
                            title=f"Step {agent_step.step_number}",
                            border_style="cyan" if agent_step.state == AgentStepState.THINKING else "yellow",
                        )
                    )
                step_hist.agent_step_started_printed = True

            # 工具调用中的即时提示（可能有多次）
            if agent_step.state == AgentStepState.CALLING_TOOL and agent_step.tool_calls:
                # 去重：每个工具调用(call_id)仅打印一次
                if step_hist.printed_tool_call_ids is None:
                    step_hist.printed_tool_call_ids = set()
                for call in agent_step.tool_calls:
                    if call.call_id in step_hist.printed_tool_call_ids:
                        continue
                    step_hist.printed_tool_call_ids.add(call.call_id)
                    if self.app.execution_log:
                        from rich.pretty import Pretty
                        self.app.execution_log.write(
                            Panel(
                                Pretty({"name": call.name, "arguments": call.arguments}, expand_all=True),
                                title=f"Step {agent_step.step_number} • Tool",
                                border_style="yellow",
                            )
                        )

            # 步骤完成后输出完整卡片
            if (
                agent_step.state in [AgentStepState.COMPLETED, AgentStepState.ERROR]
                and not step_hist.agent_step_printed
            ):
                # 使用升级后的卡片样式（可展开/折叠）
                if self.app:
                    card = self.app._render_step_card(agent_step, expanded=step_hist.expanded)
                    if self.app.execution_log:
                        self.app.execution_log.write(card)
                step_hist.agent_step_printed = True

        if agent_execution:
            self.agent_execution = agent_execution
            if self.app and self.app.token_display:
                self.app.token_display.update_tokens(agent_execution)

    @override
    def print_task_details(self, details: dict[str, str]):
        """Print initial task configuration details."""
        if self.app and self.app.execution_log:
            content = "\n".join([f"[bold]{key}:[/bold] {value}" for key, value in details.items()])
            _ = self.app.execution_log.write(
                Panel(content, title="Task Details", border_style="blue")
            )

    # Commands to expand/collapse step cards appended into RichLog (re-render as new card)
    def _toggle_step_expand(self, step_no: int, expand: bool | None = None):
        step_hist = self.console_step_history.get(step_no)
        if not step_hist:
            return
        if expand is None:
            step_hist.expanded = not step_hist.expanded
        else:
            step_hist.expanded = bool(expand)
        card = self._render_step_card(step_hist.agent_step, expanded=step_hist.expanded)
        if self.app and self.app.execution_log:
            self.app.execution_log.write(card)

    @override
    def print(self, message: str, color: str = "blue", bold: bool = False):
        """Print a message to the console."""
        if self.app and self.app.execution_log:
            formatted_message = f"[bold]{message}[/bold]" if bold else message
            formatted_message = f"[{color}]{formatted_message}[/{color}]"
            _ = self.app.execution_log.write(formatted_message)

    @override
    def get_task_input(self) -> str | None:
        """Get task input from user (for interactive mode)."""
        # This method is not used in rich console as input is handled by the TUI
        return None

    @override
    def get_working_dir_input(self) -> str:
        """Get working directory input from user (for interactive mode)."""
        # For now, return current directory. Could be enhanced with a dialog
        return os.getcwd()

    @override
    def stop(self):
        """Stop the console and cleanup resources."""
        self.should_exit = True
        if self.app:
            _ = self.app.exit()

    def set_agent_context(self, agent, trae_agent_config, config_file, trajectory_file) -> None:
        """Set the agent context for task execution in interactive mode."""
        self.agent = agent
        self.trae_agent_config = trae_agent_config
        self.config_file = config_file
        self.trajectory_file = trajectory_file

    def set_initial_task(self, task: str):
        """Set the initial task for RUN mode."""
        self.initial_task = task
