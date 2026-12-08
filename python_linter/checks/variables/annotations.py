# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/variables.py and pylint/checkers/utils.py. See NOTICE.

"""Type annotations: where they are, and the names used in string annotations and `# type:` comments."""
import ast

from ...astutils import FUNCTIONS
from .inference import first_qualified_name

LITERALS = frozenset({"typing.Literal", "typing.Annotated"})


def in_type_annotation_context(scopes, node):
    """True if the node is in a variable's, a parameter's or a return annotation."""
    current, parent = node, scopes.parent(node)
    while True:
        if isinstance(parent, ast.AnnAssign) and parent.annotation is current:
            return True
        if isinstance(parent, ast.arguments) and any(
                argument.annotation is current for argument in (*parent.posonlyargs, *parent.args, *parent.kwonlyargs,
                                                               parent.vararg, parent.kwarg) if argument):
            return True
        if isinstance(parent, FUNCTIONS) and parent.returns is current:
            return True
        current, parent = parent, scopes.parent(parent)
        if parent is None or isinstance(parent, ast.Module):
            return False


def string_annotation_names(scopes, node):
    """The names in a string annotation, such as "List[int]", unless it is in Literal[] or Annotated[]."""
    if not in_type_annotation_context(scopes, node):
        return ()
    parent = node.parent
    if isinstance(parent, ast.Tuple):
        parent = parent.parent
    if isinstance(parent, ast.Subscript) and first_qualified_name(scopes, parent.value) in LITERALS:
        return ()
    try:
        annotation = ast.parse(node.value).body[-1]
    except (SyntaxError, ValueError, IndexError):
        return ()
    return annotation_names(annotation.value) if isinstance(annotation, ast.Expr) else ()


def annotation_names(annotation):
    """The names Pylint takes from an annotation to count imports used only in annotations as used."""
    if isinstance(annotation, ast.Name):
        return {annotation.id}
    if isinstance(annotation, ast.Attribute):
        return annotation_names(annotation.value)
    if not isinstance(annotation, ast.Subscript):
        return set()
    value = annotation.value
    if isinstance(value, ast.Attribute) and isinstance(value.value, ast.Name) and value.value.id == "typing":
        return {"typing"}
    return {node.id for node in ast.walk(annotation) if isinstance(node, ast.Name)}


def type_comment_annotations(source):
    """The annotations written in `# type:` comments, which astroid reads and `ast` leaves out by default."""
    try:
        tree = ast.parse(source, type_comments=True)
    except (SyntaxError, ValueError):
        return []
    found = []
    for node in ast.walk(tree):
        comment = getattr(node, "type_comment", None)
        if not comment:
            continue
        try:
            if isinstance(node, FUNCTIONS):
                parsed = ast.parse(comment, mode="func_type")
                found.extend([*parsed.argtypes, parsed.returns])
            else:
                statements = ast.parse(comment).body
                if statements and isinstance(statements[0], ast.Expr):
                    found.append(statements[0].value)
        except (SyntaxError, ValueError):
            continue
    return found
