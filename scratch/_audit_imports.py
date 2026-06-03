"""Resolve every intra-package `from resoencoder...import X` against actual definitions."""
import ast, os

ROOT = "resoencoder"
files = []
for dp, dn, fn in os.walk(ROOT):
    if "__pycache__" in dp: continue
    for f in fn:
        if f.endswith(".py"): files.append(os.path.join(dp, f))

# Map module dotted path -> set of top-level names it defines/imports (re-exports)
mod_names = {}
def modpath(path):
    rel = os.path.relpath(path, ".").replace("\\","/")
    rel = rel[:-3] if rel.endswith(".py") else rel
    return rel.replace("/", ".")

trees = {}
for path in files:
    try:
        t = ast.parse(open(path, encoding="utf-8").read(), filename=path)
    except SyntaxError as e:
        mod_names[modpath(path)] = None  # unparseable
        continue
    trees[path] = t
    names = set()
    for n in t.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(n.name)
        elif isinstance(n, ast.Assign):
            for tg in n.targets:
                if isinstance(tg, ast.Name): names.add(tg.id)
        elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
            names.add(n.target.id)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names:
                names.add(a.asname or a.name.split(".")[0])
    mod_names[modpath(path)] = names

broken = []
for path, t in trees.items():
    for n in ast.walk(t):
        if isinstance(n, ast.ImportFrom) and n.module and n.module.startswith("resoencoder") and n.level == 0:
            target = mod_names.get(n.module, "MISSING")
            if target == "MISSING":
                broken.append((path, n.lineno, f"module '{n.module}' not found in repo", ""))
            elif target is None:
                broken.append((path, n.lineno, f"module '{n.module}' FAILS TO PARSE (syntax error)", ""))
            else:
                for a in n.names:
                    if a.name == "*": continue
                    if a.name not in target:
                        broken.append((path, n.lineno, f"'{a.name}' not defined in {n.module}", ""))

print("BROKEN INTRA-PACKAGE IMPORTS:", len(broken))
for p, ln, msg, _ in broken:
    print(f"  [IMPORT] {p}:{ln}  {msg}")
