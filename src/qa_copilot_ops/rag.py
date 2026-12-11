"""Lightweight offline BM25-style RAG retriever over versioned QA specs & runbooks.

Why this exists:
    Plain LLM prompting hallucinates domain business limits (e.g., SEPA SCT Inst
    15,000 EUR threshold or WCAG 2.2 AA contrast rules) and fabricates requirement IDs.
    Retrieving versioned Markdown specifications from Git ensures every drafted test case
    and triage verdict carries verifiable `doc_id` source citations.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from qa_copilot_ops.config import PROJECT_ROOT

_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "are",
        "must",
        "should",
        "when",
        "into",
        "only",
        "all",
        "any",
        "not",
        "can",
        "will",
        "via",
        "per",
    }
)

_DOC_ID_PATTERN = re.compile(r"\b((?:REQ|RUNBOOK)-[A-Z0-9]+-\d+)\b", re.IGNORECASE)
_TOKEN_PATTERN = re.compile(r"[a-zA-Z0-9_.\-]+")


def _tokenize(text: str) -> list[str]:
    tokens = [tok.lower() for tok in _TOKEN_PATTERN.findall(text)]
    return [tok for tok in tokens if len(tok) > 1 and tok not in _STOPWORDS]


@dataclass(frozen=True)
class KnowledgeChunk:
    """Indexed specification document with extracted clause metadata."""

    doc_id: str
    title: str
    file_name: str
    content: str
    clauses: tuple[str, ...]


@dataclass(frozen=True)
class RetrievedContext:
    """Scored RAG match returned to an AI workflow for grounded citation."""

    doc_id: str
    title: str
    relevance_score: float
    matched_clauses: tuple[str, ...]
    excerpt: str


class KnowledgeBaseRAG:
    """Deterministic BM25 + explicit ID boost retriever over Markdown knowledge files."""

    def __init__(self, kb_dir: Path | None = None) -> None:
        self.kb_dir = kb_dir or (PROJECT_ROOT / "data" / "knowledge_base")
        self._chunks: list[KnowledgeChunk] = []
        self._doc_freqs: Counter[str] = Counter()
        self._chunk_tokens: list[Counter[str]] = []
        self._avg_len: float = 1.0
        self._load()

    def _load(self) -> None:
        if not self.kb_dir.exists():
            return
        files = sorted(self.kb_dir.glob("*.md"))
        total_len = 0
        for path in files:
            raw = path.read_text(encoding="utf-8")
            first_line = next((ln.strip("# ").strip() for ln in raw.splitlines() if ln.strip()), path.stem)
            id_match = _DOC_ID_PATTERN.search(first_line) or _DOC_ID_PATTERN.search(path.stem)
            doc_id = id_match.group(1).upper() if id_match else path.stem.upper()
            clauses = tuple(
                m.group(1).upper()
                for m in re.finditer(r"\b(AC-[A-Z0-9]+-\d+|WCAG\s+\d+\.\d+\.\d+)\b", raw)
            )
            chunk = KnowledgeChunk(
                doc_id=doc_id,
                title=first_line,
                file_name=path.name,
                content=raw,
                clauses=tuple(dict.fromkeys(clauses)),
            )
            tokens = _tokenize(raw)
            counts = Counter(tokens)
            for term in counts:
                self._doc_freqs[term] += 1
            total_len += max(len(tokens), 1)
            self._chunks.append(chunk)
            self._chunk_tokens.append(counts)

        if self._chunks:
            self._avg_len = total_len / len(self._chunks)

    @property
    def known_doc_ids(self) -> set[str]:
        return {chunk.doc_id for chunk in self._chunks}

    def get_document(self, doc_id: str) -> KnowledgeChunk | None:
        normalized = doc_id.strip().upper()
        for chunk in self._chunks:
            if chunk.doc_id == normalized:
                return chunk
        return None

    def retrieve(self, query: str, top_k: int = 3, min_score: float = 0.35) -> list[RetrievedContext]:
        """Return top-k relevant specification documents using BM25 + ID exact-match boost."""
        if not self._chunks or not query.strip():
            return []

        query_tokens = _tokenize(query)
        explicit_ids = {m.group(1).upper() for m in _DOC_ID_PATTERN.finditer(query)}
        n_docs = len(self._chunks)
        k1 = 1.5
        b = 0.75

        scored: list[tuple[float, KnowledgeChunk]] = []
        for idx, chunk in enumerate(self._chunks):
            tf_counter = self._chunk_tokens[idx]
            doc_len = max(sum(tf_counter.values()), 1)
            score = 0.0
            for term in query_tokens:
                tf = tf_counter.get(term, 0)
                if tf == 0:
                    continue
                df = self._doc_freqs.get(term, 0)
                idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
                denom = tf + k1 * (1.0 - b + b * (doc_len / self._avg_len))
                score += idf * ((tf * (k1 + 1.0)) / denom)

            if chunk.doc_id in explicit_ids:
                score += 6.0

            if score >= min_score:
                scored.append((score, chunk))

        scored.sort(key=lambda item: (-item[0], item[1].doc_id))
        results: list[RetrievedContext] = []
        for raw_score, chunk in scored[:top_k]:
            normalized = round(min(1.0, raw_score / 8.0), 3)
            lines = [ln.strip() for ln in chunk.content.splitlines() if ln.strip() and not ln.startswith("#")]
            excerpt = " ".join(lines[:4])[:380]
            results.append(
                RetrievedContext(
                    doc_id=chunk.doc_id,
                    title=chunk.title,
                    relevance_score=max(normalized, 0.15),
                    matched_clauses=chunk.clauses[:4],
                    excerpt=excerpt,
                )
            )
        return results
