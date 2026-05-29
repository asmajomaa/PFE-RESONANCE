"""
scratch/factory_diagnostic.py
==============================
FACTORY DIAGNOSTIC — Resonance Engine
Runs every subsystem end-to-end and emits a PASS / FAIL / WARN for each.
Safe to run: read-only tests only, no mutations to the live graph.

Usage:
    $env:PYTHONPATH="." ; python scratch/factory_diagnostic.py
"""

import sys, os, time, traceback, asyncio
import numpy as np
sys.stdout.reconfigure(encoding="utf-8")

# ── Load .env ────────────────────────────────────────────────────────────────
if os.path.exists(".env"):
    for line in open(".env", encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip())

# ── Report helpers ────────────────────────────────────────────────────────────
PASS = "✅ PASS"
FAIL = "❌ FAIL"
WARN = "⚠️  WARN"

results = []

def check(name: str, status: str, detail: str = ""):
    tag = {"PASS": PASS, "FAIL": FAIL, "WARN": WARN}.get(status, WARN)
    msg = f"  {tag}  {name}"
    if detail:
        msg += f"\n         └─ {detail}"
    print(msg)
    results.append({"name": name, "status": status, "detail": detail})

def section(title: str):
    print(f"\n{'─'*65}")
    print(f"  [{title.upper()}]")
    print(f"{'─'*65}")

# ─────────────────────────────────────────────────────────────────────────────
# 1. IMPORTS & PACKAGE AVAILABILITY
# ─────────────────────────────────────────────────────────────────────────────
section("1 — Package Availability")

packages = {
    "torch": "torch",
    "numpy": "numpy",
    "sentence_transformers": "sentence_transformers",
    "setfit": "setfit",
    "transformers": "transformers",
    "networkx": "networkx",
    "faiss": "faiss",
    "lancedb": "lancedb",
    "redis": "redis",
    "anthropic": "anthropic",
    "fastapi": "fastapi",
    "uvicorn": "uvicorn",
    "pandas": "pandas",
    "sklearn": "sklearn",
    "presidio_analyzer": "presidio_analyzer",
}

for display, mod in packages.items():
    try:
        __import__(mod)
        check(f"Package: {display}", "PASS")
    except ImportError as e:
        check(f"Package: {display}", "FAIL", str(e))

# ─────────────────────────────────────────────────────────────────────────────
# 2. ENVIRONMENT & SECRETS
# ─────────────────────────────────────────────────────────────────────────────
section("2 — Environment & Secrets")

env_keys = {
    "ANTHROPIC_API_KEY": "Required for Tier-3 LLM labeling",
    "CEREBRAS_API_KEY": "Optional fallback LLM",
    "XAI_API_KEY": "Optional grok provider",
    "SUPABASE_URL": "Required for MasteryManager",
    "SUPABASE_KEY": "Required for MasteryManager",
    "REDIS_URL": "Optional — cache disabled if missing",
    "JULES_API_KEY": "Optional system agent",
}

for key, desc in env_keys.items():
    val = os.environ.get(key, "")
    if val:
        masked = f"{val[:4]}...{val[-4:]}" if len(val) > 8 else "****"
        check(f"Env: {key}", "PASS", f"Value: {masked}")
    else:
        severity = "WARN" if key in ("REDIS_URL", "JULES_API_KEY", "XAI_API_KEY", "CEREBRAS_API_KEY") else "FAIL"
        check(f"Env: {key}", severity, f"Not set — {desc}")

# ─────────────────────────────────────────────────────────────────────────────
# 3. MODEL FILES ON DISK
# ─────────────────────────────────────────────────────────────────────────────
section("3 — Model Files")

from pathlib import Path

model_paths = {
    "models/setfit_resonance_v1":          ("SetFit Tier-1 classifier",      "model_head.pkl"),
    "models/setfit_calibration_v1":        ("SetFit calibration pipeline",   "calibration.pkl"),
    "models/cross_encoder_resonance_v1":   ("Cross-Encoder Tier-2 model",    "config.json"),
    "models/cross_encoder_calibration_v1": ("Cross-Encoder calibration",     "calibration.pkl"),
    "models/nomic-v1.5_projector_v3.pt":   ("ResonanceProjectorV3",          None),
}

for path_str, (desc, sentinel) in model_paths.items():
    p = Path(path_str)
    if not p.exists():
        check(f"Model: {desc}", "FAIL", f"Path missing: {path_str}")
    elif sentinel and not (p / sentinel).exists():
        check(f"Model: {desc}", "WARN", f"Path exists but '{sentinel}' not found inside")
    else:
        size_mb = sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) / 1e6 if p.is_dir() else p.stat().st_size / 1e6
        check(f"Model: {desc}", "PASS", f"{path_str} ({size_mb:.1f} MB)")

# ─────────────────────────────────────────────────────────────────────────────
# 4. ENCODER (TIER 1/2/3 STACK)
# ─────────────────────────────────────────────────────────────────────────────
section("4 — Encoder & Cognitive Cascade")

encoder = None
try:
    from resoencoder.core.encoder import ResonanceEncoder
    t0 = time.time()
    encoder = ResonanceEncoder()
    elapsed = time.time() - t0
    check("Encoder: Init", "PASS", f"Loaded in {elapsed:.1f}s | Device: {encoder.cfg.device}")
except Exception as e:
    check("Encoder: Init", "FAIL", traceback.format_exc(limit=2))

if encoder:
    # Embedding
    try:
        sig = encoder.encode_text("Gradient descent minimizes the loss function.")
        emb = sig.get("embedding")
        assert emb is not None and len(emb) > 0
        emb_np = np.array(emb)
        check("Encoder: Text Embedding", "PASS", f"Shape: {emb_np.shape} | dim={emb_np.shape[0]}")
    except Exception as e:
        check("Encoder: Text Embedding", "FAIL", str(e))

    # SetFit Tier-1
    if encoder._setfit_model is not None:
        try:
            probs = encoder._setfit_model.predict_proba(["define supervised learning"])[0]
            check("Encoder: SetFit Tier-1", "PASS", f"Max prob: {float(max(probs)):.3f}")
        except Exception as e:
            check("Encoder: SetFit Tier-1", "FAIL", str(e))
    else:
        check("Encoder: SetFit Tier-1", "WARN", "Model not loaded — will fall through to Tier-2/3")

    # Cross-Encoder Tier-2
    if encoder._cross_encoder_model is not None:
        check("Encoder: Cross-Encoder Tier-2", "PASS", "Model loaded")
    else:
        check("Encoder: Cross-Encoder Tier-2", "WARN", "Model not loaded — will fall through to Tier-3")

    # LLM Tier-3
    if encoder._llm_labeler is not None:
        providers = list(encoder._llm_labeler.providers.keys()) if hasattr(encoder._llm_labeler, 'providers') else []
        check("Encoder: LLM Labeler Tier-3", "PASS", f"Providers: {providers}")
    else:
        check("Encoder: LLM Labeler Tier-3", "FAIL", "LLMLabeler is None — no fallback classification possible")

    # Projector
    if encoder._projector is not None:
        check("Encoder: ResonanceProjectorV3", "PASS", "Projector loaded")
    else:
        check("Encoder: ResonanceProjectorV3", "WARN", "Projector not loaded — embeddings will use raw 768d")

    # Cognitive Cascade (live run)
    try:
        text = "In supervised learning, the algorithm learns from labeled training examples."
        t0 = time.time()
        result = encoder._classify_cognitive_cascade(text, {})
        elapsed = time.time() - t0
        concept_dist, primary, confidence, meta = result
        tier = meta.get("routing_tier", "unknown")
        check("Encoder: Cognitive Cascade (live)", "PASS",
              f"Tier={tier} | Band={primary} | Conf={confidence:.2f} | {elapsed:.1f}s")
    except Exception as e:
        check("Encoder: Cognitive Cascade (live)", "FAIL", traceback.format_exc(limit=2))

    # Resonance Calculator
    try:
        sig2 = encoder.encode_text("Neural networks use backpropagation to update weights.")
        res = encoder.calculate_resonance(sig, sig2)
        check("Encoder: Resonance Calculator", "PASS", f"Strength={res['strength']:.3f}")
    except Exception as e:
        check("Encoder: Resonance Calculator", "FAIL", str(e))

# ─────────────────────────────────────────────────────────────────────────────
# 5. GRAPH
# ─────────────────────────────────────────────────────────────────────────────
section("5 — ResonanceGraph")

graph = None
try:
    from resoencoder.core.graph import ResonanceGraph
    graph = ResonanceGraph(threshold=0.5)
    check("Graph: Init", "PASS", f"Threshold={graph.threshold}")
except Exception as e:
    check("Graph: Init", "FAIL", str(e))

if graph and encoder:
    try:
        sig_a = encoder.encode_text("BFS uses a queue to explore vertices level by level.")
        sig_b = encoder.encode_text("DFS explores as far as possible using recursion.")
        id_a = graph.add_node(sig_a, encoder.resonance_calculator, auto_connect=False)
        id_b = graph.add_node(sig_b, encoder.resonance_calculator, auto_connect=True)
        check("Graph: Add Nodes", "PASS", f"IDs={id_a},{id_b} | Nodes={graph.graph.number_of_nodes()}")
    except Exception as e:
        check("Graph: Add Nodes", "FAIL", str(e))

    try:
        stats = graph.get_statistics()
        assert "num_nodes" in stats or "nodes" in stats
        check("Graph: Statistics", "PASS", str({k:v for k,v in stats.items() if k in ("num_nodes","nodes","num_edges","edges","density")}))
    except Exception as e:
        check("Graph: Statistics", "FAIL", str(e))

    try:
        central = graph.get_central_nodes(top_k=2)
        check("Graph: Central Nodes", "PASS", f"Found {len(central)} central nodes")
    except Exception as e:
        check("Graph: Central Nodes", "FAIL", str(e))

    # Persistence
    try:
        import tempfile, shutil
        tmpdir = Path(tempfile.mkdtemp())
        graph.save(tmpdir)
        g2 = ResonanceGraph.load(tmpdir)
        n_before = graph.graph.number_of_nodes()
        n_after  = g2.graph.number_of_nodes()
        shutil.rmtree(tmpdir)
        if n_before == n_after:
            check("Graph: Save/Load", "PASS", f"{n_before} nodes preserved")
        else:
            check("Graph: Save/Load", "WARN", f"Nodes before={n_before} after={n_after}")
    except Exception as e:
        check("Graph: Save/Load", "FAIL", str(e))

# ─────────────────────────────────────────────────────────────────────────────
# 6. VECTOR DB
# ─────────────────────────────────────────────────────────────────────────────
section("6 — VectorDB Manager (LanceDB)")

vdb = None
try:
    from resoencoder.core.vectordb_manager import VectorDBManager
    vdb = VectorDBManager(db_path="./.vector_db", embedding_dim=768)
    check("VectorDB: Init", "PASS")
except Exception as e:
    check("VectorDB: Init", "FAIL", str(e))

if vdb:
    try:
        loop = asyncio.new_event_loop()
        loop.run_until_complete(vdb.initialize())
        loop.close()
        check("VectorDB: Async Initialize", "PASS")
    except Exception as e:
        check("VectorDB: Async Initialize", "FAIL", str(e))

    try:
        dummy_vec = np.random.randn(768).tolist()
        search_results = vdb.search(np.array(dummy_vec), top_k=3)
        check("VectorDB: Search", "PASS", f"Returned {len(search_results)} results")
    except Exception as e:
        check("VectorDB: Search", "FAIL", str(e))

# ─────────────────────────────────────────────────────────────────────────────
# 7. CONTENT GENERATOR (LLM)
# ─────────────────────────────────────────────────────────────────────────────
section("7 — ContentGenerator (LLM)")

generator = None
try:
    from resoencoder.core.content_generator import ContentGenerator
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if api_key:
        generator = ContentGenerator(api_key=api_key, provider_type="anthropic", model_name="claude-sonnet-4-6")
        check("ContentGenerator: Init", "PASS", "anthropic / claude-sonnet-4-6")
    else:
        check("ContentGenerator: Init", "FAIL", "ANTHROPIC_API_KEY not set")
except Exception as e:
    check("ContentGenerator: Init", "FAIL", str(e))

if generator:
    try:
        async def _test_summary():
            return await generator.generate_summary("BFS uses a queue. DFS uses a stack.", band="fundamental")
        t0 = time.time()
        res = asyncio.run(_test_summary())
        elapsed = time.time() - t0
        summary_text = str(res.content) if hasattr(res, "content") else str(res)
        check("ContentGenerator: generate_summary", "PASS", f"({elapsed:.1f}s) Preview: {summary_text[:80]}")
    except Exception as e:
        check("ContentGenerator: generate_summary", "FAIL", str(e))

# ─────────────────────────────────────────────────────────────────────────────
# 8. REDIS CACHE
# ─────────────────────────────────────────────────────────────────────────────
section("8 — Redis Cache")

try:
    from resoencoder.core.redis_cache import RedisCache, REDIS_AVAILABLE
    if not REDIS_AVAILABLE:
        check("Redis: Package", "FAIL", "redis package not installed")
    else:
        check("Redis: Package", "PASS", "redis.asyncio available")

        async def _test_redis():
            cache = RedisCache()
            try:
                await cache.connect()
                return True, "Connected and pinged OK"
            except Exception as e:
                return False, str(e)

        ok, detail = asyncio.run(_test_redis())
        check("Redis: Server Connection", "PASS" if ok else "WARN", detail)
except Exception as e:
    check("Redis: Package", "FAIL", str(e))

# ─────────────────────────────────────────────────────────────────────────────
# 9. MASTERY MANAGER (SUPABASE)
# ─────────────────────────────────────────────────────────────────────────────
section("9 — MasteryManager (Supabase)")

try:
    from resoencoder.core.mastery_manager import MasteryManager
    mm = MasteryManager()
    check("MasteryManager: Init", "PASS")

    try:
        result = mm.get_student_roadmap("test_student_diagnostic")
        check("MasteryManager: get_student_roadmap", "PASS", f"Result type: {type(result).__name__}")
    except Exception as e:
        check("MasteryManager: get_student_roadmap", "WARN", str(e))

except Exception as e:
    check("MasteryManager: Init", "FAIL", str(e))

# ─────────────────────────────────────────────────────────────────────────────
# 10. QUALITY AUDITOR
# ─────────────────────────────────────────────────────────────────────────────
section("10 — Quality Auditor")

try:
    from resoencoder.core.quality_auditor import QualityAuditor
    qa = QualityAuditor(score_threshold=0.70)
    check("QualityAuditor: Init", "PASS")

    if graph:
        try:
            report = qa.run_audit(graph)
            check("QualityAuditor: run_audit", "PASS", f"Keys: {list(report.keys())}")
        except Exception as e:
            check("QualityAuditor: run_audit", "WARN", str(e))
except Exception as e:
    check("QualityAuditor: Init", "FAIL", str(e))

# ─────────────────────────────────────────────────────────────────────────────
# 11. FULL ENGINE INGEST PIPELINE
# ─────────────────────────────────────────────────────────────────────────────
section("11 — Full Engine Ingest Pipeline")

engine = None
try:
    from resoencoder.core.engine import create_resonance_engine
    t0 = time.time()
    engine = create_resonance_engine()
    elapsed = time.time() - t0
    check("Engine: Init", "PASS", f"Ready in {elapsed:.1f}s")
except Exception as e:
    check("Engine: Init", "FAIL", traceback.format_exc(limit=3))

if engine:
    # Basic ingest
    try:
        nid = engine.ingest_text(
            "Breadth-First Search explores vertices level-by-level using a FIFO queue.",
            {"title": "BFS Diagnostic", "type": "theory", "subject": "Algorithms"}
        )
        assert isinstance(nid, int)
        check("Engine: ingest_text", "PASS", f"Node ID={nid}")
    except Exception as e:
        check("Engine: ingest_text", "FAIL", traceback.format_exc(limit=2))

    # get_material
    try:
        mat = engine.get_material(0)
        assert mat is not None
        has_content = bool(mat.get("content") or mat.get("metadata", {}).get("_raw_text"))
        check("Engine: get_material", "PASS" if has_content else "WARN",
              f"Content: {'present' if has_content else 'MISSING'} | Keys: {list(mat.keys())}")
    except Exception as e:
        check("Engine: get_material", "FAIL", str(e))

    # query (graph mode)
    try:
        query_results = engine.query("BFS algorithm queue", top_k=3, threshold=0.3, mode="graph")
        check("Engine: query (graph mode)", "PASS", f"{len(query_results)} results")
    except Exception as e:
        check("Engine: query (graph mode)", "FAIL", str(e))

    # query (hybrid mode)
    try:
        query_results = engine.query("BFS algorithm queue", top_k=3, threshold=0.3, mode="hybrid")
        check("Engine: query (hybrid mode)", "PASS", f"{len(query_results)} results")
    except Exception as e:
        check("Engine: query (hybrid mode)", "FAIL", str(e))

    # get_status
    try:
        status = engine.get_status()
        assert "statistics" in status and "components" in status
        check("Engine: get_status", "PASS", f"Nodes={status['statistics']['num_nodes']}")
    except Exception as e:
        check("Engine: get_status", "FAIL", str(e))

    # classify_band
    try:
        band_info = engine.classify_band("Define what is gradient descent.")
        check("Engine: classify_band", "PASS" if band_info["band"] != "Unknown" else "WARN",
              f"Band={band_info['band']} | Conf={band_info['confidence']:.3f} | Source={band_info['source']}")
    except Exception as e:
        check("Engine: classify_band", "FAIL", str(e))

    # student analysis
    try:
        result = engine.analyze_student_understanding(
            "BFS uses a queue and explores all neighbors before going deeper.",
            context_text="BFS is a graph traversal that uses a queue to explore vertices level by level."
        )
        check("Engine: analyze_student_understanding", "PASS" if result.get("success") else "WARN",
              f"Understanding={result.get('understanding_level', 0):.2f}")
    except Exception as e:
        check("Engine: analyze_student_understanding", "FAIL", str(e))

    # graph stats
    try:
        stats = engine.get_graph_statistics()
        check("Engine: get_graph_statistics", "PASS", str({k:v for k,v in stats.items() if k in ("num_nodes","nodes","num_edges","edges")}))
    except Exception as e:
        check("Engine: get_graph_statistics", "FAIL", str(e))

    # async chat
    try:
        async def _chat():
            return await engine.chat("What is BFS?")
        chat_result = asyncio.run(_chat())
        check("Engine: chat (async)", "PASS" if chat_result.get("success") else "WARN",
              f"Response length: {len(chat_result.get('response',''))} chars")
    except Exception as e:
        check("Engine: chat (async)", "FAIL", traceback.format_exc(limit=2))

# ─────────────────────────────────────────────────────────────────────────────
# 12. FASTAPI SERVER IMPORT
# ─────────────────────────────────────────────────────────────────────────────
section("12 — FastAPI Server")

try:
    import importlib.util
    spec = importlib.util.spec_from_file_location("main", "resoencoder/server/main.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    check("FastAPI: Server Import", "PASS", "main.py imported successfully")
    if hasattr(mod, "app"):
        routes = [r.path for r in mod.app.routes]
        check("FastAPI: Routes", "PASS", f"{len(routes)} routes: {routes[:6]}")
    else:
        check("FastAPI: Routes", "WARN", "app object not found in main.py")
except Exception as e:
    check("FastAPI: Server Import", "FAIL", traceback.format_exc(limit=2))

# ─────────────────────────────────────────────────────────────────────────────
# SUMMARY
# ─────────────────────────────────────────────────────────────────────────────
print(f"\n{'═'*65}")
print("  FACTORY DIAGNOSTIC SUMMARY")
print(f"{'═'*65}")

passed = [r for r in results if r["status"] == "PASS"]
warned = [r for r in results if r["status"] == "WARN"]
failed = [r for r in results if r["status"] == "FAIL"]

print(f"\n  ✅ PASSED : {len(passed)}")
print(f"  ⚠️  WARNED : {len(warned)}")
print(f"  ❌ FAILED : {len(failed)}")

if failed:
    print(f"\n  ── FAILURES TO FIX ──")
    for r in failed:
        print(f"  ❌ {r['name']}")
        if r['detail']:
            for line in r['detail'].split('\n')[:3]:
                print(f"     {line}")

if warned:
    print(f"\n  ── WARNINGS ──")
    for r in warned:
        print(f"  ⚠️  {r['name']}: {r['detail'][:100]}")

print(f"\n{'═'*65}\n")
