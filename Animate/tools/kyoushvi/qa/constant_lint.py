# Author: Kyoushvi (fork of Gacha Setup). License: GPL-3.0-or-later.
"""Find test assertions built from the MAX_* or PRESETS constants of the code under test (ROADMAP-10 P0-10, ENG-01).

A check like ``bend <= sway_spring.MAX_SPRING_ANGLE + 0.5`` passes as long as the code clamps to its own constant:
it restates the code instead of measuring the result. This lint reads a test file with ``ast`` and reports every
assertion whose compared value comes from such a constant.

What counts
- Constants: names ``MAX_*`` or ``*PRESETS`` reached through a module of the add-on (``setup_wizard``...), either
  as ``module.MAX_X`` (any import alias) or imported by name.
- Assertions: the second argument of ``check(name, ok, ...)`` and ``gate.check(name, ok, ...)`` (the Blender test
  convention), ``assert ...``, and the arguments of ``self.assert*(...)``.
- Built from: the constant is an operand of a comparison in the assertion, or an argument of a comparison helper
  (close, same..., approx..., isclose...), or of ``self.assertEqual``-like calls. Values follow assignments
  (``limit = mod.MAX_X * 2`` taints ``limit``) through plain expressions and copies (dict, list, round, min, ...),
  but not through other calls: ``count = bake(..., *mod.PRESETS["SOFT"])`` is an outcome measured with a preset as
  input, which is fine. Loop variables over a constant are inputs too (``for name in mod.PRESETS``).

Pure Python (ast), no bpy.
"""
import ast
import re
from dataclasses import dataclass
from pathlib import Path

CONSTANT = re.compile(r"^(MAX_[A-Z0-9_]*|[A-Z0-9_]*PRESETS)$")
PACKAGE = "setup_wizard"
# Calls that pass their argument's value on (a copy or a plain transformation).
TRANSPARENT = {"dict", "list", "tuple", "set", "frozenset", "sorted", "reversed", "float", "int", "abs", "round",
               "min", "max", "sum", "len", "degrees", "radians", "copy", "deepcopy", "items", "values", "keys",
               "get", "all", "any"}
COMPARATOR = re.compile(r"^(close|isclose|allclose|same\w*|approx\w*|near\w*|equal\w*|almost\w*|match\w*)$")
ASSERT_METHOD = re.compile(r"^assert[A-Z]\w*$")
LOADERS = {"module_from_spec", "import_module", "load_module", "load_source"}


@dataclass(frozen=True)
class Violation:
    path: str
    line: int
    constants: tuple
    label: str

    @property
    def name(self):
        """Stable check name for the expected-red registry: file, constants and the check's own label."""
        return "lint %s uses %s in '%s'" % (Path(self.path).name, ",".join(self.constants), self.label)


def _call_name(node):
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return ""


class _Scan:
    def __init__(self, tree):
        self.modules = set()     # names bound to add-on modules (or the package)
        self.constants = set()   # constant names imported directly from the add-on
        self.tainted = {}        # variable name -> constants it carries
        self._imports(tree)
        self._propagate(tree)

    # ---- imports
    def _imports(self, tree):
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == PACKAGE or alias.name.startswith(PACKAGE + "."):
                        self.modules.add(alias.asname or alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module and (
                    node.module == PACKAGE or node.module.startswith(PACKAGE + ".")):
                for alias in node.names:
                    bound = alias.asname or alias.name
                    if CONSTANT.match(alias.name):
                        self.constants.add(bound)
                    else:
                        self.modules.add(bound)
            elif (isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
                  and _call_name(node.value) in LOADERS):
                # a module loaded from its file (tests that run without Blender): ease = module_from_spec(spec)
                for target in node.targets:
                    self.modules.update(self._names(target))

    # ---- what an expression carries
    def carried(self, node):
        """Constants whose value flows into `node`'s value."""
        found = set()
        if isinstance(node, ast.Attribute):
            if CONSTANT.match(node.attr) and self._from_module(node.value):
                found.add(node.attr)
            found |= self.carried(node.value)
        elif isinstance(node, ast.Name):
            if node.id in self.constants:
                found.add(node.id)
            found |= self.tainted.get(node.id, set())
        elif isinstance(node, ast.Call):
            name = _call_name(node)
            if name in TRANSPARENT or COMPARATOR.match(name):
                for arg in list(node.args) + [keyword.value for keyword in node.keywords]:
                    found |= self.carried(arg.value if isinstance(arg, ast.Starred) else arg)
                if isinstance(node.func, ast.Attribute):   # mod.PRESETS.get(...), tainted.items()
                    found |= self.carried(node.func.value)
        elif isinstance(node, (ast.Lambda, ast.Constant)):
            return found
        elif isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            parts = [node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]
            for part in parts:
                found |= self.carried(part)
        else:
            for child in ast.iter_child_nodes(node):
                if isinstance(child, ast.expr):
                    found |= self.carried(child)
        return found

    def _from_module(self, node):
        root = node
        while isinstance(root, ast.Attribute):
            root = root.value
        return isinstance(root, ast.Name) and root.id in self.modules

    # ---- assignments
    @staticmethod
    def _names(target):
        if isinstance(target, ast.Name):
            return [target.id]
        if isinstance(target, (ast.Tuple, ast.List)):
            return [name for element in target.elts for name in _Scan._names(element)]
        if isinstance(target, ast.Starred):
            return _Scan._names(target.value)
        return []

    def _propagate(self, tree):
        assignments = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                assignments.extend((target, node.value) for target in node.targets)
            elif isinstance(node, (ast.AnnAssign, ast.AugAssign, ast.NamedExpr)) and node.value is not None:
                assignments.append((node.target, node.value))
        changed = True
        while changed:
            changed = False
            for target, value in assignments:
                carried = self.carried(value)
                if not carried:
                    continue
                for name in self._names(target):
                    before = self.tainted.get(name, set())
                    if not carried <= before:
                        self.tainted[name] = before | carried
                        changed = True

    # ---- assertions
    def compared(self, node):
        """Constants used as compared values anywhere inside an assertion expression."""
        found = set()
        for child in ast.walk(node):
            if isinstance(child, ast.Compare):
                for operand in [child.left] + list(child.comparators):
                    found |= self.carried(operand)
            elif isinstance(child, ast.Call) and COMPARATOR.match(_call_name(child)):
                for arg in list(child.args) + [keyword.value for keyword in child.keywords]:
                    found |= self.carried(arg)
        return found


def _label(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(part.value if isinstance(part, ast.Constant) else "*" for part in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod) and isinstance(node.left, ast.Constant):
        return re.sub(r"%[-+ #0]*\d*(?:\.\d+)?[sdifr]", "*", str(node.left.value))
    return ""


def scan_source(source, path="<test>"):
    """[Violation] in one test file's source."""
    tree = ast.parse(source, filename=str(path))
    scan = _Scan(tree)
    if not scan.modules and not scan.constants:
        return []
    found = []
    for node in ast.walk(tree):
        assertion, label = None, ""
        if isinstance(node, ast.Call) and _call_name(node) == "check" and len(node.args) + len(node.keywords) >= 2:
            # check(name, ok, ...) and gate.check(name, ok, ...) (qa/expected_red.Gate)
            ok = node.args[1] if len(node.args) > 1 else next(
                (k.value for k in node.keywords if k.arg in ("ok", "passed", "condition")), None)
            assertion, label = ok, _label(node.args[0]) if node.args else ""
        elif isinstance(node, ast.Assert):
            assertion = node.test
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and ASSERT_METHOD.match(
                node.func.attr):
            constants = set()
            for arg in node.args[:2]:
                constants |= scan.carried(arg)
            for arg in node.args:
                constants |= scan.compared(arg)
            if constants:
                found.append(Violation(str(path), node.lineno, tuple(sorted(constants)), "line %d" % node.lineno))
            continue
        if assertion is None:
            continue
        constants = scan.compared(assertion)
        if constants:
            found.append(Violation(str(path), node.lineno, tuple(sorted(constants)),
                                   (label or "line %d" % node.lineno)[:80]))
    return sorted(found, key=lambda v: (v.path, v.line))


def scan_files(paths):
    """[Violation] over several files (a file that does not parse is reported as a SyntaxError by the caller)."""
    found = []
    for path in paths:
        found.extend(scan_source(Path(path).read_text(encoding="utf-8"), path))
    return found
