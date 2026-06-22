"""
resoencoder/core/intent_router.py
=================================
Phase 2.3 — Cheap, no-LLM routing for student questions.

The agentic /chat path runs a ReAct loop that calls the LLM (Claude) on every
question — slow, and on a restricted network the API is unreachable. Most student
questions, however, are simple and answerable directly from the knowledge graph:

  definition          "What is a foreign key?"            -> top concept's text
  prerequisite_check  "What do I need before derivatives?"-> connected concepts
  list_concepts       "What topics are in this course?"   -> node titles
  complex_reasoning   "Compare B-trees and hash indexes"  -> escalate to the LLM agent

Only complex_reasoning invokes the orchestrator/LLM; the rest are sub-second graph
lookups. A small semantic cache short-circuits near-identical repeat questions.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

import numpy as np


class IntentRouter:
    """Keyword intent classifier + graph-backed answerers (no LLM)."""

    _LIST = re.compile(
        r"\b(list|what\s+topics|which\s+topics|what\s+concepts|topics\s+(?:in|are|covered)|"
        r"outline|what(?:'s| is)\s+covered|overview\s+of|table\s+of\s+contents)\b", re.I)
    _PREREQ = re.compile(
        r"\b(prerequisites?|prereq|what\s+(?:do|should)\s+i\s+(?:need|learn|know|study)|"
        r"need\s+to\s+(?:know|learn|study)|(?:comes?|learn|study|know)\s+before|"
        r"what\s+comes\s+before|required\s+for)\b", re.I)
    _DEFINITION = re.compile(
        r"\b(what\s+is|what\s+are|what'?s|define|definition\s+of|explain\s+what|"
        r"meaning\s+of|tell\s+me\s+about|describe)\b", re.I)

    def classify(self, query: str) -> str:
        q = query.strip()
        if self._LIST.search(q):
            return "list_concepts"
        if self._PREREQ.search(q):
            return "prerequisite_check"
        if self._DEFINITION.search(q):
            return "definition"
        return "complex_reasoning"

    # ── Public entry ─────────────────────────────────────────────────────────
    def answer(self, query: str, engine: Any, room_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Return a chat-answer dict for cheap intents, or None to escalate to the LLM agent."""
        intent = self.classify(query)
        try:
            if intent == "definition":
                return self._definition(query, engine, room_id)
            if intent == "prerequisite_check":
                return self._prerequisite(query, engine, room_id)
            if intent == "list_concepts":
                return self._list_concepts(query, engine, room_id)
        except Exception:
            return None  # any failure → fall through to the full agent
        return None  # complex_reasoning

    # ── Helpers ──────────────────────────────────────────────────────────────
    @staticmethod
    def _in_room(node_data: Optional[Dict], room_id: Optional[str]) -> bool:
        if not room_id:
            return True
        meta = (node_data or {}).get("metadata", {}) or {}
        return room_id in (meta.get("rooms", []) or [])

    @staticmethod
    def _label_map(engine: Any) -> Dict[int, str]:
        """Reuse the same display labels as the 3-D graph (get_graph_data)."""
        try:
            return {int(n["id"]): (n.get("label") or n.get("name") or f"Node {n['id']}")
                    for n in engine.get_graph_data().get("nodes", [])}
        except Exception:
            return {}

    def _room_filtered_results(self, results: List[Dict], engine: Any, room_id: Optional[str]) -> List[Dict]:
        if not room_id:
            return results
        out = []
        for r in results:
            nid = r.get("node_id")
            if nid is None:
                continue
            if self._in_room(engine.graph.get_node(int(nid)), room_id):
                out.append(r)
        return out

    # ── Intent answerers ─────────────────────────────────────────────────────
    def _definition(self, query: str, engine: Any, room_id: Optional[str]) -> Optional[Dict[str, Any]]:
        results = self._room_filtered_results(engine.query(query, top_k=3), engine, room_id)
        if not results:
            return None
        top = results[0]
        text = (top.get("text") or "").strip()
        if not text:
            return None
        nid = int(top["node_id"])
        meta = top.get("metadata", {}) or {}
        title = (self._label_map(engine).get(nid)
                 or meta.get("section_title") or meta.get("title") or meta.get("filename")
                 or f"Node {nid}")
        return {
            "response": f"**{title}**\n\n{text}",
            "nodes_referenced": [nid],
            "intent": "definition",
        }

    def _prerequisite(self, query: str, engine: Any, room_id: Optional[str]) -> Optional[Dict[str, Any]]:
        results = self._room_filtered_results(engine.query(query, top_k=1), engine, room_id)
        if not results:
            return None
        nid = int(results[0]["node_id"])
        labels = self._label_map(engine)
        target_title = labels.get(nid, f"Node {nid}")
        related: List[str] = []
        for c in engine.graph.get_node_connections(nid)[:8]:
            tgt = c.get("target")
            if tgt is None:
                continue
            related.append(labels.get(int(tgt), f"Node {tgt}"))
        if not related:
            resp = f"'{target_title}' has no linked prerequisite/related concepts in the current graph yet."
        else:
            uniq = list(dict.fromkeys(related))
            resp = (f"Concepts connected to **{target_title}** in the knowledge graph "
                    f"(its prerequisites / related topics):\n" + "\n".join(f"- {r}" for r in uniq))
        return {"response": resp, "nodes_referenced": [nid], "intent": "prerequisite_check"}

    def _list_concepts(self, query: str, engine: Any, room_id: Optional[str]) -> Dict[str, Any]:
        data = engine.get_graph_data()
        nodes = data.get("nodes", [])
        if room_id:
            nodes = [n for n in nodes if self._in_room(engine.graph.get_node(int(n["id"])), room_id)]
        if not nodes:
            return {"response": "No concepts have been ingested into this class yet.",
                    "nodes_referenced": [], "intent": "list_concepts"}
        lines, ids = [], []
        for n in nodes[:50]:
            lines.append(f"- {n.get('label') or n.get('name') or f'Node {n.get('id')}'}")
            ids.append(int(n["id"]))
        return {"response": "This class covers the following concepts:\n" + "\n".join(lines),
                "nodes_referenced": ids, "intent": "list_concepts"}


class SemanticQueryCache:
    """Persistent, feedback-aware semantic answer cache — the agent's RAG memory
    over its OWN past answers.

    A near-identical question is answered from memory with NO LLM call. Because the
    store is persisted to disk, the cache (and thus the share of questions served
    locally) *grows over time across restarts* — the agent "learns" to answer more
    questions for free. A thumbs-down prunes the offending answer so it is never
    served again, so quality improves with use too. All ops are best-effort and
    never raise into the caller."""

    def __init__(self, threshold: float = 0.95, max_size: int = 512,
                 persist_path: Optional[str] = None):
        self.threshold = threshold
        self.max_size = max_size
        self.persist_path = persist_path
        self._embs: List[np.ndarray] = []
        self._responses: List[Dict[str, Any]] = []
        if persist_path:
            self._load()

    def get(self, emb: np.ndarray) -> Optional[Dict[str, Any]]:
        if not self._embs:
            return None
        q = np.asarray(emb, dtype=np.float32)
        q = q / (np.linalg.norm(q) + 1e-9)
        E = np.vstack(self._embs)
        E = E / (np.linalg.norm(E, axis=1, keepdims=True) + 1e-9)
        sims = E @ q
        i = int(np.argmax(sims))
        return self._responses[i] if sims[i] >= self.threshold else None

    def put(self, emb: np.ndarray, response: Dict[str, Any]) -> None:
        self._embs.append(np.asarray(emb, dtype=np.float32).ravel())
        self._responses.append(response)
        if len(self._embs) > self.max_size:
            self._embs.pop(0)
            self._responses.pop(0)
        self._save()

    def prune_nodes(self, node_ids: List[Any]) -> int:
        """Drop cached answers that referenced any of these nodes (e.g. after a
        thumbs-down) so a poor answer is never served from memory again."""
        try:
            nid = {int(n) for n in node_ids if str(n).strip().lstrip("-").isdigit()}
        except Exception:
            return 0
        if not nid:
            return 0
        keep_e, keep_r, removed = [], [], 0
        for e, r in zip(self._embs, self._responses):
            refs = {int(x) for x in (r.get("nodes_referenced") or [])
                    if str(x).strip().lstrip("-").isdigit()}
            if refs & nid:
                removed += 1
                continue
            keep_e.append(e)
            keep_r.append(r)
        if removed:
            self._embs, self._responses = keep_e, keep_r
            self._save()
        return removed

    def _save(self) -> None:
        if not self.persist_path:
            return
        try:
            import json
            import os
            tmp = self.persist_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({
                    "threshold": self.threshold,
                    "embs": [e.tolist() for e in self._embs],
                    "responses": self._responses,
                }, f)
            os.replace(tmp, self.persist_path)  # atomic
        except Exception:
            pass  # cache persistence is best-effort

    def _load(self) -> None:
        if not self.persist_path:
            return
        try:
            import json
            import os
            if os.path.exists(self.persist_path):
                with open(self.persist_path, "r", encoding="utf-8") as f:
                    d = json.load(f)
                self._embs = [np.asarray(e, dtype=np.float32).ravel() for e in d.get("embs", [])]
                self._responses = list(d.get("responses", []))
        except Exception:
            self._embs, self._responses = [], []
