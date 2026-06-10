"""Tests for the DAG workflow executor."""

import pytest
from src.engine.workflow.executor import DAGExecutor
from src.engine.workflow.context import WorkflowContext


class TestWorkflowContext:
    """Test WorkflowContext variable resolution."""

    def test_resolve_input(self):
        ctx = WorkflowContext(input_data={"name": "Alice", "age": 30})
        assert ctx.resolve("{{input.name}}") == "Alice"
        assert ctx.resolve("{{input.age}}") == 30

    def test_resolve_node_output(self):
        ctx = WorkflowContext()
        ctx.set_node_output("node1", {"content": "Hello", "tokens": 50})
        assert ctx.resolve("{{nodes.node1.output.content}}") == "Hello"
        assert ctx.resolve("{{nodes.node1.output.tokens}}") == 50

    def test_resolve_literal(self):
        ctx = WorkflowContext()
        assert ctx.resolve("plain text") == "plain text"
        assert ctx.resolve("42") == "42"

    def test_resolve_nested_path(self):
        ctx = WorkflowContext(input_data={"user": {"profile": {"name": "Bob"}}})
        assert ctx.resolve("{{input.user.profile.name}}") == "Bob"

    def test_resolve_in_dict(self):
        ctx = WorkflowContext(input_data={"topic": "AI"})
        ctx.set_node_output("research", {"summary": "AI is growing"})
        result = ctx.resolve_in_dict({
            "query": "{{input.topic}}",
            "context": "{{nodes.research.output.summary}}",
            "static": "keep this",
        })
        assert result["query"] == "AI"
        assert result["context"] == "AI is growing"
        assert result["static"] == "keep this"

    def test_resolve_variables(self):
        ctx = WorkflowContext()
        ctx.set_variable("counter", 5)
        assert ctx.resolve("{{vars.counter}}") == 5

    def test_snapshot(self):
        ctx = WorkflowContext(input_data={"x": 1})
        ctx.set_node_output("n1", {"y": 2})
        snap = ctx.snapshot()
        assert snap["input"] == {"x": 1}
        assert snap["node_outputs"]["n1"] == {"y": 2}


class TestTopologicalSort:
    """Test DAG topological sorting."""

    def _make_executor(self):
        """Create a minimal executor for testing sort logic."""
        class MinimalExecutor(DAGExecutor):
            def __init__(self):
                pass  # Skip DB init
        return MinimalExecutor()

    def test_linear_dag(self):
        executor = self._make_executor()
        nodes = [
            {"id": "a", "type": "io"},
            {"id": "b", "type": "llm"},
            {"id": "c", "type": "io"},
        ]
        edges = [
            {"source": "a", "target": "b"},
            {"source": "b", "target": "c"},
        ]
        levels = executor._topological_sort(nodes, edges)
        assert len(levels) == 3
        assert levels[0][0]["id"] == "a"
        assert levels[1][0]["id"] == "b"
        assert levels[2][0]["id"] == "c"

    def test_parallel_nodes(self):
        executor = self._make_executor()
        nodes = [
            {"id": "input", "type": "io"},
            {"id": "llm1", "type": "llm"},
            {"id": "llm2", "type": "llm"},
            {"id": "output", "type": "io"},
        ]
        edges = [
            {"source": "input", "target": "llm1"},
            {"source": "input", "target": "llm2"},
            {"source": "llm1", "target": "output"},
            {"source": "llm2", "target": "output"},
        ]
        levels = executor._topological_sort(nodes, edges)
        assert len(levels) == 3  # [input], [llm1, llm2], [output]
        assert len(levels[1]) == 2  # Two parallel nodes

    def test_single_node(self):
        executor = self._make_executor()
        nodes = [{"id": "only", "type": "llm"}]
        edges = []
        levels = executor._topological_sort(nodes, edges)
        assert len(levels) == 1
        assert levels[0][0]["id"] == "only"

    def test_diamond_dag(self):
        executor = self._make_executor()
        nodes = [
            {"id": "start", "type": "io"},
            {"id": "branch_a", "type": "llm"},
            {"id": "branch_b", "type": "tool"},
            {"id": "merge", "type": "transform"},
        ]
        edges = [
            {"source": "start", "target": "branch_a"},
            {"source": "start", "target": "branch_b"},
            {"source": "branch_a", "target": "merge"},
            {"source": "branch_b", "target": "merge"},
        ]
        levels = executor._topological_sort(nodes, edges)
        assert len(levels) == 3
        assert levels[0][0]["id"] == "start"
        assert {n["id"] for n in levels[1]} == {"branch_a", "branch_b"}
        assert levels[2][0]["id"] == "merge"
