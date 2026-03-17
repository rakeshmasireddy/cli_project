import json
from typing import Optional, Literal, List
from mcp.types import CallToolResult, Tool, TextContent
from mcp_client import MCPClient


ToolResultBlockParam = dict


class ToolManager:
    @classmethod
    async def get_all_tools(
        cls, clients: dict[str, MCPClient], provider: str
    ) -> list[Tool] | list[dict]:
        """Gets all tools from the provided clients."""
        tools = []
        for client in clients.values():
            tool_models = await client.list_tools()
            if provider == "openai":
                tools += [
                    {
                        "type": "function",
                        "function": {
                            "name": t.name,
                            "description": t.description or "",
                            "parameters": t.inputSchema or {
                                "type": "object",
                                "properties": {},
                            },
                        },
                    }
                    for t in tool_models
                ]
            else:
                tools += [
                    {
                        "name": t.name,
                        "description": t.description,
                        "input_schema": t.inputSchema,
                    }
                    for t in tool_models
                ]
        return tools

    @classmethod
    async def _find_client_with_tool(
        cls, clients: list[MCPClient], tool_name: str
    ) -> Optional[MCPClient]:
        """Finds the first client that has the specified tool."""
        for client in clients:
            tools = await client.list_tools()
            tool = next((t for t in tools if t.name == tool_name), None)
            if tool:
                return client
        return None

    @classmethod
    def _build_tool_result_part(
        cls,
        tool_use_id: str,
        text: str,
        status: Literal["success"] | Literal["error"],
        provider: str,
    ) -> ToolResultBlockParam | dict:
        """Builds a tool result part dictionary."""
        if provider == "openai":
            return {
                "role": "tool",
                "tool_call_id": tool_use_id,
                "content": text,
            }

        return {
            "tool_use_id": tool_use_id,
            "type": "tool_result",
            "content": text,
            "is_error": status == "error",
        }

    @classmethod
    async def execute_tool_requests(
        cls, clients: dict[str, MCPClient], message, provider: str
    ) -> List[ToolResultBlockParam] | List[dict]:
        """Executes a list of tool requests against the provided clients."""
        if provider == "openai":
            tool_requests = message.get("tool_calls", [])
        else:
            tool_requests = [
                block for block in message.content if block.type == "tool_use"
            ]

        tool_result_blocks: list[ToolResultBlockParam] | list[dict] = []
        for tool_request in tool_requests:
            if provider == "openai":
                tool_use_id = tool_request.get("id")
                tool_name = tool_request.get("name")
                tool_input = tool_request.get("input", {})
            else:
                tool_use_id = tool_request.id
                tool_name = tool_request.name
                tool_input = tool_request.input

            client = await cls._find_client_with_tool(
                list(clients.values()), tool_name
            )

            if not client:
                tool_result_part = cls._build_tool_result_part(
                    tool_use_id,
                    "Could not find that tool",
                    "error",
                    provider,
                )
                tool_result_blocks.append(tool_result_part)
                continue

            tool_output: CallToolResult | None = None
            try:
                tool_output = await client.call_tool(
                    tool_name, tool_input
                )
                items = []
                if tool_output:
                    items = tool_output.content
                content_list = [
                    item.text for item in items if isinstance(item, TextContent)
                ]
                content_json = json.dumps(content_list)
                tool_result_part = cls._build_tool_result_part(
                    tool_use_id,
                    content_json,
                    "error"
                    if tool_output and tool_output.isError
                    else "success",
                    provider,
                )
            except Exception as e:
                error_message = f"Error executing tool '{tool_name}': {e}"
                print(error_message)
                tool_result_part = cls._build_tool_result_part(
                    tool_use_id,
                    json.dumps({"error": error_message}),
                    "error",
                    provider,
                )

            tool_result_blocks.append(tool_result_part)
        return tool_result_blocks
