// Exact BM25 accumulation over compact postings. No I/O or retained caller pointers.
#include <algorithm>
#include <cstdint>
#include <vector>

using Index = std::uint32_t;
struct Posting {
    const Index *docs;
    const Index *counts;
    Index length;
    double idf;
};

extern "C" int kipimo_topk(Index n, const double *norm, const Index *tie,
                             Index terms, const Posting *lists, Index k,
                             Index *ids, double *weights) noexcept {
    try {
        std::vector<double> score(n, 0.0);
        std::vector<Index> hits;
        for (Index t = 0; t < terms; ++t) {
            const auto &list = lists[t];
            for (Index i = 0; i < list.length; ++i) {
                const auto d = list.docs[i];
                const auto count = list.counts[i];
                if (d >= n || !count) return -1;
                if (!score[d]) hits.push_back(d);
                score[d] += list.idf * (2.2 * count) / (count + norm[d]);
            }
        }
        const auto size = std::min<std::size_t>(k, hits.size());
        const auto better = [&](Index a, Index b) {
            return score[a] == score[b] ? tie[a] < tie[b] : score[a] > score[b];
        };
        std::partial_sort(hits.begin(), hits.begin() + size, hits.end(), better);
        for (std::size_t i = 0; i < size; ++i) {
            ids[i] = hits[i];
            weights[i] = score[ids[i]];
        }
        return static_cast<int>(size);
    } catch (...) {
        return -2;
    }
}
