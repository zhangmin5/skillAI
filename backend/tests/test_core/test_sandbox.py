"""Tests for the hardened sandbox (src.core.sandbox)."""

import pytest

from src.core.sandbox import run_sandboxed_code


# ── happy path ────────────────────────────────────────────────

class TestAllowedOperations:
    """Basic math, string and list operations should work."""

    def test_math(self):
        code = "result = {'val': 2 + 3 * 4}"
        assert run_sandboxed_code(code, {}) == {"val": 14}

    def test_string_ops(self):
        code = "result = {'upper': 'hello'.upper(), 'split': 'a,b'.split(',')}"
        out = run_sandboxed_code(code, {})
        assert out["upper"] == "HELLO"
        assert out["split"] == ["a", "b"]

    def test_list_comprehension(self):
        code = "result = {'squares': [x**2 for x in range(5)]}"
        assert run_sandboxed_code(code, {}) == {"squares": [0, 1, 4, 9, 16]}

    def test_input_data(self):
        code = "result = {'doubled': [x*2 for x in input_data['nums']]}"
        assert run_sandboxed_code(code, {"nums": [1, 2, 3]}) == {"doubled": [2, 4, 6]}

    def test_json_helpers(self):
        code = (
            "data = json_loads('{\"a\":1}')\n"
            "result = {'data': data, 'dumped': json_dumps(data)}"
        )
        out = run_sandboxed_code(code, {})
        assert out["data"] == {"a": 1}
        assert '"a"' in out["dumped"]


# ── blocked constructs ────────────────────────────────────────

class TestImportBlocked:
    def test_import_os(self):
        with pytest.raises(ValueError, match="forbidden|import"):
            run_sandboxed_code("import os\nresult = {}", {})

    def test_import_from(self):
        with pytest.raises(ValueError, match="forbidden|import"):
            run_sandboxed_code("from os import path\nresult = {}", {})


class TestDunderClassBlocked:
    def test_dunder_class(self):
        with pytest.raises(ValueError, match="(?i)forbidden"):
            run_sandboxed_code("x = 'hi'\nresult = x.__class__\n", {})


class TestSubclassesBlocked:
    def test_type_subclasses(self):
        with pytest.raises(ValueError, match="(?i)forbidden"):
            run_sandboxed_code("result = type.__subclasses__()\n", {})


class TestGetattrBlocked:
    def test_getattr(self):
        with pytest.raises(ValueError, match="(?i)forbidden"):
            run_sandboxed_code("result = getattr(str, 'upper')\n", {})


class TestGlobalsBlocked:
    def test_globals_access(self):
        with pytest.raises(ValueError, match="(?i)forbidden"):
            run_sandboxed_code("result = __globals__\n", {})


class TestNestedSandboxEscape:
    """The classic __class__.__bases__[0].__subclasses__() chain."""

    def test_full_chain(self):
        code = (
            "result = ().__class__.__bases__[0].__subclasses__()\n"
        )
        with pytest.raises(ValueError, match="(?i)forbidden"):
            run_sandboxed_code(code, {})
