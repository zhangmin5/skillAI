"""Workflow execution context — variable passing between nodes."""

import re
from typing import Any


class WorkflowContext:
    """Holds the shared state for a single workflow execution.

    Nodes read inputs from and write outputs to this context.
    Variable references like {{node_id.output.field}} are resolved against it.
    """

    def __init__(self, input_data: dict[str, Any] | None = None):
        self._node_outputs: dict[str, dict[str, Any]] = {}
        self._input_data: dict[str, Any] = input_data or {}
        self._variables: dict[str, Any] = {}

    def set_input(self, data: dict[str, Any]) -> None:
        """Set the initial input data for the workflow."""
        self._input_data = data

    def get_input(self) -> dict[str, Any]:
        return self._input_data

    def set_node_output(self, node_id: str, output: dict[str, Any]) -> None:
        """Store the output of a completed node."""
        self._node_outputs[node_id] = output

    def get_node_output(self, node_id: str) -> dict[str, Any]:
        """Retrieve the output of a completed node."""
        return self._node_outputs.get(node_id, {})

    def set_variable(self, name: str, value: Any) -> None:
        """Set a workflow-level variable."""
        self._variables[name] = value

    def get_variable(self, name: str) -> Any:
        """Get a workflow-level variable."""
        return self._variables.get(name)

    def resolve(self, expression: str) -> Any:
        """Resolve template expressions in a string.

        Supported patterns:
          {{input.field}}          — workflow input data
          {{nodes.node_id.output}} — full output of a node
          {{nodes.node_id.output.field}} — specific field of a node output
          {{vars.name}}            — workflow variable
          literal value            — returned as-is

        Supports mixed templates like "Hello {{name}}, score is {{score}}".
        """
        # Single-variable case: entire expression is one {{...}}
        match = re.match(r"^\{\{(.+)\}\}$", expression.strip())
        if match:
            path = match.group(1).strip()
            resolved = self._resolve_path_string(path)
            return resolved if resolved is not None else expression

        # Check if the string contains any {{...}} patterns at all
        if not re.search(r"\{\{.+?\}\}", expression):
            return expression  # pure literal, return as-is

        # Mixed template: replace all {{...}} occurrences
        def _replace(m: re.Match) -> str:
            path = m.group(1).strip()
            val = self._resolve_path_string(path)
            return str(val) if val is not None else m.group(0)

        return re.sub(r"\{\{(.+?)\}\}", _replace, expression)

    def _resolve_path_string(self, path: str) -> Any:
        """Resolve a single variable path (without the {{ }} delimiters)."""
        if path.startswith("input."):
            key = path[6:]
            return self._resolve_path(self._input_data, key)

        if path.startswith("nodes."):
            parts = path[6:].split(".")
            if len(parts) >= 2 and parts[1] == "output":
                node_id = parts[0]
                output = self._node_outputs.get(node_id, {})
                if len(parts) > 2:
                    return self._resolve_path(output, ".".join(parts[2:]))
                return output

        if path.startswith("vars."):
            key = path[5:]
            return self._variables.get(key)

        return None  # unresolved

    def resolve_in_dict(self, data: dict[str, Any]) -> dict[str, Any]:
        """Resolve all template expressions in a dict."""
        resolved = {}
        for key, value in data.items():
            if isinstance(value, str):
                resolved[key] = self.resolve(value)
            elif isinstance(value, dict):
                resolved[key] = self.resolve_in_dict(value)
            elif isinstance(value, list):
                resolved[key] = [
                    self.resolve(item) if isinstance(item, str) else
                    self.resolve_in_dict(item) if isinstance(item, dict) else item
                    for item in value
                ]
            else:
                resolved[key] = value
        return resolved

    def _resolve_path(self, obj: Any, path: str) -> Any:
        """Resolve a dot-separated path against an object."""
        current = obj
        for part in path.split("."):
            if isinstance(current, dict):
                current = current.get(part)
            else:
                return None
            if current is None:
                return None
        return current

    def snapshot(self) -> dict[str, Any]:
        """Return a serializable snapshot of the context."""
        return {
            "input": self._input_data,
            "node_outputs": self._node_outputs,
            "variables": self._variables,
        }
