import os
import re
import math
from collections import Counter


class PolicyVectorRetriever:
    """Lightweight retrieval over internal procurement policy rules using cosine similarity."""

    def __init__(self, policy_path: str = "data/procurement_policy.txt"):
        self.policy_path = policy_path
        self.chunks = self._load_and_chunk()
        self.doc_vectors = [self._to_vector(c) for c in self.chunks]

    def _tokenize(self, text: str) -> list[str]:
        return re.findall(r"[a-z0-9_]+", text.lower())

    def _to_vector(self, text: str) -> Counter:
        return Counter(self._tokenize(text))

    def _cosine_similarity(self, v1: Counter, v2: Counter) -> float:
        common = set(v1.keys()) & set(v2.keys())
        dot = sum(v1[k] * v2[k] for k in common)
        norm1 = math.sqrt(sum(val * val for val in v1.values()))
        norm2 = math.sqrt(sum(val * val for val in v2.values()))
        if norm1 == 0 or norm2 == 0:
            return 0.0
        return dot / (norm1 * norm2)

    def _load_and_chunk(self) -> list[str]:
        if not os.path.exists(self.policy_path):
            return [
                "POLICY-01: Flag any unit price variance against approved PO.",
                "POLICY-02: Flag duplicate invoice numbers.",
            ]
        with open(self.policy_path, "r", encoding="utf-8") as f:
            lines = [line.strip() for line in f.readlines() if line.strip()]
        return lines

    def retrieve_relevant_policies(self, query: str, top_k: int = 2) -> list[dict]:
        q_vec = self._to_vector(query)
        scored = []
        for idx, chunk in enumerate(self.chunks):
            score = self._cosine_similarity(q_vec, self.doc_vectors[idx])
            scored.append({"policy": chunk, "score": round(score, 3)})
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]
