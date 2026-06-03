"""Static audit: syntax check + AST scan for stubs/dead-code signals."""
import ast, os, sys

ROOT = "resoencoder"
syntax_errors = []
stub_funcs = []      # empty body / only pass / only docstring / NotImplementedError
todo_hits = []
files = []
for dp, dn, fn in os.walk(ROOT):
    if "__pycache__" in dp:
        continue
    for f in fn:
        if f.endswith(".py"):
            files.append(os.path.join(dp, f))

defined_funcs = {}   # name -> [paths]
called_names = set()

for path in files:
    try:
        src = open(path, encoding="utf-8").read()
    except Exception as e:
        syntax_errors.append((path, 0, f"READ ERROR: {e}"))
        continue
    # TODO/FIXME scan
    for i, line in enumerate(src.splitlines(), 1):
        low = line.lower()
        if any(m in low for m in ("todo", "fixme", "xxx", "hack", "stub", "not implemented", "placeholder")):
            todo_hits.append((path, i, line.strip()[:100]))
    try:
        tree = ast.parse(src, filename=path)
    except SyntaxError as e:
        syntax_errors.append((path, e.lineno, e.msg))
        continue
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defined_funcs.setdefault(node.name, []).append(f"{path}:{node.lineno}")
            body = node.body
            # strip leading docstring
            b = body
            if b and isinstance(b[0], ast.Expr) and isinstance(getattr(b[0], "value", None), ast.Constant) and isinstance(b[0].value.value, str):
                b = b[1:]
            is_stub = False
            reason = ""
            if not b:
                is_stub = True; reason = "empty body"
            elif all(isinstance(s, ast.Pass) for s in b):
                is_stub = True; reason = "only pass"
            elif len(b) == 1 and isinstance(b[0], ast.Raise):
                rexc = b[0].exc
                rname = ""
                if isinstance(rexc, ast.Call) and isinstance(rexc.func, ast.Name):
                    rname = rexc.func.id
                elif isinstance(rexc, ast.Name):
                    rname = rexc.id
                if rname == "NotImplementedError":
                    is_stub = True; reason = "raises NotImplementedError"
            elif len(b) == 1 and isinstance(b[0], ast.Expr) and isinstance(getattr(b[0],"value",None), ast.Constant) and b[0].value.value is Ellipsis:
                is_stub = True; reason = "only ..."
            if is_stub:
                stub_funcs.append((f"{path}:{node.lineno}", node.name, reason))
        elif isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name):
                called_names.add(f.id)
            elif isinstance(f, ast.Attribute):
                called_names.add(f.attr)

print("="*70)
print("SYNTAX / PARSE ERRORS:", len(syntax_errors))
for p, ln, msg in syntax_errors:
    print(f"  [SYNTAX] {p}:{ln}  {msg}")

print("="*70)
print("STUB / EMPTY FUNCTIONS:", len(stub_funcs))
for loc, name, reason in stub_funcs:
    print(f"  [STUB] {loc}  def {name}()  -> {reason}")

print("="*70)
print("TODO/FIXME/PLACEHOLDER markers:", len(todo_hits))
for p, i, line in todo_hits[:60]:
    print(f"  [MARK] {p}:{i}  {line}")

print("="*70)
# Functions defined but whose name is never used as a call anywhere (rough dead-code signal)
never_called = []
DUNDER_OK = {"__init__","__repr__","__str__","__eq__","__hash__","__len__","__iter__","__call__","__enter__","__exit__","__aenter__","__aexit__","main","lifespan"}
for name, locs in sorted(defined_funcs.items()):
    if name in DUNDER_OK or name.startswith("test_") or name.startswith("__"):
        continue
    if name not in called_names:
        never_called.append((name, locs))
print(f"DEFINED-BUT-NAME-NEVER-CALLED (rough, intra-repo): {len(never_called)}")
for name, locs in never_called[:80]:
    print(f"  [DEADQ] def {name}()  @ {locs[0]}" + (f"  (+{len(locs)-1} more)" if len(locs)>1 else ""))

print("="*70)
print("TOTAL .py FILES SCANNED:", len(files))
