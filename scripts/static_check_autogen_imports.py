import sys, pathlib, re
root = pathlib.Path(__file__).resolve().parents[1]
base = root/'third_party'/'autogen'/'python'/'packages'
assert base.exists(), f"Not found: {base}"
results = {}
# Check autogen_agentchat.agents.BaseChatAgent
agents_init = base/'autogen-agentchat'/'src'/'autogen_agentchat'/'agents'/'__init__.py'
text = agents_init.read_text(encoding='utf-8')
results['BaseChatAgent_exported'] = bool(re.search(r"from \.?_base_chat_agent import BaseChatAgent", text))
# Check autogen_agentchat.base.Response
base_init = base/'autogen-agentchat'/'src'/'autogen_agentchat'/'base'/'__init__.py'
text = base_init.read_text(encoding='utf-8')
results['Response_exported'] = 'Response' in text
# Check autogen_agentchat.messages.BaseChatMessage/TextMessage
messages_py = base/'autogen-agentchat'/'src'/'autogen_agentchat'/'messages.py'
text = messages_py.read_text(encoding='utf-8')
results['BaseChatMessage_defined'] = 'class BaseChatMessage' in text
results['TextMessage_defined'] = 'class TextMessage' in text
# Check autogen_core.CancellationToken exported from __init__
core_init = base/'autogen-core'/'src'/'autogen_core'/'__init__.py'
text = core_init.read_text(encoding='utf-8')
results['CancellationToken_exported'] = bool(re.search(r"from \.?_cancellation_token import CancellationToken", text))
print('Static check results:')
for k,v in results.items():
    print(f"  {k}: {v}")
# Overall
ok = all(results.values())
print('OVERALL:', ok)
sys.exit(0 if ok else 1)

