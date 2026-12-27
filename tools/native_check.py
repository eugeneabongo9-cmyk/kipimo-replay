"""Compare native and Python rankings under randomized inputs and frequent ties."""

from random import Random

from research.native import FastIndex
from research.retrieval import BM25


def main():
    rng = Random(779)
    vocab = ["saa", "njia", "route", "1", "2", "A", "B", "time", "treni", "za"]
    docs = [
        (str(j), " ".join(rng.choices(vocab, k=rng.randrange(1, 16))))
        for j in range(200)
    ]
    rng.shuffle(docs)
    ref = BM25(docs)
    native = FastIndex(ref)
    for k in [1, 5, 20, 250]:
        for trial in range(50):
            q = " ".join(rng.choices(vocab, k=rng.randrange(0, 10)))
            a, b = ref.search(q, k), native.search(q, k)
            if [i for i, _ in a] != [i for i, _ in b] or any(
                abs(x[1] - y[1]) > 1e-12 for x, y in zip(a, b)
            ):
                raise ValueError(f"Parity failed at k={k}, trial={trial}")
    print("PASS: 200 native ranking comparisons")


if __name__ == "__main__":
    main()
