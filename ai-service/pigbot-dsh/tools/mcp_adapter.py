# -*- coding: utf-8 -*-
"""
PigBot DSH - Model Context Protocol (MCP) Adapter
=================================================
Converts DshToolRegistry tools into MCP standard (2024-11-05) compliant tools,
and handles JSON-RPC 2.0 standard requests for tools/list and tools/call.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional, Union

from .contracts import SecurityContext, ToolResult
from .registry import ToolRegistry, global_tool_registry

logger = logging.getLogger("pigbot_dsh.mcp_adapter")

# MCP Protocol Version
MCP_PROTOCOL_VERSION = "2024-11-05"
MCP_SERVER_NAME = "pigbot-dsh-mcp"
MCP_SERVER_VERSION = "1.0.0"

# Standard JSON-RPC Error Codes
JSONRPC_PARSE_ERROR = -32700
JSONRPC_INVALID_REQUEST = -32600
JSONRPC_METHOD_NOT_FOUND = -32601
JSONRPC_INVALID_PARAMS = -32602
JSONRPC_INTERNAL_ERROR = -32603


class McpProtocolAdapter:
    """
    Standard Model Context Protocol (MCP) JSON-RPC 2.0 Adapter.
    Exposes ToolRegistry tools to external LLM harnesses or MCP clients.
    """

    def __init__(
        self,
        registry: Optional[ToolRegistry] = None,
        server_name: str = MCP_SERVER_NAME,
        server_version: str = MCP_SERVER_VERSION,
        protocol_version: str = MCP_PROTOCOL_VERSION,
    ):
        self.registry = registry or global_tool_registry
        self.server_name = server_name
        self.server_version = server_version
        self.protocol_version = protocol_version

    def handle_initialize(self, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Handle MCP `initialize` handshake.
        """
        return {
            "protocolVersion": self.protocol_version,
            "capabilities": {
                "tools": {
                    "listChanged": False,
                },
                "logging": {},
            },
            "serverInfo": {
                "name": self.server_name,
                "version": self.server_version,
            },
        }

    def handle_tools_list(self, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Handle MCP `tools/list` request.
        Returns list of MCP tool descriptors with standard inputSchema.
        """
        tools = self.registry.list_mcp_tools()
        return {
            "tools": tools,
        }

    async def handle_tools_call(
        self,
        params: Dict[str, Any],
        context: Optional[SecurityContext] = None,
    ) -> Dict[str, Any]:
        """
        Handle MCP `tools/call` request.
        Executes tool via ToolRegistry and returns standard MCP response format.
        """
        if not isinstance(params, dict):
            raise ValueError("Parameter 'params' must be a dictionary")

        tool_name = params.get("name")
        if not tool_name:
            raise ValueError("Missing required parameter: 'name'")

        arguments = params.get("arguments", {})
        if not isinstance(arguments, dict):
            raise ValueError("Parameter 'arguments' must be a dictionary")

        # Execute via registry
        tool_result: ToolResult = await self.registry.execute(
            tool_name=tool_name,
            arguments=arguments,
            context=context,
        )

        if tool_result.success:
            formatted_text = (
                json.dumps(tool_result.data, ensure_ascii=False, indent=2)
                if isinstance(tool_result.data, (dict, list))
                else str(tool_result.data)
            )
            return {
                "content": [
                    {
                        "type": "text",
                        "text": formatted_text,
                    }
                ],
                "structuredContent": tool_result.data,
                "isError": False,
                "executionTimeMs": tool_result.execution_time_ms,
                "traceEvents": tool_result.trace_events,
            }
        elif tool_result.requires_approval:
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"⚠️ [APPROVAL_REQUIRED] {tool_result.error_message}",
                    }
                ],
                "isError": False,
                "requiresApproval": True,
                "approvalTicket": tool_result.approval_ticket,
                "executionTimeMs": tool_result.execution_time_ms,
                "traceEvents": tool_result.trace_events,
            }
        else:
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"❌ [ERROR] {tool_result.error_message or 'Tool execution failed'}",
                    }
                ],
                "isError": True,
                "errorCode": tool_result.error_code or "TOOL_EXECUTION_ERROR",
                "errorMessage": tool_result.error_message,
                "executionTimeMs": tool_result.execution_time_ms,
                "traceEvents": tool_result.trace_events,
            }

    async def handle_json_rpc(
        self,
        request_payload: Union[str, Dict[str, Any]],
        context: Optional[SecurityContext] = None,
    ) -> Dict[str, Any]:
        """
        Full JSON-RPC 2.0 Dispatcher.
        Accepts raw string or parsed dict, validates JSON-RPC structure,
        routes methods, and returns formatted JSON-RPC 2.0 response.
        """
        # Parse JSON if payload is string
        if isinstance(request_payload, str):
            try:
                data = json.loads(request_payload)
            except Exception as e:
                return {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {
                        "code": JSONRPC_PARSE_ERROR,
                        "message": f"Parse error: {str(e)}",
                    },
                }
            if not isinstance(data, dict):
                return {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {
                        "code": JSONRPC_INVALID_REQUEST,
                        "message": "Invalid Request: Expected a JSON object",
                    },
                }
        elif isinstance(request_payload, dict):
            data = request_payload
        else:
            return {
                "jsonrpc": "2.0",
                "id": None,
                "error": {
                    "code": JSONRPC_INVALID_REQUEST,
                    "message": "Invalid Request: payload must be a JSON object",
                },
            }

        req_id = data.get("id")
        jsonrpc_version = data.get("jsonrpc")
        method = data.get("method")
        params = data.get("params", {})

        if jsonrpc_version != "2.0" or not method:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": JSONRPC_INVALID_REQUEST,
                    "message": "Invalid Request: missing jsonrpc='2.0' or method",
                },
            }

        try:
            if method == "initialize":
                result = self.handle_initialize(params)
            elif method == "notifications/initialized":
                # Notification does not require response or returns None
                return {"jsonrpc": "2.0", "id": req_id, "result": {"status": "ok"}}
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = self.handle_tools_list(params)
            elif method == "tools/call":
                result = await self.handle_tools_call(params, context)
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {
                        "code": JSONRPC_METHOD_NOT_FOUND,
                        "message": f"Method '{method}' not found",
                    },
                }

            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": result,
            }

        except ValueError as ve:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": JSONRPC_INVALID_PARAMS,
                    "message": f"Invalid params: {str(ve)}",
                },
            }
        except Exception as ex:
            logger.error(f"Internal error processing method '{method}': {ex}", exc_info=True)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": JSONRPC_INTERNAL_ERROR,
                    "message": f"Internal error: {str(ex)}",
                },
            }
