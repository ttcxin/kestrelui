"""Keep the platform guide in sync with keyed environment reads."""

import ast
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[2]
ENVIRON = {"os.environ", "os.environb"}
GETENV = {"os.getenv", "os.getenvb"}


def _environment_key(node, names):
    if isinstance(node, ast.Call):
        getter = ast.unparse(node.func)
        mapping, _, method = getter.rpartition(".")
        if (names.get(getter, getter) in GETENV
                or (names.get(mapping, mapping) in ENVIRON and method in {"get", "pop", "setdefault"})):
            return node.args[0] if node.args else next(
                (arg.value for arg in node.keywords if arg.arg == "key"), node)
    if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load):
        mapping = ast.unparse(node.value)
        if names.get(mapping, mapping) in ENVIRON:
            return node.slice
    if isinstance(node, ast.Compare):
        for left, op, right in zip([node.left, *node.comparators], node.ops, node.comparators):
            mapping = ast.unparse(right)
            if isinstance(op, (ast.In, ast.NotIn)) and names.get(mapping, mapping) in ENVIRON:
                return left


def _key_sources(path, nodes, key):
    # Follow the two indirect reads to the literals that supply their keys.
    match path, ast.unparse(key):
        case "core/paths.py", "variable":
            return [node.args[0] for node in nodes if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name) and node.func.id == "absolute_env"]
        case "core/settings.py", "variable":
            return [node.value for node in nodes if isinstance(node, ast.Assign)
                    and any(isinstance(target, ast.Name) and target.id == "variable"
                            for target in node.targets)]
        case _:
            return [key]


def _literal_keys(node):
    if isinstance(node, ast.IfExp):
        yield from _literal_keys(node.body)
        yield from _literal_keys(node.orelse)
    elif isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)):
        yield node.value.decode("ascii") if isinstance(node.value, bytes) else node.value
    else:
        raise ValueError(ast.unparse(node))


def test_environment_reads_are_listed_in_platform_guide():
    guide = (ROOT / "docs/PLATFORMS.md").read_text(encoding="utf-8")
    _, heading, section = guide.partition("\n## Environment variables\n")
    assert heading, "PLATFORMS.md needs an Environment variables section"
    table = section.split("\n## ", 1)[0]
    documented = set(re.findall(r"^\| `([^`]+)` \|", table, re.MULTILINE))

    source = ROOT / "src/kestrelui"
    problems = []
    for path in sorted(source.rglob("*.py")):
        relative = path.relative_to(source).as_posix()
        nodes = list(ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))))
        names = {"os": "os"}
        for node in nodes:
            if isinstance(node, ast.Import):
                names.update((alias.asname, "os") for alias in node.names if alias.name == "os" and alias.asname)
            if isinstance(node, ast.ImportFrom) and node.module == "os":
                names.update((alias.asname or alias.name, f"os.{alias.name}") for alias in node.names)
        for name, qualified in list(names.items()):
            if qualified == "os":
                names.update((f"{name}.{attribute}", f"os.{attribute}")
                             for attribute in ("environ", "environb", "getenv", "getenvb"))
        for node in nodes:
            if isinstance(node, ast.Assign):
                value = names.get(ast.unparse(node.value))
                if value in ENVIRON | GETENV:
                    names.update((target.id, value) for target in node.targets if isinstance(target, ast.Name))

        for node in nodes:
            key = _environment_key(node, names)
            if key is None:
                continue
            location = f"{relative}:{node.lineno}"
            sources = _key_sources(relative, nodes, key)
            try:
                keys = {name for expression in sources for name in _literal_keys(expression)}
            except ValueError as error:
                problems.append(f"{location}: cannot resolve environment key {error}")
                continue
            if not keys:
                problems.append(f"{location}: no environment keys resolved")
            for name in sorted(keys - documented):
                problems.append(f"{location}: {name} is missing from the Environment variables table")

    assert not problems, "\n".join(problems)
