# -*- coding: utf-8 -*-
"""
大模型通用客户端模块
"""
import asyncio
import json
import logging
from typing import Optional, Any

import dashscope
from dashscope import Generation, AioGeneration, MultiModalConversation

from v1.common.langchain_compat import (
    BaseChatModel,
    AIMessage,
    SystemMessage,
    ChatResult,
    ChatGeneration,
    AIMessageChunk,
    ChatGenerationChunk
)

logger = logging.getLogger("llm_client")

def _extract_text_from_response(response, is_mm: bool = False) -> str:
    """健壮的 DashScope 响应文本提取工具 (支持多模态列表结构)"""
    try:
        res_output = response.output
        content = ""
        if hasattr(res_output, 'choices') and res_output.choices:
            content = res_output.choices[0].message.content
        elif hasattr(res_output, 'choice') and res_output.choice:
            content = res_output.choice.message.content
        else:
            content = str(res_output)
        
        # 多模态模型返回的 content 可能是 [{'text': '...'}, {'image': '...'}] 格式
        if isinstance(content, list):
            texts = []
            for item in content:
                if isinstance(item, dict):
                    texts.append(item.get('text', ''))
                else:
                    texts.append(str(item))
            return "".join(texts)
        return str(content)
    except Exception as e:
        logger.error(f"Content extraction failed: {e}")
        return str(response.output) if hasattr(response, 'output') else "解析失败"

def _is_multimodal_model(model_name: str) -> bool:
    """判断是否为多模态模型（基于模型名称关键字）"""
    m = model_name.lower()
    return "vl" in m or "omni" in m or "multimodal" in m

def _convert_to_dashscope_tool(tools: list) -> list:
    """将 LangChain 工具列表转换为 DashScope SDK 格式"""
    ds_tools = []
    for t in tools or []:
        if hasattr(t, "args_schema") and t.args_schema:
            schema = t.args_schema.schema()
            params = {
                "type": "object",
                "properties": schema.get("properties", {}),
                "required": schema.get("required", [])
            }
        else:
            params = {"type": "object", "properties": {"input": {"type": "string"}}, "required": ["input"]}
        
        ds_tools.append({
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description,
                "parameters": params
            }
        })
    return ds_tools

class DashScopeNativeChat(BaseChatModel):
    """DashScope 原生驱动包装类"""
    model_name: str
    api_key: str
    temperature: float = 0.1
    max_tokens: int = 2000
    streaming: bool = False
    bound_tools: Optional[Any] = None

    def __init__(self, **kwargs):
        if "model" in kwargs: kwargs["model_name"] = kwargs.pop("model")
        super().__init__(**kwargs)

    def bind_tools(self, tools, **kwargs):
        """兼容 LangChain 工具绑定接口"""
        self.bound_tools = tools
        return self

    def _format_messages(self, messages, is_mm: bool):
        formatted = []
        for m in messages:
            role = 'system' if isinstance(m, SystemMessage) else 'assistant' if isinstance(m, AIMessage) else 'user'
            content = [{'text': m.content}] if is_mm else m.content
            formatted.append({'role': role, 'content': content})
        return formatted

    async def _astream(self, messages, stop=None, run_manager=None, **kwargs):
        is_mm = _is_multimodal_model(self.model_name)
        formatted = self._format_messages(messages, is_mm)
        
        async def _gen():
            if is_mm:
                it = await asyncio.to_thread(lambda: MultiModalConversation.call(model=self.model_name, messages=formatted, api_key=self.api_key, stream=True, incremental_output=True))
                while True:
                    res = await asyncio.to_thread(lambda: next(it, None))
                    if res is None: break
                    yield res
            else:
                async for r in await AioGeneration.call(model=self.model_name, messages=formatted, api_key=self.api_key, result_format='message', stream=True, incremental_output=True):
                    yield r

        full_text = ""
        async for response in _gen():
            if response.status_code != 200: continue
            content = _extract_text_from_response(response, is_mm)
            
            # 提取工具调用 (Streaming 模式下也需要传递)
            tool_calls = []
            msg_obj = None
            if hasattr(response.output, 'choices') and response.output.choices:
                msg_obj = response.output.choices[0].message
            elif hasattr(response.output, 'choice') and response.output.choice:
                msg_obj = response.output.choice.message
            
            if msg_obj and msg_obj.get('tool_calls'):
                raw_tc = msg_obj.get('tool_calls')
                for tc in raw_tc:
                    if tc.get('type') == 'function':
                        func = tc.get('function', {})
                        tool_calls.append({
                            "name": func.get('name'),
                            "args": json.loads(func.get('arguments', '{}')) if func.get('arguments') else {},
                            "id": tc.get('id', f"call_{func.get('name')}")
                        })

            delta = content[len(full_text):] if content.startswith(full_text) else content
            if delta or tool_calls:
                if run_manager and delta: await run_manager.on_llm_new_token(delta)
                yield ChatGenerationChunk(message=AIMessageChunk(content=delta, tool_calls=tool_calls))
                if delta: full_text = content

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
        if self.streaming:
            full = ""
            all_tool_calls = []
            async for chunk in self._astream(messages, stop, run_manager, **kwargs):
                full += chunk.message.content
                if chunk.message.tool_calls:
                    all_tool_calls.extend(chunk.message.tool_calls)
            
            if full or all_tool_calls:
                return ChatResult(generations=[ChatGeneration(message=AIMessage(content=full, tool_calls=all_tool_calls))])
            
            # 如果流式结束但没有任何输出，落入下方的非流式同步调用逻辑，规避无限递归风险
            logger.warning("Streaming returned no content, falling back to synchronous generation.")
        
        is_mm = _is_multimodal_model(self.model_name)
        formatted = self._format_messages(messages, is_mm)
        
        ds_tools = _convert_to_dashscope_tool(self.bound_tools) if self.bound_tools else None
        
        def _call():
            if is_mm:
                return MultiModalConversation.call(model=self.model_name, messages=formatted, api_key=self.api_key)
            else:
                return Generation.call(model=self.model_name, messages=formatted, api_key=self.api_key, result_format='message', tools=ds_tools)
        
        res = await asyncio.to_thread(_call)
        
        if res.status_code != 200:
            logger.error(f"DashScope API error: {res.status_code} - {res.message}")
            raise RuntimeError(f"LLM API Error: {res.status_code} - {res.message}")

        # 提取消息与工具调用
        content = ""
        tool_calls = []
        msg_obj = None
        if hasattr(res.output, 'choices') and res.output.choices:
            msg_obj = res.output.choices[0].message
        elif hasattr(res.output, 'choice') and res.output.choice:
            msg_obj = res.output.choice.message
            
        if msg_obj:
            content = msg_obj.get('content', '') or ''
            if isinstance(content, list):
                content = "".join([i.get('text', '') for i in content if isinstance(i, dict)])
            
            # 处理工具调用
            raw_tool_calls = msg_obj.get('tool_calls', [])
            for tc in raw_tool_calls:
                if tc.get('type') == 'function':
                    func = tc.get('function', {})
                    tool_calls.append({
                        "name": func.get('name'),
                        "args": json.loads(func.get('arguments', '{}')),
                        "id": tc.get('id', f"call_{func.get('name')}")
                    })
        
        if not tool_calls and not content:
            logger.warning("DashScope returned empty results, returning placeholder.")
            content = "专家系统响应异常，请稍后刷新重试。"
        
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=content, tool_calls=tool_calls))])

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        return asyncio.run(self._agenerate(messages, stop, run_manager, **kwargs))

    @property
    def _llm_type(self) -> str: return "dashscope_native"
