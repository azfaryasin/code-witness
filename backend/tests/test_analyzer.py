from app.analyzers.python import affected, analyze


def test_symbols_calls_and_revision_identity():
    source = b"def helper():\n    return 1\n\nclass A:\n    def run(self):\n        helper()\n        self.dynamic()\n"
    result = analyze("repo", "a" * 40, "a.py", source)
    assert [s.qualified_name for s in result.symbols] == ["helper", "A", "A.run"]
    assert result.calls[0].target == result.symbols[0].key
    assert result.unknown_calls == ["A.run:7:self.dynamic"]
    assert affected(result, [(6, 6)])[0].qualified_name == "A.run"
    other = analyze("repo", "b" * 40, "a.py", source)
    assert other.symbols[0].key != result.symbols[0].key


def test_syntax_errors_are_data():
    result = analyze("r", "a" * 40, "bad.py", b"def invalid(:")
    assert result.warnings and not result.symbols


def test_shadowed_calls_are_not_resolved():
    result = analyze("r", "a" * 40, "a.py", b"def helper(): pass\ndef run(helper):\n    helper()\n")
    assert not result.calls
    assert result.unknown_calls


def test_decorators_and_deleted_ranges():
    result = analyze("r", "a" * 40, "a.py", b"@decorator\ndef run():\n    pass\n")
    assert affected(result, [(1, 1)])[0].qualified_name == "run"
    assert not affected(result, [])
