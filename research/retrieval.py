"""Query-aware inverted index and full-denominator retrieval metrics."""

import heapq
import math
import re
from array import array
from collections import Counter, defaultdict
from statistics import mean


def tokens(text):
    return re.findall(r"[^\W_]+", text.casefold())


class BM25:
    """Store postings only for terms occurring in a known batch of queries."""

    def __init__(self, docs, vocabulary=None):
        self.names = []
        self.lengths = array("I")
        self.postings = {}
        for key, text in docs:
            words = tokens(text)
            idx = len(self.names)
            self.names.append(key)
            self.lengths.append(len(words))
            counts = Counter(
                words if vocabulary is None else (w for w in words if w in vocabulary)
            )
            for word, n in counts.items():
                if word not in self.postings:
                    self.postings[word] = (array("I"), array("I"))
                links, freq = self.postings[word]
                links.append(idx)
                freq.append(n)
        if not self.names or len(set(self.names)) != len(self.names):
            raise ValueError("Empty or duplicated corpus")
        avg = sum(self.lengths) / len(self.names) or 1
        self.norm = array(
            "d", (1.2 * (0.25 + 0.75 * size / avg) for size in self.lengths)
        )

    def search(self, query, k=20):
        if k <= 0:
            raise ValueError("k must be positive")
        scores = defaultdict(float)
        for word in sorted(set(tokens(query))):
            if word not in self.postings:
                continue
            idx, freq = self.postings[word]
            idf = math.log((len(self.names) + 1) / (len(idx) + 0.5))
            for j, n in zip(idx, freq):
                scores[j] += idf * (2.2 * n) / (n + self.norm[j])
        best = heapq.nsmallest(k, scores, key=lambda j: (-scores[j], self.names[j]))
        return [(self.names[j], scores[j]) for j in best]


def metrics(order, relevant):
    if not relevant or len(order) != len(set(order)):
        raise ValueError("Missing gold or duplicate retrieval")
    dcg = sum(1 / math.log2(i + 2) for i, d in enumerate(order[:10]) if d in relevant)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(len(relevant), 10)))
    return {
        "ndcg10": dcg / ideal,
        "recall20": len(set(order[:20]) & relevant) / len(relevant),
        "top1": float(bool(order) and order[0] in relevant),
    }


def average(rows):
    return {k: mean(r[k] for r in rows) for k in rows[0]}


def fusion(*orders, constant=60):
    scores = defaultdict(float)
    for order in orders:
        if len(set(order)) != len(order):
            raise ValueError("Duplicate ranking")
        for rank, doc in enumerate(order, 1):
            scores[doc] += 1 / (constant + rank)
    return sorted(scores, key=lambda d: (-scores[d], d))
