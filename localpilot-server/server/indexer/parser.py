"""
LocalPilot — tree-sitter Python code parser.

Parses Python source files and extracts structured code chunks:
  - Function definitions (with docstrings, parameters, line ranges)
  - Class definitions (with docstrings)
  - Import statements (for dependency resolution)

Uses tree-sitter for robust, language-aware parsing — handles
incomplete or syntactically unusual code gracefully.
Tree traversal uses direct node walking (compatible with tree-sitter ≥0.22).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import tree_sitter_python as tspython
from tree_sitter import Language, Node, Parser

logger = logging.getLogger(__name__)

# ── Language setup (singleton) ────────────────────────────────────────────────
_PY_LANGUAGE: Language | None = None
_PARSER: Parser | None = None


def _get_parser() -> Parser:
    global _PY_LANGUAGE, _PARSER
    if _PARSER is None:
        _PY_LANGUAGE = Language(tspython.language())
        _PARSER = Parser(_PY_LANGUAGE)
    return _PARSER


# ── Data models ───────────────────────────────────────────────────────────────

@dataclass
class CodeChunk:
    """A parsed unit of code extracted from a source file."""

    chunk_id: str            # deterministic: "{file_path}::{type}::{name}::{start_line}"
    file_path: str           # absolute path to source file
    name: str                # function/class name
    chunk_type: str          # "function" | "class" | "method"
    body: str                # full source text of the chunk
    docstring: str           # extracted docstring (empty string if none)
    start_line: int          # 1-indexed
    end_line: int            # 1-indexed
    parent_class: str = ""   # non-empty for methods
    parameters: list[str] = field(default_factory=list)  # param names

    @property
    def signature(self) -> str:
        params = ", ".join(self.parameters)
        prefix = f"{self.parent_class}." if self.parent_class else ""
        return f"def {prefix}{self.name}({params})"

    @property
    def bm25_document(self) -> str:
        parts = [self.signature]
        if self.docstring:
            parts.append(self.docstring)
        return "\n".join(parts)

    @property
    def embedding_text(self) -> str:
        return f"# {self.signature}\n{self.body}"


@dataclass
class ImportInfo:
    """Represents an import statement in a Python file."""

    module: str          # e.g., "os.path", "collections"
    names: list[str]     # imported names (empty for "import module")
    is_from: bool        # True for "from X import Y"
    line: int


@dataclass
class ParsedFile:
    """Result of parsing a single Python source file."""

    file_path: str
    chunks: list[CodeChunk]
    imports: list[ImportInfo]
    error: str | None = None


# ── Tree traversal helpers ────────────────────────────────────────────────────

def _node_text(node: Node, source: bytes) -> str:
    return source[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def _child_by_field(node: Node, field_name: str) -> Node | None:
    """Get first child with a given field name."""
    return node.child_by_field_name(field_name)


def _children_of_type(node: Node, *types: str) -> list[Node]:
    """Get all direct children of the given types."""
    return [c for c in node.children if c.type in types]


def _extract_docstring(body_node: Node, source: bytes) -> str:
    """Extract the first string literal from a function/class body as docstring."""
    for child in body_node.children:
        if child.type == "expression_statement":
            for gc in child.children:
                if gc.type in ("string", "concatenated_string"):
                    raw = _node_text(gc, source)
                    for q in ('"""', "'''", '"', "'"):
                        if raw.startswith(q) and raw.endswith(q) and len(raw) > 2 * len(q):
                            return raw[len(q):-len(q)].strip()
                    return raw.strip("\"'").strip()
        elif child.type not in ("comment", "newline", "indent", "dedent"):
            break
    return ""


def _extract_parameters(params_node: Node, source: bytes) -> list[str]:
    """Extract parameter names from a function's parameter list node."""
    params: list[str] = []
    for child in params_node.children:
        if child.type == "identifier":
            name = _node_text(child, source)
            if name != "self":
                params.append(name)
        elif child.type in (
            "typed_parameter", "default_parameter",
            "typed_default_parameter", "list_splat_pattern",
            "dictionary_splat_pattern",
        ):
            for sub in child.children:
                if sub.type == "identifier":
                    name = _node_text(sub, source)
                    if name != "self":
                        params.append(name)
                        break
    return params


def _collect_nodes_by_type(root: Node, node_types: set[str]) -> list[Node]:
    """Walk the tree and collect all nodes of the given types (DFS)."""
    results: list[Node] = []
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type in node_types:
            results.append(node)
        # Always descend — functions can be nested in classes
        stack.extend(reversed(node.children))
    return results


# ── Public API ────────────────────────────────────────────────────────────────

class PythonParser:
    """Parses Python source files using tree-sitter and extracts CodeChunks."""

    def __init__(self) -> None:
        self._parser = _get_parser()

    def parse_file(self, file_path: str | Path) -> ParsedFile:
        """Parse a Python source file and return all extracted chunks and imports."""
        path = Path(file_path)
        if not path.exists():
            return ParsedFile(file_path=str(file_path), chunks=[], imports=[],
                              error=f"File not found: {file_path}")
        if path.suffix != ".py":
            return ParsedFile(file_path=str(file_path), chunks=[], imports=[],
                              error="Not a Python file")
        try:
            source = path.read_bytes()
        except OSError as e:
            return ParsedFile(file_path=str(file_path), chunks=[], imports=[], error=str(e))
        return self._parse_bytes(source, str(path))

    def parse_source(self, source_code: str, file_path: str = "<buffer>") -> ParsedFile:
        """Parse Python source from a string."""
        return self._parse_bytes(source_code.encode("utf-8"), file_path)

    def _parse_bytes(self, source: bytes, file_path: str) -> ParsedFile:
        try:
            tree = self._parser.parse(source)
        except Exception as e:  # noqa: BLE001
            logger.warning("tree-sitter parse error for %s: %s", file_path, e)
            return ParsedFile(file_path=file_path, chunks=[], imports=[], error=str(e))

        root = tree.root_node
        chunks = self._extract_chunks(root, source, file_path)
        imports = self._extract_imports(root, source)
        return ParsedFile(file_path=file_path, chunks=chunks, imports=imports)

    # ── Chunk extraction ──────────────────────────────────────────────────────

    def _extract_chunks(
        self, root: Node, source: bytes, file_path: str
    ) -> list[CodeChunk]:
        chunks: list[CodeChunk] = []

        # ── Pass 1: collect class ranges for method attribution ────────────
        class_nodes = _collect_nodes_by_type(root, {"class_definition"})
        class_ranges: list[tuple[int, int, str]] = []

        for class_node in class_nodes:
            name_node = _child_by_field(class_node, "name")
            if name_node is None:
                continue
            class_name = _node_text(name_node, source)
            body_node = _child_by_field(class_node, "body")
            docstring = _extract_docstring(body_node, source) if body_node else ""
            class_body = _node_text(class_node, source)
            start_line = class_node.start_point[0] + 1
            end_line = class_node.end_point[0] + 1
            chunk_id = f"{file_path}::class::{class_name}::{start_line}"
            chunks.append(CodeChunk(
                chunk_id=chunk_id, file_path=file_path, name=class_name,
                chunk_type="class", body=class_body, docstring=docstring,
                start_line=start_line, end_line=end_line,
            ))
            class_ranges.append((class_node.start_byte, class_node.end_byte, class_name))

        # ── Pass 2: extract functions and methods ──────────────────────────
        func_nodes = _collect_nodes_by_type(root, {"function_definition"})

        for func_node in func_nodes:
            name_node = _child_by_field(func_node, "name")
            if name_node is None:
                continue
            func_name = _node_text(name_node, source)

            params_node = _child_by_field(func_node, "parameters")
            parameters = _extract_parameters(params_node, source) if params_node else []

            body_node = _child_by_field(func_node, "body")
            docstring = _extract_docstring(body_node, source) if body_node else ""

            func_body = _node_text(func_node, source)
            start_line = func_node.start_point[0] + 1
            end_line = func_node.end_point[0] + 1

            # Determine parent class
            parent_class = ""
            for cls_start, cls_end, cls_name in class_ranges:
                if cls_start <= func_node.start_byte <= cls_end:
                    parent_class = cls_name
                    break

            chunk_type = "method" if parent_class else "function"
            chunk_id = f"{file_path}::{chunk_type}::{parent_class}.{func_name}::{start_line}"

            chunks.append(CodeChunk(
                chunk_id=chunk_id, file_path=file_path, name=func_name,
                chunk_type=chunk_type, body=func_body, docstring=docstring,
                start_line=start_line, end_line=end_line,
                parent_class=parent_class, parameters=parameters,
            ))

        return chunks

    # ── Import extraction ─────────────────────────────────────────────────────

    def _extract_imports(self, root: Node, source: bytes) -> list[ImportInfo]:
        imports: list[ImportInfo] = []
        import_nodes = _collect_nodes_by_type(
            root, {"import_statement", "import_from_statement"}
        )
        for node in import_nodes:
            if node.type == "import_statement":
                # "import os" or "import os, sys"
                for child in node.children:
                    if child.type == "dotted_name":
                        imports.append(ImportInfo(
                            module=_node_text(child, source),
                            names=[],
                            is_from=False,
                            line=node.start_point[0] + 1,
                        ))
                    elif child.type == "aliased_import":
                        name_node = _child_by_field(child, "name")
                        if name_node:
                            imports.append(ImportInfo(
                                module=_node_text(name_node, source),
                                names=[],
                                is_from=False,
                                line=node.start_point[0] + 1,
                            ))
            elif node.type == "import_from_statement":
                # "from X import Y, Z"
                module_node = _child_by_field(node, "module_name") or node.child_by_field_name("name")
                # Fallback: find first dotted_name
                if module_node is None:
                    for child in node.children:
                        if child.type == "dotted_name":
                            module_node = child
                            break
                if module_node is None:
                    continue
                module = _node_text(module_node, source)
                # Extract imported names from text (most robust approach)
                raw = _node_text(node, source)
                names: list[str] = []
                if " import " in raw:
                    names_part = raw.split(" import ", 1)[1].strip()
                    if names_part != "*":
                        names = [
                            n.strip().split(" as ")[0].strip()
                            for n in names_part.split(",")
                            if n.strip()
                        ]
                imports.append(ImportInfo(
                    module=module, names=names, is_from=True,
                    line=node.start_point[0] + 1,
                ))
        return imports
