"""Skills pedagógicas y base de conocimiento: carga desde disco y búsqueda.

Las skills (``skills/<id>/SKILL.md`` + ``interventions.yaml``) y las fichas de
conocimiento (``knowledge/*.md``) son datos editables por docentes; el código solo
las carga, las indexa y las ofrece al agente.
"""
from __future__ import annotations

import math
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

import yaml
from pydantic import BaseModel, Field

from ..acoustics.compare import Target


class Intervention(BaseModel):
    id: str
    skill_id: str
    title: str
    addresses: list[str]
    when: dict[str, str] = Field(default_factory=dict)
    difficulty: int = 1
    instruction: str
    rationale: str = ""
    principle_refs: list[str] = Field(default_factory=list)
    cautions: str = ""
    requires_intent_check: bool = False
    target: Target
    follow_ups: dict[str, list[str]] = Field(default_factory=dict)


class Skill(BaseModel):
    id: str
    name: str
    description: str
    activation_events: list[str] = Field(default_factory=list)
    activation_goals: list[str] = Field(default_factory=list)
    expressive_events: list[str] = Field(default_factory=list)
    required_metrics: list[str] = Field(default_factory=list)
    always_available: bool = False
    body: str
    interventions: list[Intervention] = Field(default_factory=list)


class KnowledgeCard(BaseModel):
    id: str
    title: str
    topics: list[str]
    evidence: str
    sources: list[str]
    body: str


def _split_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    if not text.startswith("---"):
        return {}, text
    _, fm, body = text.split("---", 2)
    return yaml.safe_load(fm) or {}, body.strip()


def _tokens(text: str) -> list[str]:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return [t[:7] for t in re.findall(r"[a-z0-9]{3,}", text)]  # prefijo: aproxima plurales y conjugaciones


class Library:
    def __init__(self, skills_dir: Path, knowledge_dir: Path):
        self.skills: dict[str, Skill] = {}
        self.interventions: dict[str, Intervention] = {}
        self.cards: dict[str, KnowledgeCard] = {}
        self.bibliography: dict[str, dict[str, str]] = {}

        for path in sorted(skills_dir.glob("*/SKILL.md")):
            fm, body = _split_frontmatter(path.read_text())
            act = fm.get("activation") or {}
            skill = Skill(
                id=fm["id"],
                name=fm["name"],
                description=fm["description"],
                activation_events=act.get("events") or [],
                activation_goals=act.get("goals") or [],
                expressive_events=fm.get("expressive_events") or [],
                required_metrics=fm.get("required_metrics") or [],
                always_available=bool(fm.get("always_available")),
                body=body,
            )
            catalog = path.parent / "interventions.yaml"
            if catalog.exists():
                for raw in yaml.safe_load(catalog.read_text()) or []:
                    iv = Intervention(skill_id=skill.id, **raw)
                    if iv.id in self.interventions:
                        raise ValueError(f"Intervención duplicada: {iv.id}")
                    skill.interventions.append(iv)
                    self.interventions[iv.id] = iv
            self.skills[skill.id] = skill

        bib = knowledge_dir / "bibliography.yaml"
        if bib.exists():
            self.bibliography = yaml.safe_load(bib.read_text()) or {}
        for path in sorted(knowledge_dir.glob("*.md")):
            fm, body = _split_frontmatter(path.read_text())
            if "id" in fm:
                self.cards[fm["id"]] = KnowledgeCard(
                    id=fm["id"], title=fm["title"], topics=fm.get("topics") or [], evidence=fm.get("evidence", ""), sources=fm.get("sources") or [], body=body
                )

        # índice BM25 sobre título + temas (con más peso) + cuerpo
        self._docs = {cid: _tokens(f"{c.title} {' '.join(c.topics)} " * 3 + c.body) for cid, c in self.cards.items()}
        self._heads = {cid: set(_tokens(f"{c.title} {' '.join(c.topics)}")) for cid, c in self.cards.items()}
        n = max(1, len(self._docs))
        df: dict[str, int] = {}
        for toks in self._docs.values():
            for t in set(toks):
                df[t] = df.get(t, 0) + 1
        self._idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}
        self._avg_len = sum(len(t) for t in self._docs.values()) / n

    # --- skills ---------------------------------------------------------------

    def skill_index(self) -> list[dict[str, Any]]:
        return [
            {"id": s.id, "name": s.name, "description": s.description, "events": s.activation_events, "interventions": len(s.interventions)}
            for s in self.skills.values()
        ]

    def skills_for(self, event_types: set[str], goal_text: str = "") -> list[str]:
        """Skills sugeridas por los eventos presentes y por lo que pidió el alumno."""
        goal = " ".join(_tokens(goal_text))
        out = []
        for s in self.skills.values():
            by_event = bool(event_types & set(s.activation_events))
            by_goal = any(" ".join(_tokens(g)) in goal for g in s.activation_goals) if goal else False
            if by_event or by_goal:
                out.append(s.id)
        return out

    def expressive_event_types(self) -> set[str]:
        return {e for s in self.skills.values() for e in s.expressive_events}

    def interventions_for(self, event_type: str, direction: Optional[str] = None) -> list[Intervention]:
        out = []
        for iv in self.interventions.values():
            if event_type not in iv.addresses:
                continue
            if "direction" in iv.when and direction and iv.when["direction"] != direction:
                continue
            out.append(iv)
        return out

    # --- conocimiento ---------------------------------------------------------

    def source(self, ref: str) -> dict[str, str]:
        b = self.bibliography.get(ref)
        if not b:
            return {"id": ref, "citation": "", "status": "pendiente de verificación"}
        return {"id": ref, **b}

    def search(self, query: str, k: int = 3) -> list[dict[str, Any]]:
        q = _tokens(query)
        scored = []
        for cid, toks in self._docs.items():
            score = 0.0
            for t in set(q):
                tf = toks.count(t)
                if tf:
                    score += self._idf.get(t, 0.0) * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * len(toks) / self._avg_len))
            score += 2.0 * len(set(q) & self._heads[cid])  # coincidir con el título o los temas pesa más
            if score > 0:
                scored.append((score, cid))
        out = []
        for score, cid in sorted(scored, reverse=True)[:k]:
            c = self.cards[cid]
            out.append(
                {
                    "id": c.id,
                    "title": c.title,
                    "evidence": c.evidence,
                    "content": c.body,
                    "sources": [self.source(r) for r in c.sources],
                    "score": round(score, 2),
                }
            )
        return out


@lru_cache
def get_library(skills_dir: Path, knowledge_dir: Path) -> Library:
    return Library(skills_dir, knowledge_dir)
