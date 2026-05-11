"""
Resonance Engine V3 - Comprehensive E2E Test Suite
===================================================
Tests every API endpoint, auth flow, and data integrity.
Produces structured JSON report.
"""
import sys, io, os, json, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import requests
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

# --- Config ---
API_URL = "http://localhost:8000"
FRONTEND_URL = "http://localhost:3000"
JULES_TOKEN = os.getenv("JULES_API_KEY", "")
SUPABASE_URL = os.getenv("NEXT_PUBLIC_SUPABASE_URL", "")
SUPABASE_ANON_KEY = os.getenv("NEXT_PUBLIC_SUPABASE_ANON_KEY", "")

STUDENT_EMAIL = "student@resonance.dev"
STUDENT_PASS = "student123"
TEACHER_EMAIL = "teacher@resonance.dev"
TEACHER_PASS = "teacher123"

results = []
console_log = []

def log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    console_log.append(line)

def test(test_id, page, action, expected, func):
    """Execute a test and record the result."""
    start = time.time()
    try:
        actual, api_endpoint, response_code, extra = func()
        latency = round((time.time() - start) * 1000)
        status = "PASS" if actual == expected else "FAIL"
        if status == "FAIL" and "warning" in str(actual).lower():
            status = "WARNING"
    except Exception as e:
        latency = round((time.time() - start) * 1000)
        actual = str(e)
        api_endpoint = "N/A"
        response_code = 0
        extra = {}
        status = "FAIL"

    result = {
        "test_id": test_id,
        "page": page,
        "action": action,
        "expected": expected,
        "actual": actual,
        "status": status,
        "api_endpoint": api_endpoint,
        "response_code": response_code,
        "latency_ms": latency,
        "devtools_logs": extra.get("logs", []) if isinstance(extra, dict) else [],
    }
    icon = {"PASS": "[PASS]", "FAIL": "[FAIL]", "WARNING": "[WARN]"}[status]
    log(f"{icon} {test_id}: {action} -> {actual[:80] if isinstance(actual, str) else actual}")
    results.append(result)
    return result

# =====================================================================
# 1. AUTH & SESSION VALIDATION
# =====================================================================
log("=" * 60)
log("PHASE 1: AUTH & SESSION VALIDATION")
log("=" * 60)

def t_supabase_student_login():
    r = requests.post(f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
        headers={"apikey": SUPABASE_ANON_KEY, "Content-Type": "application/json"},
        json={"email": STUDENT_EMAIL, "password": STUDENT_PASS})
    token = r.json().get("access_token", "")[:20] + "..." if r.status_code == 200 else ""
    return (f"200+token" if r.status_code == 200 else f"{r.status_code}",
            "/auth/v1/token", r.status_code, {"token": token})

test("AUTH-01", "/login-student", "Student login via Supabase", "200+token", t_supabase_student_login)

def t_supabase_teacher_login():
    r = requests.post(f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
        headers={"apikey": SUPABASE_ANON_KEY, "Content-Type": "application/json"},
        json={"email": TEACHER_EMAIL, "password": TEACHER_PASS})
    return (f"200+token" if r.status_code == 200 else f"{r.status_code}",
            "/auth/v1/token", r.status_code, {})

test("AUTH-02", "/login", "Teacher login via Supabase", "200+token", t_supabase_teacher_login)

def t_jules_reject_no_token():
    r = requests.post(f"{API_URL}/ingest", json={"text": "test", "title": "test"})
    return (str(r.status_code), "/ingest", r.status_code, {})

test("AUTH-03", "/ingest", "Reject ingest without Jules token", "403", t_jules_reject_no_token)

def t_jules_accept_token():
    r = requests.post(f"{API_URL}/ingest",
        headers={"X-Jules-Token": JULES_TOKEN},
        json={"text": "E2E test node for validation", "title": "E2E Test Node", "content_type": "theory"})
    return ("200" if r.status_code == 200 else str(r.status_code),
            "/ingest", r.status_code, {"body": r.json() if r.status_code == 200 else {}})

test("AUTH-04", "/ingest", "Accept ingest with Jules token", "200", t_jules_accept_token)

def t_mastery_reject_no_token():
    r = requests.post(f"{API_URL}/mastery/update",
        json={"student_id": "test", "node_id": "0", "score": 0.5})
    return (str(r.status_code), "/mastery/update", r.status_code, {})

test("AUTH-05", "/mastery/update", "Reject mastery update without token", "403", t_mastery_reject_no_token)

# =====================================================================
# 2. HEALTH & STATUS ENDPOINTS
# =====================================================================
log("\n" + "=" * 60)
log("PHASE 2: HEALTH & STATUS")
log("=" * 60)

def t_health():
    r = requests.get(f"{API_URL}/")
    d = r.json()
    ok = d.get("status") == "online" and d.get("engine") == "active"
    return ("online+active" if ok else f"status={d.get('status')}",
            "/", r.status_code, {"data": d})

test("HEALTH-01", "/", "Engine health check", "online+active", t_health)

def t_health_model():
    r = requests.get(f"{API_URL}/")
    d = r.json()
    has_model = bool(d.get("model"))
    has_dim = d.get("embedding_dim") == 768
    return ("768d+model" if has_model and has_dim else f"dim={d.get('embedding_dim')}",
            "/", r.status_code, {"model": d.get("model"), "dim": d.get("embedding_dim")})

test("HEALTH-02", "/", "Verify 768d Nomic embedding", "768d+model", t_health_model)

# =====================================================================
# 3. GRAPH & VISUALIZATION
# =====================================================================
log("\n" + "=" * 60)
log("PHASE 3: GRAPH & VISUALIZATION")
log("=" * 60)

# =====================================================================
# 3. GRAPH & VISUALIZATION
# =====================================================================
log("\n" + "=" * 60)
log("PHASE 3: GRAPH & VISUALIZATION")
log("=" * 60)

# Fetch graph and store a valid node_id for subsequent tests
valid_node_id = "0"
try:
    r = requests.get(f"{API_URL}/graph")
    d = r.json()
    if d.get("nodes"):
        valid_node_id = str(d["nodes"][0]["id"])
        log(f"Found active node for testing: {valid_node_id}")
except:
    log("Warning: Could not fetch graph, defaulting to node 0")

def t_graph():
    r = requests.get(f"{API_URL}/graph")
    d = r.json()
    has_nodes = len(d.get("nodes", [])) > 0
    return (f"{len(d.get('nodes',[]))} nodes" if has_nodes else "empty",
            "/graph", r.status_code, {"node_count": len(d.get("nodes", []))})

test("GRAPH-01", "/graph", "Fetch graph structure", "found", lambda: (
    "found" if len(requests.get(f'{API_URL}/graph').json().get('nodes', [])) > 0 else "empty",
    "/graph", 200, {}
))

def t_graph_structure():
    r = requests.get(f"{API_URL}/graph")
    d = r.json()
    has_keys = "nodes" in d and "links" in d
    first_node = d["nodes"][0] if d.get("nodes") else {}
    has_fields = all(k in first_node for k in ["id", "type", "group", "label"]) if first_node else False
    return ("valid" if has_keys and has_fields else "invalid",
            "/graph", r.status_code, {"sample_node": first_node})

test("GRAPH-02", "/graph", "Validate node schema (id,type,group,label)", "valid", t_graph_structure)

# =====================================================================
# 4. PEDAGOGICAL CONTENT GENERATION
# =====================================================================
log("\n" + "=" * 60)
log("PHASE 4: PEDAGOGICAL CONTENT (LLM)")
log("=" * 60)

def t_quiz():
    r = requests.get(f"{API_URL}/quiz/{valid_node_id}", timeout=60)
    d = r.json()
    qs = d.get("questions", [])
    if len(qs) > 0:
        q = qs[0]
        valid = all(k in q for k in ["question", "options", "correct_answer", "explanation"])
        return (f"{len(qs)}q+valid" if valid else f"{len(qs)}q+invalid_schema",
                f"/quiz/{valid_node_id}", r.status_code, {"sample": q})
    return ("0 questions", f"/quiz/{valid_node_id}", r.status_code, {"error": d.get("error", "")})

test("QUIZ-01", f"/quiz/{valid_node_id}", f"Generate quiz for node {valid_node_id}", "5q+valid", t_quiz)

def t_quiz_answer_in_options():
    r = requests.get(f"{API_URL}/quiz/{valid_node_id}", timeout=60)
    d = r.json()
    qs = d.get("questions", [])
    all_valid = all(q["correct_answer"] in q["options"] for q in qs) if qs else False
    return ("all_valid" if all_valid else "mismatch",
            f"/quiz/{valid_node_id}", r.status_code, {})

test("QUIZ-02", f"/quiz/{valid_node_id}", "Verify correct_answer exists in options", "all_valid", t_quiz_answer_in_options)

def t_exercises():
    r = requests.get(f"{API_URL}/exercises/{valid_node_id}", timeout=60)
    d = r.json()
    exs = d.get("exercises", [])
    return ("found" if len(exs) > 0 else f"0+error:{d.get('error','')}",
            f"/exercises/{valid_node_id}", r.status_code, {})

test("EXER-01", f"/exercises/{valid_node_id}", f"Generate exercises for node {valid_node_id}", "found", t_exercises)

# =====================================================================
# 5. COGNITIVE BAND CLASSIFICATION
# =====================================================================
log("\n" + "=" * 60)
log("PHASE 5: COGNITIVE CLASSIFICATION")
log("=" * 60)

def t_classify():
    r = requests.post(f"{API_URL}/classify",
        json={"text": "Quantum entanglement describes correlated quantum states between particles."})
    return ("200" if r.status_code == 200 else str(r.status_code),
            "/classify", r.status_code, {"result": r.json() if r.status_code == 200 else {}})

test("CLASS-01", "/classify", "Classify text into cognitive band", "200", t_classify)

# =====================================================================
# 6. MASTERY & ROADMAP
# =====================================================================
log("\n" + "=" * 60)
log("PHASE 6: MASTERY & ROADMAP")
log("=" * 60)

def t_mastery_update():
    r = requests.post(f"{API_URL}/mastery/update",
        headers={"X-Jules-Token": JULES_TOKEN},
        json={"student_id": "e2e_test_student", "node_id": "0", "score": 0.85})
    return ("200" if r.status_code == 200 else str(r.status_code),
            "/mastery/update", r.status_code, {})

test("MAST-01", "/mastery/update", "Update student mastery (score=0.85)", "200", t_mastery_update)

def t_mastery_fetch():
    r = requests.get(f"{API_URL}/mastery/e2e_test_student")
    return ("200" if r.status_code == 200 else str(r.status_code),
            "/mastery/e2e_test_student", r.status_code, {"data": r.json() if r.status_code == 200 else {}})

test("MAST-02", "/mastery/{id}", "Fetch student mastery roadmap", "200", t_mastery_fetch)

# =====================================================================
# 7. CHAT / ORACLE
# =====================================================================
log("\n" + "=" * 60)
log("PHASE 7: AGENTIC CHAT")
log("=" * 60)

def t_chat():
    r = requests.post(f"{API_URL}/chat", json={"message": "What is quantum computing?", "user_id": "e2e"}, timeout=60)
    return ("200" if r.status_code == 200 else str(r.status_code),
            "/chat", r.status_code, {})

test("CHAT-01", "/chat", "Agentic chat query", "200", t_chat)

def t_chat_empty():
    r = requests.post(f"{API_URL}/chat", json={"message": ""})
    return (str(r.status_code), "/chat", r.status_code, {})

test("CHAT-02", "/chat", "Reject empty chat message (400)", "400", t_chat_empty)

# =====================================================================
# 8. EDGE CASES & ERROR HANDLING
# =====================================================================
log("\n" + "=" * 60)
log("PHASE 8: EDGE CASES")
log("=" * 60)

def t_quiz_invalid_node():
    r = requests.get(f"{API_URL}/quiz/99999", timeout=15)
    return ("graceful" if r.status_code == 200 else str(r.status_code),
            "/quiz/99999", r.status_code, {})

test("EDGE-01", "/quiz/99999", "Quiz for non-existent node (graceful)", "graceful", t_quiz_invalid_node)

def t_classify_empty():
    r = requests.post(f"{API_URL}/classify", json={"text": ""})
    return (str(r.status_code), "/classify", r.status_code, {})

test("EDGE-02", "/classify", "Classify empty text (400)", "400", t_classify_empty)

# =====================================================================
# 9. FRONTEND ROUTES (HTTP status only)
# =====================================================================
log("\n" + "=" * 60)
log("PHASE 9: FRONTEND ROUTES")
log("=" * 60)

for route_id, route in enumerate(["/", "/login", "/login-student", "/student", "/teacher", "/student/quiz"], 1):
    def t_route(r=route):
        resp = requests.get(f"{FRONTEND_URL}{r}", timeout=5)
        return (str(resp.status_code), r, resp.status_code, {})
    test(f"FRONT-{route_id:02d}", route, f"GET {route} returns 200", "200", t_route)

# =====================================================================
# REPORT GENERATION
# =====================================================================
log("\n" + "=" * 60)
log("GENERATING REPORT")
log("=" * 60)

total = len(results)
passed = sum(1 for r in results if r["status"] == "PASS")
failed = sum(1 for r in results if r["status"] == "FAIL")
warned = sum(1 for r in results if r["status"] == "WARNING")
coverage = round(passed / total * 100) if total > 0 else 0

summary = {
    "timestamp": datetime.now().isoformat(),
    "total": total,
    "pass": passed,
    "fail": failed,
    "warning": warned,
    "coverage_pct": coverage,
    "critical_blockers": [r["test_id"] for r in results if r["status"] == "FAIL"],
    "recommendations": []
}

if failed > 0:
    summary["recommendations"].append("Investigate failed tests before production deployment.")

# Mask secrets in output
report_str = json.dumps({"summary": summary, "tests": results}, indent=2)
report_str = report_str.replace(JULES_TOKEN, "***jules-auth-token***") if JULES_TOKEN else report_str

report_dir = os.path.join(os.path.dirname(__file__), "..", "tests", "e2e")
os.makedirs(report_dir, exist_ok=True)

with open(os.path.join(report_dir, "report.json"), "w") as f:
    f.write(report_str)
with open(os.path.join(report_dir, "console.log"), "w", encoding="utf-8") as f:
    f.write("\n".join(console_log))

log(f"\nSUMMARY: {passed}/{total} PASSED | {failed} FAILED | {warned} WARNINGS | Coverage: {coverage}%")
if summary["critical_blockers"]:
    log(f"BLOCKERS: {', '.join(summary['critical_blockers'])}")
log(f"\nReport saved to: tests/e2e/report.json")
