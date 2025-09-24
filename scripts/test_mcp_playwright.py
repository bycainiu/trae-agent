"""
简单的 MCP 连接测试脚本：使用 npx 启动 Playwright MCP 服务器，通过 stdio 连接，列出可用工具。

运行前置：
- 需要已安装 Node.js 与 npm（npx 可用）
- 网络可用（首次运行会拉取 @playwright/mcp 包）

运行方式：
    python -m trae_agent.scripts.test_mcp_playwright
"""

import asyncio
from trae_agent.utils.mcp_client import MCPClient
from trae_agent.utils.config import MCPServerConfig


async def main() -> None:
    client = MCPClient()

    # 使用 npx 启动 Playwright MCP。可按需固定版本或加上 --headless。
    cfg = MCPServerConfig(
        command="npx",
        args=["@playwright/mcp@latest", "--headless"],
        env={},
        cwd=".",
    )

    tools_container: list = []
    await client.connect_and_discover(
        "playwright", cfg, tools_container, model_provider=None
    )

    # 列出工具元数据
    tools = await client.list_tools()
    print("Discovered tools (count=", len(getattr(tools, "tools", tools)), "):")
    try:
        for t in tools.tools:  # mcp.ClientSession.list_tools() 返回包含 tools 字段的对象
            print(f"- {t.name}: {t.description}")
    except AttributeError:
        # 兼容性兜底（若返回为列表）
        for t in tools:
            print("-", t)

    await client.cleanup("playwright")


if __name__ == "__main__":
    asyncio.run(main())

