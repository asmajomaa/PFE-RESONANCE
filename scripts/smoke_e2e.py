"""End-to-end smoke test against a running backend (http://127.0.0.1:8000).

Exercises the full teacher + student journeys via the real API:
  teacher: create class -> upload material -> view graph -> generate quiz -> publish
  student: join -> view graph -> chat (intent router + LLM) -> take quiz (mastery) -> recommended path
"""
import io
import json
import os
import sys

import requests

BASE = os.getenv("SMOKE_BASE", "http://127.0.0.1:8000")
JULES = os.getenv("JULES_API_KEY", "")
try:
    from dotenv import load_dotenv; load_dotenv(); JULES = os.getenv("JULES_API_KEY", JULES)
except Exception:
    pass
H = {"X-Jules-Token": JULES}
ok = lambda c: 200 <= c < 300
results = []

def step(name, passed, detail=""):
    results.append(bool(passed))
    print(f"  [{'PASS' if passed else 'FAIL'}] {name}{(' :: ' + detail) if detail else ''}")

def call(method, path, timeout=60, **kw):
    """Exception-safe request: returns (status_code, json_or_{}). Never raises."""
    try:
        r = requests.request(method, f"{BASE}{path}", timeout=timeout, **kw)
        try:
            return r.status_code, r.json()
        except Exception:
            return r.status_code, {}
    except Exception as e:
        return 0, {"error": f"{type(e).__name__}: {str(e)[:60]}"}

MATERIAL = (
    "# Limits\n"
    "In calculus, a limit is the value that a function approaches as the input approaches some value. "
    "Limits are the foundational idea that makes continuity, derivatives, and integrals rigorous, and they "
    "let us reason carefully about behaviour near a point even when the function is undefined there.\n\n"
    "# Derivatives\n"
    "A derivative measures how a function changes as its input changes; it is the slope of the tangent line "
    "to the curve at a point. The derivative is defined as the limit of the average rate of change, so a solid "
    "understanding of limits is required before differentiation can be understood properly.\n\n"
    "# Chain Rule\n"
    "The chain rule is a formula for computing the derivative of the composition of two functions. It multiplies "
    "the derivative of the outer function by the derivative of the inner function, and therefore builds directly "
    "on the concept of derivatives and cannot be applied without first mastering differentiation.\n\n"
    "# Integrals\n"
    "An integral assigns numbers to functions to describe area under a curve and total accumulation of a quantity. "
    "Integration is the inverse operation of differentiation, connected to derivatives through the fundamental "
    "theorem of calculus, so understanding derivatives is a prerequisite for understanding integration.\n"
)

print("=" * 60); print("TEACHER JOURNEY"); print("=" * 60)
# 1. create class
sc, j = call("POST", "/room/create", json={"name": "Calculus 101", "teacher_id": "t-smoke"})
room = j.get("room", {}) if ok(sc) else {}
room_id, invite = str(room.get("id", "")), room.get("invite_code", "")
step("create Resoclass", ok(sc) and bool(room_id), f"room={room_id} invite={invite}")

# 2. upload material (multipart, room-tagged)
files = {"file": ("calculus.txt", io.BytesIO(MATERIAL.encode()), "text/plain")}
sc, j = call("POST", f"/upload?content_type=theory&room_id={room_id}", files=files, headers=H, timeout=180)
node_ids = j.get("node_data", {}).get("node_ids", []) if ok(sc) else []
step("upload + ingest material", ok(sc) and len(node_ids) >= 2, f"{len(node_ids)} nodes: {node_ids}")

# 3. view graph (room-filtered) — projector-driven edges
sc, g = call("GET", f"/graph?room_id={room_id}")
g = g if ok(sc) else {"nodes": [], "links": []}
have_bands = all("primary_concept" in n for n in g.get("nodes", [])) if g.get("nodes") else False
step("graph renders (nodes+edges+bands)", len(g.get("nodes", [])) >= 2 and have_bands,
     f"{len(g.get('nodes', []))} nodes, {len(g.get('links', []))} edges")

# 4. generate quiz from selected nodes
sel = ",".join(str(n) for n in node_ids[:3])
sc, quiz = call("GET", f"/quiz/0?node_ids={sel}&num_questions=2", timeout=150)
qs = quiz.get("questions", []) if ok(sc) else []
step("generate quiz (LLM)", ok(sc) and len(qs) >= 1, (qs[0]["question"][:60] if qs else quiz.get("error", "no questions")))

# 5. publish to room
sc, j = call("POST", f"/published_content/{room_id}", json={"quiz": quiz, "exercise": None})
step("publish content to class", ok(sc), j.get("status", "") if ok(sc) else str(sc))

print("\n" + "=" * 60); print("STUDENT JOURNEY"); print("=" * 60)
SID = "s-smoke"
# 6. join via invite code
sc, j = call("POST", "/room/join", json={"invite_code": invite, "student_id": SID})
step("join Resoclass via invite", ok(sc), j.get("room", {}).get("name", "") if ok(sc) else str(sc))

# 7. published content visible
sc, pub = call("GET", f"/published_content/{room_id}")
step("student sees published quiz", ok(sc) and bool(pub.get("quiz")), "quiz present" if pub.get("quiz") else "empty")

# 8. chat — simple (intent router, no LLM)
sc, c = call("POST", "/chat", json={"message": "What is a derivative?", "user_id": SID}, timeout=60)
step("chat definition (no-LLM intent router)", ok(sc) and c.get("llm_used") is False, f"routing={c.get('routing')}")

# 9. chat — complex (LLM, now unblocked) — capped; slowness is a finding, not a blocker
sc, c = call("POST", "/chat", json={"message": "Compare derivatives versus integrals.", "user_id": SID}, timeout=90)
slow = sc == 0
step("chat complex (LLM agent)", ok(sc) and c.get("success"),
     ("TIMEOUT >90s (agent loop too slow)" if slow else str(c.get("response", c.get("error", "")))[:60]))

# 10. take quiz -> mastery (BKT)
target = str(node_ids[1]) if len(node_ids) > 1 else "0"
sc, m = call("POST", "/mastery/update", json={"student_id": SID, "node_id": target, "score": 0.9})
step("mastery update (BKT)", ok(sc) and m.get("new_mastery") is not None, f"{m.get('prior_mastery')} -> {m.get('new_mastery')}")

# 11. recommended path
sc, rp = call("GET", f"/student/{SID}/recommended_path")
step("recommended path (gaps, band-ordered)", ok(sc), f"{len(rp.get('recommended_path', []))} concepts to review")

print("\n" + "=" * 60)
print(f"RESULT: {sum(results)}/{len(results)} passed")
print("=" * 60)
sys.exit(0 if all(results) else 1)
