"""Tests for the tool registry."""

import json
import pytest

from src.engine.agent.tool_registry import (
    BUILTIN_TOOLS,
    get_tool,
    list_tools,
    get_tools_as_openai_format,
    TextProcessingTool,
)


class TestToolRegistry:
    def test_builtin_tools_exist(self):
        assert "http_request" in BUILTIN_TOOLS
        assert "code_execution" in BUILTIN_TOOLS
        assert "text_processing" in BUILTIN_TOOLS
        assert "knowledge_search" in BUILTIN_TOOLS

    def test_get_tool(self):
        tool = get_tool("http_request")
        assert tool is not None
        assert tool.name == "http_request"

    def test_get_nonexistent_tool(self):
        assert get_tool("nonexistent") is None

    def test_list_tools(self):
        tools = list_tools()
        assert len(tools) >= 4

    def test_openai_format(self):
        fmt = get_tools_as_openai_format()
        assert len(fmt) >= 4
        for f in fmt:
            assert f["type"] == "function"
            assert "name" in f["function"]
            assert "parameters" in f["function"]

    def test_specific_tools_format(self):
        fmt = get_tools_as_openai_format(["http_request", "text_processing"])
        assert len(fmt) == 2
        names = [f["function"]["name"] for f in fmt]
        assert "http_request" in names
        assert "text_processing" in names


class TestTextProcessingTool:
    @pytest.mark.asyncio
    async def test_word_count(self):
        tool = TextProcessingTool()
        result = await tool.execute(operation="word_count", text="Hello world this is a test")
        data = json.loads(result)
        assert data["words"] == 6
        assert data["characters"] == 26

    @pytest.mark.asyncio
    async def test_extract_json(self):
        tool = TextProcessingTool()
        text = 'Here is some JSON: {"name": "Alice", "age": 30} end'
        result = await tool.execute(operation="extract_json", text=text)
        data = json.loads(result)
        assert data["name"] == "Alice"

    @pytest.mark.asyncio
    async def test_truncate(self):
        tool = TextProcessingTool()
        long_text = "a" * 1000
        result = await tool.execute(operation="truncate", text=long_text, max_length=100)
        data = json.loads(result)
        assert data["truncated"] is True
        assert len(data["text"]) == 103  # 100 + "..."

    @pytest.mark.asyncio
    async def test_unknown_operation(self):
        tool = TextProcessingTool()
        result = await tool.execute(operation="unknown", text="test")
        data = json.loads(result)
        assert "error" in data
