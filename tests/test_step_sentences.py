import ast
import re
from pathlib import Path

ROOT = Path(__file__).parents[1]


def fixed_values(source: str) -> list[str]:
    """Step sentences with a number in their fixed text, which the step's code would have to repeat."""
    decorators = [
        decorator
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.FunctionDef)
        for decorator in node.decorator_list
        if isinstance(decorator, ast.Call) and getattr(decorator.func, 'id', '') in ('given', 'when', 'then')
    ]
    sentences = [n.value for d in decorators for n in ast.walk(d.args[0]) if isinstance(n, ast.Constant)]
    return [s for s in sentences if re.search(r'\d', re.sub(r'{.*?}', '', s))]


def test_a_number_in_a_step_is_a_parameter():
    steps = {
        path: fixed_values(path.read_text())
        for tests in ('tests', 'templates/tests')
        for path in (ROOT / tests).rglob('*.py')
    }
    assert not {str(path.relative_to(ROOT)): found for path, found in steps.items() if found}


def test_a_number_in_fixed_text_is_found():
    assert fixed_values("@then('limited to 3 files')\ndef f(): ...") == ['limited to 3 files']
    assert fixed_values("@then(parsers.parse('limited to {n:d} files'))\ndef f(n): ...") == []
