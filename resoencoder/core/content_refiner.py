"""
resoencoder/core/content_refiner.py
====================================
FREE, regex/keyword-based refiner for generated quiz & exercise content.

Mirrors the cost-mitigation philosophy of RegexCommandParser: routine, surgical
edits to generated content are handled locally with ZERO LLM API calls. Only
truly open-ended rewrites would ever need a paid model — these deterministic
operations cover the common teacher edits (remove, reorder, fix answer, edit
text, adjust difficulty/time) for free.

Supported quiz edits:
  - remove / delete question N
  - keep only question N
  - shuffle questions
  - shuffle options (per question, or "question N")
  - set question N answer to <A|B|C|D>
  - change question N to: <new text>
  - change question N option <A|B|C|D> to: <new text>
  - set question N explanation to: <new text>

Supported exercise edits:
  - remove / delete exercise N
  - keep only exercise N
  - shuffle exercises
  - change exercise N title to: <new text>
  - set exercise N time to <minutes>
  - change exercise N problem to: <new text>
  - change exercise N description to: <new text>
"""

import re
import random
import logging
from copy import deepcopy
from typing import Dict, Any, List, Optional, Tuple

logger = logging.getLogger("content_refiner")

_LETTER_TO_IDX = {"a": 0, "b": 1, "c": 2, "d": 3}


class RegexContentRefiner:
    """Deterministic, LLM-free editor for quiz/exercise JSON artifacts."""

    # ── Quiz patterns ────────────────────────────────────────────────────────
    P_REMOVE_Q = re.compile(r"\b(?:remove|delete|drop|cut)\s+(?:question|q)\s*#?\s*(\d+)", re.I)
    P_KEEP_Q = re.compile(r"\bkeep\s+only\s+(?:question|q)\s*#?\s*(\d+)", re.I)
    P_SHUFFLE_Q = re.compile(r"\bshuffle\s+(?:the\s+)?questions\b", re.I)
    P_SHUFFLE_OPTS_ALL = re.compile(r"\bshuffle\s+(?:the\s+)?(?:options|answers|choices)\b", re.I)
    P_SHUFFLE_OPTS_ONE = re.compile(r"\bshuffle\s+(?:question|q)\s*#?\s*(\d+)\s+(?:options|answers|choices)", re.I)
    P_SET_ANSWER = re.compile(
        r"\b(?:set|make|mark|change)\s+(?:question|q)\s*#?\s*(\d+)\s+(?:answer|correct(?:\s+answer)?)\s*(?:to|is|as|=)?\s*(?:option\s*)?([a-dA-D])\b",
        re.I,
    )
    P_EDIT_OPTION = re.compile(
        r"\b(?:change|edit|set|rewrite)\s+(?:question|q)\s*#?\s*(\d+)\s+option\s+([a-dA-D])\s+to\s*:?\s*(.+)",
        re.I,
    )
    P_EDIT_EXPLANATION = re.compile(
        r"\b(?:set|change|edit|rewrite)\s+(?:question|q)\s*#?\s*(\d+)\s+explanation\s+to\s*:?\s*(.+)",
        re.I,
    )
    P_EDIT_QUESTION = re.compile(
        r"\b(?:change|rename|rewrite|edit)\s+(?:question|q)\s*#?\s*(\d+)\s+(?:text\s+)?to\s*:?\s*(.+)",
        re.I,
    )

    # ── Exercise patterns ────────────────────────────────────────────────────
    P_REMOVE_EX = re.compile(r"\b(?:remove|delete|drop|cut)\s+(?:exercise|ex)\s*#?\s*(\d+)", re.I)
    P_KEEP_EX = re.compile(r"\bkeep\s+only\s+(?:exercise|ex)\s*#?\s*(\d+)", re.I)
    P_SHUFFLE_EX = re.compile(r"\bshuffle\s+(?:the\s+)?exercises\b", re.I)
    P_EX_TITLE = re.compile(r"\b(?:change|rename|set|edit)\s+(?:exercise|ex)\s*#?\s*(\d+)\s+title\s+to\s*:?\s*(.+)", re.I)
    P_EX_TIME = re.compile(r"\b(?:set|change)\s+(?:exercise|ex)\s*#?\s*(\d+)\s+(?:time|duration|minutes)\s*(?:to|=)?\s*(\d+)", re.I)
    P_EX_PROBLEM = re.compile(r"\b(?:change|set|edit|rewrite)\s+(?:exercise|ex)\s*#?\s*(\d+)\s+problem\s+to\s*:?\s*(.+)", re.I)
    P_EX_DESC = re.compile(r"\b(?:change|set|edit|rewrite)\s+(?:exercise|ex)\s*#?\s*(\d+)\s+description\s+to\s*:?\s*(.+)", re.I)

    QUIZ_HELP = (
        "Free edits I can apply to a quiz: 'remove question 3', 'keep only question 2', "
        "'shuffle questions', 'shuffle options', 'set question 2 answer to C', "
        "'change question 1 to: <text>', 'change question 1 option B to: <text>', "
        "'set question 2 explanation to: <text>'."
    )
    EX_HELP = (
        "Free edits I can apply to exercises: 'remove exercise 2', 'keep only exercise 1', "
        "'shuffle exercises', 'change exercise 1 title to: <text>', 'set exercise 2 time to 15', "
        "'change exercise 1 problem to: <text>', 'change exercise 1 description to: <text>'."
    )

    # ──────────────────────────────────────────────────────────────────────────
    # Quiz refinement
    # ──────────────────────────────────────────────────────────────────────────
    def refine_quiz(self, quiz: Dict[str, Any], instruction: str) -> Dict[str, Any]:
        """Apply a deterministic edit to a quiz. Returns {content, applied, message}."""
        text = (instruction or "").strip()
        q = deepcopy(quiz)
        questions: List[Dict[str, Any]] = q.get("questions", []) or []
        n = len(questions)

        def idx(group: str) -> Optional[int]:
            i = int(group) - 1  # teacher uses 1-based
            return i if 0 <= i < n else None

        m = self.P_REMOVE_Q.search(text)
        if m:
            i = idx(m.group(1))
            if i is None:
                return self._fail(q, f"Question {m.group(1)} doesn't exist (quiz has {n}).")
            removed = questions.pop(i)
            q["questions"] = questions
            return self._ok(q, f"Removed question {m.group(1)}: \"{removed.get('question','')[:50]}…\"")

        m = self.P_KEEP_Q.search(text)
        if m:
            i = idx(m.group(1))
            if i is None:
                return self._fail(q, f"Question {m.group(1)} doesn't exist (quiz has {n}).")
            q["questions"] = [questions[i]]
            return self._ok(q, f"Kept only question {m.group(1)}.")

        m = self.P_SHUFFLE_OPTS_ONE.search(text)
        if m:
            i = idx(m.group(1))
            if i is None:
                return self._fail(q, f"Question {m.group(1)} doesn't exist (quiz has {n}).")
            self._shuffle_options(questions[i])
            q["questions"] = questions
            return self._ok(q, f"Shuffled options for question {m.group(1)}.")

        if self.P_SHUFFLE_OPTS_ALL.search(text):
            for ques in questions:
                self._shuffle_options(ques)
            q["questions"] = questions
            return self._ok(q, "Shuffled options for all questions.")

        if self.P_SHUFFLE_Q.search(text):
            random.shuffle(questions)
            q["questions"] = questions
            return self._ok(q, "Shuffled question order.")

        m = self.P_SET_ANSWER.search(text)
        if m:
            i = idx(m.group(1))
            if i is None:
                return self._fail(q, f"Question {m.group(1)} doesn't exist (quiz has {n}).")
            opt_idx = _LETTER_TO_IDX[m.group(2).lower()]
            opts = questions[i].get("options", [])
            if opt_idx >= len(opts):
                return self._fail(q, f"Question {m.group(1)} has no option {m.group(2).upper()}.")
            questions[i]["correct_answer"] = opts[opt_idx]
            q["questions"] = questions
            return self._ok(q, f"Set question {m.group(1)} answer to {m.group(2).upper()}.")

        m = self.P_EDIT_OPTION.search(text)
        if m:
            i = idx(m.group(1))
            if i is None:
                return self._fail(q, f"Question {m.group(1)} doesn't exist (quiz has {n}).")
            opt_idx = _LETTER_TO_IDX[m.group(2).lower()]
            opts = questions[i].get("options", [])
            if opt_idx >= len(opts):
                return self._fail(q, f"Question {m.group(1)} has no option {m.group(2).upper()}.")
            old_was_correct = opts[opt_idx] == questions[i].get("correct_answer")
            opts[opt_idx] = m.group(3).strip()
            if old_was_correct:
                questions[i]["correct_answer"] = opts[opt_idx]  # keep correctness pointer valid
            questions[i]["options"] = opts
            q["questions"] = questions
            return self._ok(q, f"Updated question {m.group(1)} option {m.group(2).upper()}.")

        m = self.P_EDIT_EXPLANATION.search(text)
        if m:
            i = idx(m.group(1))
            if i is None:
                return self._fail(q, f"Question {m.group(1)} doesn't exist (quiz has {n}).")
            questions[i]["explanation"] = m.group(2).strip()
            q["questions"] = questions
            return self._ok(q, f"Updated explanation for question {m.group(1)}.")

        m = self.P_EDIT_QUESTION.search(text)
        if m:
            i = idx(m.group(1))
            if i is None:
                return self._fail(q, f"Question {m.group(1)} doesn't exist (quiz has {n}).")
            questions[i]["question"] = m.group(2).strip()
            q["questions"] = questions
            return self._ok(q, f"Rewrote question {m.group(1)}.")

        return self._fail(q, f"I couldn't parse that as a free edit. {self.QUIZ_HELP}")

    # ──────────────────────────────────────────────────────────────────────────
    # Exercise refinement
    # ──────────────────────────────────────────────────────────────────────────
    def refine_exercises(self, payload: Dict[str, Any], instruction: str) -> Dict[str, Any]:
        """Apply a deterministic edit to an exercises payload {exercises: [...]}."""
        text = (instruction or "").strip()
        p = deepcopy(payload)
        exercises: List[Dict[str, Any]] = p.get("exercises", []) or []
        n = len(exercises)

        def idx(group: str) -> Optional[int]:
            i = int(group) - 1
            return i if 0 <= i < n else None

        m = self.P_REMOVE_EX.search(text)
        if m:
            i = idx(m.group(1))
            if i is None:
                return self._fail_ex(p, f"Exercise {m.group(1)} doesn't exist (set has {n}).")
            removed = exercises.pop(i)
            p["exercises"] = exercises
            return self._ok_ex(p, f"Removed exercise {m.group(1)}: \"{removed.get('title','')[:50]}…\"")

        m = self.P_KEEP_EX.search(text)
        if m:
            i = idx(m.group(1))
            if i is None:
                return self._fail_ex(p, f"Exercise {m.group(1)} doesn't exist (set has {n}).")
            p["exercises"] = [exercises[i]]
            return self._ok_ex(p, f"Kept only exercise {m.group(1)}.")

        if self.P_SHUFFLE_EX.search(text):
            random.shuffle(exercises)
            p["exercises"] = exercises
            return self._ok_ex(p, "Shuffled exercise order.")

        m = self.P_EX_TITLE.search(text)
        if m:
            i = idx(m.group(1))
            if i is None:
                return self._fail_ex(p, f"Exercise {m.group(1)} doesn't exist (set has {n}).")
            exercises[i]["title"] = m.group(2).strip()
            p["exercises"] = exercises
            return self._ok_ex(p, f"Updated exercise {m.group(1)} title.")

        m = self.P_EX_TIME.search(text)
        if m:
            i = idx(m.group(1))
            if i is None:
                return self._fail_ex(p, f"Exercise {m.group(1)} doesn't exist (set has {n}).")
            exercises[i]["estimated_time_minutes"] = int(m.group(2))
            p["exercises"] = exercises
            return self._ok_ex(p, f"Set exercise {m.group(1)} time to {m.group(2)} minutes.")

        m = self.P_EX_PROBLEM.search(text)
        if m:
            i = idx(m.group(1))
            if i is None:
                return self._fail_ex(p, f"Exercise {m.group(1)} doesn't exist (set has {n}).")
            exercises[i]["problem"] = m.group(2).strip()
            p["exercises"] = exercises
            return self._ok_ex(p, f"Updated exercise {m.group(1)} problem statement.")

        m = self.P_EX_DESC.search(text)
        if m:
            i = idx(m.group(1))
            if i is None:
                return self._fail_ex(p, f"Exercise {m.group(1)} doesn't exist (set has {n}).")
            exercises[i]["description"] = m.group(2).strip()
            p["exercises"] = exercises
            return self._ok_ex(p, f"Updated exercise {m.group(1)} description.")

        return self._fail_ex(p, f"I couldn't parse that as a free edit. {self.EX_HELP}")

    # ── helpers ────────────────────────────────────────────────────────────────
    @staticmethod
    def _shuffle_options(question: Dict[str, Any]) -> None:
        opts = question.get("options", [])
        if len(opts) < 2:
            return
        correct = question.get("correct_answer")
        random.shuffle(opts)
        question["options"] = opts
        # correct_answer is stored as text, so it remains valid after a shuffle
        if correct not in opts and opts:
            question["correct_answer"] = opts[0]

    @staticmethod
    def _ok(content: Dict[str, Any], message: str) -> Dict[str, Any]:
        return {"content": content, "applied": True, "message": message}

    @staticmethod
    def _fail(content: Dict[str, Any], message: str) -> Dict[str, Any]:
        return {"content": content, "applied": False, "message": message}

    @staticmethod
    def _ok_ex(content: Dict[str, Any], message: str) -> Dict[str, Any]:
        return {"content": content, "applied": True, "message": message}

    @staticmethod
    def _fail_ex(content: Dict[str, Any], message: str) -> Dict[str, Any]:
        return {"content": content, "applied": False, "message": message}
