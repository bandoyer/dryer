"""Pick the forms each language compares.

Clojure compares every top-level list except `ns`, matching dry4clj. The other
languages compare the functions and methods crapper scores: bodies, not
signatures alone, and not callbacks nested inside another function. Rust test
code is skipped, by the rule in `rust_test_code`.
"""

from __future__ import annotations

from dryer.astnorm import normalize
from dryer.clojure_read import is_candidate_form, max_line, normalize as normalize_clj
from dryer.clojure_read import read_source
from dryer.model import Entry
from dryer.rust_test_code import is_test_item, is_test_only_file
from dryer.shape import fingerprints, node_count
from dryer.treesitter import child_of_type, descendants, end_line, parse, start_line

_TS_FUNCTION = {
    "function_declaration",
    "method_definition",
    "arrow_function",
    "function_expression",
}
_DEFINITION_PARENTS = {
    "variable_declarator",
    "public_field_definition",
    "property_definition",
}
_JS_FUNCTION = {
    "function_declaration",
    "generator_function_declaration",
    "method_definition",
    "arrow_function",
    "function_expression",
    "generator_function",
}
_JS_DEFINITION_PARENTS = {
    "variable_declarator",
    "field_definition",
    "export_statement",
}
# C# members, compared when they have a body.
_CSHARP_MEMBERS = {
    "method_declaration",
    "constructor_declaration",
    "destructor_declaration",
    "operator_declaration",
    "conversion_operator_declaration",
    "accessor_declaration",
    "property_declaration",
    "indexer_declaration",
}


def _grammar(path: str) -> str:
    if path.endswith(".tsx"):
        return "tsx"
    return "typescript"


def _has(node, *types: str) -> bool:
    return child_of_type(node, *types) is not None


def _inside(node, types: set[str]) -> bool:
    current = node.parent
    while current is not None:
        if current.type in types:
            return True
        current = current.parent
    return False


def _python_nested(node) -> bool:
    """A function inside another function. A class in between keeps the method."""

    current = node.parent
    while current is not None:
        if current.type == "class_definition":
            return False
        if current.type == "function_definition":
            return True
        current = current.parent
    return False


def _java_nodes(data: bytes, root) -> list:
    found = []
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type == "method_declaration":
            nested = _inside(
                node,
                {"method_declaration", "constructor_declaration", "lambda_expression"},
            )
            if _has(node, "block") and not nested:
                found.append(node)
            continue
        stack.extend(reversed(node.children))
    return found


def _go_nodes(data: bytes, root) -> list:
    found = []
    for node in descendants(root):
        if node.type in {"function_declaration", "method_declaration"} and _has(node, "block"):
            found.append(node)
    return found


def _python_nodes(data: bytes, root) -> list:
    found = []
    for node in descendants(root):
        if node.type == "function_definition" and not _python_nested(node):
            found.append(node)
    return found


def _ecma_nodes(
    root,
    enclosing: set[str],
    declarations: set[str],
    expressions: set[str],
    definition_parents: set[str],
    allow_top_assignment: bool = False,
) -> list:
    found = []
    for node in descendants(root):
        if node.type in declarations:
            if _has(node, "statement_block") and not _inside(node, enclosing):
                found.append(node)
        elif node.type in expressions:
            parent = _ecma_parent(node, enclosing, definition_parents, allow_top_assignment)
            if parent is not None:
                found.append(parent)
    return found


def _ecma_parent(
    node,
    enclosing: set[str],
    definition_parents: set[str],
    allow_top_assignment: bool,
):
    parent = node.parent
    if parent is None:
        return None
    if parent.type in definition_parents:
        candidate = parent
    elif (
        allow_top_assignment
        and parent.type == "assignment_expression"
        and parent.child_by_field_name("right") == node
        and parent.parent is not None
        and parent.parent.type == "expression_statement"
    ):
        candidate = parent
    else:
        return None
    if _inside(candidate, enclosing):
        return None
    return candidate


def _typescript_nodes(data: bytes, root) -> list:
    return _ecma_nodes(
        root,
        enclosing=_TS_FUNCTION,
        declarations={"function_declaration", "method_definition"},
        expressions={"arrow_function", "function_expression"},
        definition_parents=_DEFINITION_PARENTS,
    )


def _javascript_nodes(data: bytes, root) -> list:
    return _ecma_nodes(
        root,
        enclosing=_JS_FUNCTION,
        declarations={"function_declaration", "generator_function_declaration", "method_definition"},
        expressions={"arrow_function", "function_expression", "generator_function"},
        definition_parents=_JS_DEFINITION_PARENTS,
        allow_top_assignment=True,
    )


def _rust_nodes(data: bytes, root) -> list:
    found = []
    for node in descendants(root):
        if node.type != "function_item" or not _has(node, "block"):
            continue
        if node.parent is not None and node.parent.type == "block":
            continue
        if is_test_item(data, node):
            continue
        found.append(node)
    return found


def _csharp_nodes(data: bytes, root) -> list:
    """A property or indexer counts with its own `=>` body, otherwise by its
    accessors. Local functions and lambdas stay in the member that holds them."""

    found = []
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type in _CSHARP_MEMBERS and _has(node, "block", "arrow_expression_clause"):
            found.append(node)
            continue
        stack.extend(reversed(node.children))
    return found


_PICKERS = {
    "java": ("java", _java_nodes),
    "go": ("go", _go_nodes),
    "python": ("python", _python_nodes),
    "typescript": (_grammar, _typescript_nodes),
    "javascript": ("javascript", _javascript_nodes),
    "rust": ("rust", _rust_nodes),
    "csharp": ("csharp", _csharp_nodes),
}


def _tree_entries(language: str, source: str, path: str, file: str) -> list[Entry]:
    grammar_or_name, pick = _PICKERS[language]
    grammar = grammar_or_name(path) if callable(grammar_or_name) else grammar_or_name
    data, tree = parse(source, grammar)
    entries = []
    for node in pick(data, tree.root_node):
        normalized = normalize(node, data)
        if normalized is None:
            continue
        entries.append(
            Entry(
                language=language,
                file=file,
                start_line=start_line(node),
                end_line=end_line(node),
                offset=node.start_byte,
                nodes=node_count(normalized),
                fingerprints=fingerprints(normalized),
            )
        )
    return entries


def _clojure_entries(source: str, file: str) -> tuple[list[Entry], str | None]:
    forms, warning = read_source(source)
    entries = []
    for form in forms:
        if not is_candidate_form(form):
            continue
        normalized = normalize_clj(form)
        entries.append(
            Entry(
                language="clojure",
                file=file,
                start_line=form.line,
                end_line=max_line(form),
                offset=form.offset,
                nodes=node_count(normalized),
                fingerprints=fingerprints(normalized),
            )
        )
    return entries, warning


def entries_in_source(language: str, source: str, path: str, file: str) -> tuple[list[Entry], str | None]:
    if language == "clojure":
        return _clojure_entries(source, file)
    if language not in _PICKERS:
        return [], None
    if language == "rust" and is_test_only_file(path):
        return [], None
    return _tree_entries(language, source, path, file), None
