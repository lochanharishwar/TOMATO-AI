from backend.cache.service import (
    embedding_text,
    safe_similarity,
    sha256,
)


def test_polite_variation_normalizes():

    first = "What is a database index?"
    second = "What is a database index, please?"

    assert embedding_text(first) == embedding_text(second)

    # Exact request hashes must remain different.
    assert sha256(first) != sha256(second)


def test_preserve_meaningful_words():

    first = "What does please mean in Hindi?"

    assert embedding_text(first) == first


def test_preserve_different_subjects():

    first = "What is a database index?"
    second = "What is a database trigger?"

    assert embedding_text(first) != embedding_text(second)
    assert not safe_similarity(first, second)


def test_preserve_negation():

    first = "Is a refund allowed?"
    second = "Is a refund not allowed?"

    assert embedding_text(first) != embedding_text(second)
    assert not safe_similarity(first, second)
