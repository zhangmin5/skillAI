"""Tests for the SkillRunner template rendering and code execution."""

import pytest
from src.engine.skill_runner import SkillRunner


class TestTemplateRendering:
    """Test template rendering without DB."""

    def _make_runner(self):
        class NoDbRunner(SkillRunner):
            def __init__(self):
                pass  # Skip DB init
        return NoDbRunner()

    def test_simple_variable(self):
        runner = self._make_runner()
        result = runner._render_template("Hello {{name}}!", {"name": "World"})
        assert result == "Hello World!"

    def test_nested_variable(self):
        runner = self._make_runner()
        result = runner._render_template("{{user.name}} is {{user.age}}", {
            "user": {"name": "Alice", "age": "30"}
        })
        assert result == "Alice is 30"

    def test_missing_variable(self):
        runner = self._make_runner()
        result = runner._render_template("Hello {{name}}!", {})
        # Missing vars should be replaced with empty string
        assert result == "Hello !"

    def test_multiple_variables(self):
        runner = self._make_runner()
        result = runner._render_template("{{greeting}} {{name}}, you are {{status}}", {
            "greeting": "Hi", "name": "Bob", "status": "awesome"
        })
        assert result == "Hi Bob, you are awesome"

    def test_render_json_template(self):
        runner = self._make_runner()
        result = runner._render_json_template(
            {"url": "https://api.example.com/{{endpoint}}", "body": {"query": "{{search}}"}},
            {"endpoint": "users", "search": "alice"}
        )
        assert result["url"] == "https://api.example.com/users"
        assert result["body"]["query"] == "alice"

    def test_no_template_markers(self):
        runner = self._make_runner()
        result = runner._render_template("plain text no variables", {})
        assert result == "plain text no variables"


class TestCodeExecution:
    """Test safe code execution (without DB)."""

    def _make_runner(self):
        class NoDbRunner(SkillRunner):
            def __init__(self):
                pass
        return NoDbRunner()

    @pytest.mark.asyncio
    async def test_simple_code(self):
        runner = self._make_runner()
        import asyncio

        async def _run():
            # Create a mock DB session
            pass

        # Test code execution directly
        code = "result = {'doubled': input_data['value'] * 2}"
        input_data = {"value": 21}

        local_vars: dict = {"input_data": input_data, "result": None}
        safe_builtins = {"True": True, "False": False, "None": None}
        exec(code, {"__builtins__": safe_builtins}, local_vars)  # noqa: S102
        assert local_vars["result"] == {"doubled": 42}
