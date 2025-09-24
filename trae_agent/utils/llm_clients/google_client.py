# Copyright (c) 2025 ByteDance Ltd. and/or its affiliates
# SPDX-License-Identifier: MIT

"""Google Gemini API client wrapper with tool integration."""

import json
import traceback
import uuid
from typing import override
import os

from google import genai
from google.genai import types

from trae_agent.tools.base import Tool, ToolCall, ToolResult
from trae_agent.utils.config import ModelConfig
from trae_agent.utils.llm_clients.base_client import BaseLLMClient
from trae_agent.utils.llm_clients.llm_basics import LLMMessage, LLMResponse, LLMUsage
from trae_agent.utils.llm_clients.retry_utils import retry_with


class GoogleClient(BaseLLMClient):
    """Google Gemini client wrapper with tool schema generation."""

    def __init__(self, model_config: ModelConfig):
        super().__init__(model_config)

        self.client = genai.Client(api_key=self.api_key)
        self.message_history: list[types.Content] = []
        self.system_instruction: str | None = None

    @override
    def set_chat_history(self, messages: list[LLMMessage]) -> None:
        """Set the chat history."""
        self.message_history, self.system_instruction = self.parse_messages(messages)

    def _create_google_response(
        self,
        model_config: ModelConfig,
        current_chat_contents: list[types.Content],
        generation_config: types.GenerateContentConfig,
    ) -> types.GenerateContentResponse:
        """Create a response using Google Gemini API. This method will be decorated with retry logic."""
        return self.client.models.generate_content(  # pyright: ignore[reportUnknownMemberType]
            model=model_config.model,
            contents=current_chat_contents,
            config=generation_config,
        )

    def _candidate_api_keys(self) -> list[str]:
        """Return a de-duplicated ordered list of API keys to try.
        Priority: current self.api_key -> GOOGLE_API_KEYS -> GEMINI_API_KEYS.
        Multiple keys can be separated by comma/semicolon/whitespace/newlines.
        """
        def _split_keys(s: str) -> list[str]:
            seps = [",", ";", "\n", "\r", "\t", " "]
            for sep in seps:
                s = s.replace(sep, "\n")
            return [k.strip() for k in s.split("\n") if k.strip()]

        ordered: list[str] = []
        seen: set[str] = set()
        if getattr(self, "api_key", None):
            k = self.api_key.strip()
            if k and k not in seen:
                ordered.append(k); seen.add(k)
        for env_name in ("GOOGLE_API_KEYS", "GEMINI_API_KEYS"):
            v = os.getenv(env_name)
            if not v:
                continue
            for k in _split_keys(v):
                if k not in seen:
                    ordered.append(k); seen.add(k)
        return ordered

    @override
    def chat(
        self,
        messages: list[LLMMessage],
        model_config: ModelConfig,
        tools: list[Tool] | None = None,
        reuse_history: bool = True,
    ) -> LLMResponse:
        """Send chat messages to Gemini with optional tool support."""
        newly_parsed_messages, system_instruction_from_message = self.parse_messages(messages)

        current_system_instruction = system_instruction_from_message or self.system_instruction

        if reuse_history:
            current_chat_contents = self.message_history + newly_parsed_messages
        else:
            current_chat_contents = newly_parsed_messages

        # Debug: print request summary
        if os.getenv("TRAE_LLM_DEBUG") == "1":
            try:
                masked = (
                    (self.api_key[:6] + "..." + self.api_key[-4:])
                    if getattr(self, "api_key", None) and len(self.api_key) > 10
                    else "<hidden>"
                )
                # Extract last user text if any
                last_user_txt = ""
                for c in newly_parsed_messages:
                    if getattr(c, "role", None) == "user":
                        for p in getattr(c, "parts", []) or []:
                            t = getattr(p, "text", None)
                            if t:
                                last_user_txt = t
                print(
                    f"[LLM][Google] model={model_config.model} temp={model_config.temperature} top_p={model_config.top_p} "
                    f"max_tokens={model_config.max_tokens} cand={model_config.candidate_count} reuse_history={reuse_history}"
                )
                print(f"[LLM][Google] api_key={masked}")
                if current_system_instruction:
                    print(f"[LLM][Google] system_instruction={(current_system_instruction[:160] + '...') if len(current_system_instruction or '')>160 else (current_system_instruction or '')}")
                if last_user_txt:
                    print(f"[LLM][Google] last_user_input={(last_user_txt[:200] + '...') if len(last_user_txt)>200 else last_user_txt}")
            except Exception:
                pass

        # Set up generation config
        generation_config = types.GenerateContentConfig(
            temperature=model_config.temperature,
            top_p=model_config.top_p,
            top_k=model_config.top_k,
            max_output_tokens=model_config.max_tokens,
            candidate_count=model_config.candidate_count,
            stop_sequences=model_config.stop_sequences,
            system_instruction=current_system_instruction,
        )

        # Add tools if provided
        if tools:
            tool_schemas = [
                types.Tool(
                    function_declarations=[
                        types.FunctionDeclaration(
                            name=tool.get_name(),
                            description=tool.get_description(),
                            parameters=tool.get_input_schema(),  # pyright: ignore[reportArgumentType]
                        )
                    ]
                )
                for tool in tools
            ]
            generation_config.tools = tool_schemas

        # Apply retry decorator to the API call
        retry_decorator = retry_with(
            func=self._create_google_response,
            provider_name="Google Gemini",
            max_retries=model_config.max_retries,
        )

        # Try multiple API keys (failover): first self.api_key, then GOOGLE_API_KEYS/GEMINI_API_KEYS list
        response: types.GenerateContentResponse | None = None
        last_error: Exception | None = None
        for idx, key in enumerate(self._candidate_api_keys()):
            try:
                if key != getattr(self, "api_key", None):
                    # swap client to new key
                    self.api_key = key
                    self.client = genai.Client(api_key=key)
                if os.getenv("TRAE_LLM_DEBUG") == "1":
                    try:
                        mk = (key[:6] + "..." + key[-4:]) if len(key) > 10 else "<hidden>"
                        print(f"[LLM][Google] trying key[{idx}]={mk}")
                    except Exception:
                        pass
                response = retry_decorator(model_config, current_chat_contents, generation_config)
                # success
                break
            except Exception as e:
                last_error = e
                if os.getenv("TRAE_LLM_DEBUG") == "1":
                    try:
                        print(f"[LLM][Google] key[{idx}] failed: {e}")
                    except Exception:
                        pass
                continue
        if response is None:
            # Exhausted all keys
            assert last_error is not None
            raise last_error

        # Debug: response metadata
        if os.getenv("TRAE_LLM_DEBUG") == "1":
            try:
                fr = None
                if getattr(response, "candidates", None):
                    fr = getattr(getattr(response.candidates[0], "finish_reason", None), "name", None)
                um = getattr(response, "usage_metadata", None)
                print(
                    f"[LLM][Google] response candidates={len(response.candidates) if getattr(response, 'candidates', None) else 0} "
                    f"finish_reason={fr} usage_prompt={getattr(um,'prompt_token_count',None)} usage_output={getattr(um,'candidates_token_count',None)}"
                )
            except Exception:
                pass

        content = ""
        tool_calls: list[ToolCall] = []
        assistant_response_content = None

        if response.candidates:
            candidate = response.candidates[0]
            if candidate.content and candidate.content.parts:
                assistant_response_content = candidate.content
                for part in candidate.content.parts:
                    if part.text:
                        content += part.text
                    elif part.function_call:
                        tool_calls.append(
                            ToolCall(
                                call_id=str(uuid.uuid4()),
                                name=part.function_call.name or "tool",
                                arguments=dict(part.function_call.args)
                                if part.function_call.args
                                else {},
                            )
                        )

        if reuse_history:
            new_history = self.message_history + newly_parsed_messages
        else:
            new_history = newly_parsed_messages

        if assistant_response_content:
            new_history.append(assistant_response_content)

        self.message_history = new_history

        if current_system_instruction:
            self.system_instruction = current_system_instruction

        usage = None
        if response.usage_metadata:
            usage = LLMUsage(
                input_tokens=response.usage_metadata.prompt_token_count or 0,
                output_tokens=response.usage_metadata.candidates_token_count or 0,
                cache_read_input_tokens=response.usage_metadata.cached_content_token_count or 0,
                cache_creation_input_tokens=0,
            )

        llm_response = LLMResponse(
            content=content,
            usage=usage,
            model=model_config.model,
            finish_reason=str(
                response.candidates[0].finish_reason.name
                if response.candidates[0].finish_reason
                else "unknown"
            )
            if response.candidates
            else "UNKNOWN",
            tool_calls=tool_calls if len(tool_calls) > 0 else None,
        )

        if self.trajectory_recorder:
            self.trajectory_recorder.record_llm_interaction(
                messages=messages,
                response=llm_response,
                provider="google",
                model=model_config.model,
                tools=tools,
            )

        return llm_response

    def parse_messages(self, messages: list[LLMMessage]) -> tuple[list[types.Content], str | None]:
        """Parse the messages to Gemini format, separating system instructions."""
        gemini_messages: list[types.Content] = []
        system_instruction: str | None = None

        for msg in messages:
            if msg.role == "system":
                system_instruction = msg.content
                continue
            elif msg.tool_result:
                gemini_messages.append(
                    types.Content(
                        role="tool",
                        parts=[self.parse_tool_call_result(msg.tool_result)],
                    )
                )
            elif msg.tool_call:
                gemini_messages.append(
                    types.Content(role="model", parts=[self.parse_tool_call(msg.tool_call)])
                )
            else:
                role = "user" if msg.role == "user" else "model"
                gemini_messages.append(
                    types.Content(role=role, parts=[types.Part(text=msg.content or "")])
                )

        return gemini_messages, system_instruction

    def parse_tool_call(self, tool_call: ToolCall) -> types.Part:
        """Parse a ToolCall into a Gemini FunctionCall Part for history."""
        return types.Part.from_function_call(name=tool_call.name, args=tool_call.arguments)

    def parse_tool_call_result(self, tool_result: ToolResult) -> types.Part:
        """Parse a ToolResult into a Gemini FunctionResponse Part for history."""
        result_content: dict[str, str] = {}
        if tool_result.result is not None:
            try:
                json.dumps(tool_result.result)
                result_content["result"] = tool_result.result
            except (TypeError, OverflowError) as e:
                tb = traceback.format_exc()
                serialization_error = f"JSON serialization failed for tool result: {e}\n{tb}"
                if tool_result.error:
                    result_content["error"] = f"{tool_result.error}\n\n{serialization_error}"
                else:
                    result_content["error"] = serialization_error
                result_content["result"] = str(tool_result.result)

        if tool_result.error and "error" not in result_content:
            result_content["error"] = tool_result.error

        if not result_content:
            result_content["status"] = "Tool executed successfully but returned no output."

        if not hasattr(tool_result, "name") or not tool_result.name:
            raise AttributeError(
                "ToolResult must have a 'name' attribute matching the function that was called."
            )
        return types.Part.from_function_response(name=tool_result.name, response=result_content)
