"""
Tests for the Python tree-sitter parser.
"""
from __future__ import annotations

import pytest
from server.indexer.parser import PythonParser, CodeChunk


@pytest.fixture
def parser() -> PythonParser:
    return PythonParser()


SAMPLE_CODE = '''
import os
from pathlib import Path
from collections import defaultdict


class UserManager:
    """Manages user accounts in the system."""

    def __init__(self, db_url: str) -> None:
        """Initialize with database URL."""
        self.db_url = db_url
        self._cache: dict = {}

    def get_user(self, user_id: int) -> dict | None:
        """Retrieve a user by ID.

        Args:
            user_id: The unique user identifier.

        Returns:
            User dict or None if not found.
        """
        if user_id in self._cache:
            return self._cache[user_id]
        return None

    def create_user(self, name: str, email: str) -> dict:
        """Create a new user account."""
        user = {"id": len(self._cache) + 1, "name": name, "email": email}
        self._cache[user["id"]] = user
        return user


def compute_hash(data: bytes, algorithm: str = "sha256") -> str:
    """Compute a cryptographic hash of the given bytes."""
    import hashlib
    h = hashlib.new(algorithm)
    h.update(data)
    return h.hexdigest()


def _internal_helper(value: int) -> bool:
    """Private helper — checks if value is positive."""
    return value > 0
'''


class TestPythonParser:
    def test_parse_functions(self, parser: PythonParser) -> None:
        result = parser.parse_source(SAMPLE_CODE)
        assert result.error is None
        func_names = {c.name for c in result.chunks if c.chunk_type == "function"}
        assert "compute_hash" in func_names
        assert "_internal_helper" in func_names

    def test_parse_methods(self, parser: PythonParser) -> None:
        result = parser.parse_source(SAMPLE_CODE)
        method_names = {c.name for c in result.chunks if c.chunk_type == "method"}
        assert "get_user" in method_names
        assert "create_user" in method_names
        assert "__init__" in method_names

    def test_parse_class(self, parser: PythonParser) -> None:
        result = parser.parse_source(SAMPLE_CODE)
        class_chunks = [c for c in result.chunks if c.chunk_type == "class"]
        assert len(class_chunks) == 1
        assert class_chunks[0].name == "UserManager"

    def test_docstring_extraction(self, parser: PythonParser) -> None:
        result = parser.parse_source(SAMPLE_CODE)
        get_user = next(c for c in result.chunks if c.name == "get_user")
        assert "Retrieve a user by ID" in get_user.docstring

    def test_parameters_extraction(self, parser: PythonParser) -> None:
        result = parser.parse_source(SAMPLE_CODE)
        create_user = next(c for c in result.chunks if c.name == "create_user")
        assert "name" in create_user.parameters
        assert "email" in create_user.parameters
        assert "self" not in create_user.parameters  # self filtered out

    def test_import_extraction(self, parser: PythonParser) -> None:
        result = parser.parse_source(SAMPLE_CODE)
        assert result.error is None
        module_names = {imp.module for imp in result.imports}
        assert "os" in module_names
        assert "pathlib" in module_names
        assert "collections" in module_names

    def test_parent_class_attribution(self, parser: PythonParser) -> None:
        result = parser.parse_source(SAMPLE_CODE)
        get_user = next(c for c in result.chunks if c.name == "get_user")
        assert get_user.parent_class == "UserManager"

    def test_chunk_id_unique(self, parser: PythonParser) -> None:
        result = parser.parse_source(SAMPLE_CODE)
        ids = [c.chunk_id for c in result.chunks]
        assert len(ids) == len(set(ids)), "Chunk IDs should be unique"

    def test_line_numbers(self, parser: PythonParser) -> None:
        result = parser.parse_source(SAMPLE_CODE)
        compute = next(c for c in result.chunks if c.name == "compute_hash")
        assert compute.start_line > 0
        assert compute.end_line >= compute.start_line

    def test_empty_file(self, parser: PythonParser) -> None:
        result = parser.parse_source("")
        assert result.error is None
        assert result.chunks == []
        assert result.imports == []

    def test_syntax_error_graceful(self, parser: PythonParser) -> None:
        # Parser should not crash on broken syntax
        broken = "def foo(\n    # unclosed"
        result = parser.parse_source(broken)
        # No exception raised — may return empty chunks or partial parse
        assert isinstance(result.chunks, list)

    def test_signature_property(self, parser: PythonParser) -> None:
        result = parser.parse_source(SAMPLE_CODE)
        compute = next(c for c in result.chunks if c.name == "compute_hash")
        assert "compute_hash" in compute.signature
        assert "data" in compute.signature

    def test_embedding_text_property(self, parser: PythonParser) -> None:
        result = parser.parse_source(SAMPLE_CODE)
        chunk = result.chunks[0]
        assert chunk.name in chunk.embedding_text
        assert len(chunk.embedding_text) > 10

    def test_bm25_document_includes_docstring(self, parser: PythonParser) -> None:
        result = parser.parse_source(SAMPLE_CODE)
        compute = next(c for c in result.chunks if c.name == "compute_hash")
        assert "cryptographic" in compute.bm25_document
