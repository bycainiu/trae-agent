"""AutoGen × Trae-Agent integration adapter.

This subpackage hosts the adapter code to reuse Trae-Agent in AutoGen AgentChat
teams, without modifying existing code. See `trae_autogen_integration_guide.md`.

Note: to keep optional dependencies truly optional, we avoid importing heavy
submodules at package import time. Import concrete classes from their modules:

    from trae_agent.integrations.trae_autogen.trae_chat_agent import TraeChatAgent
    from trae_agent.integrations.trae_autogen.trae_coder_agent import TraeCoderAgent
"""

__all__ = []
