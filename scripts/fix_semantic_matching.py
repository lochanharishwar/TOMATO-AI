from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# 1. Normalize harmless wording differences before
# generating embeddings. Preserve original request hashes.

path = ROOT / "backend/cache/service.py"
source = path.read_text(encoding="utf-8")

normalizer = r'''
def embedding_text(text):

    text = re.sub(r"\s+", " ", text).strip()

    # Remove explicit courtesy phrases only.
    text = re.sub(
        r"^please,\s+",
        "",
        text,
        flags=re.IGNORECASE,
    )

    text = re.sub(
        r",\s*please(?=[.!?]?$)",
        "",
        text,
        flags=re.IGNORECASE,
    )

    return text.strip()


'''

if "def embedding_text(" not in source:

    marker = "def safe_similarity("

    if marker not in source:
        raise RuntimeError("Cache similarity function not found")

    source = source.replace(
        marker,
        normalizer + marker,
        1,
    )

source = source.replace(
    "embedding = await create_embedding(prompt)",
    "embedding = await create_embedding(embedding_text(prompt))",
)

# Old cache entries must not be compared with
# embeddings generated using the new normalization.

source = source.replace(
    '"cache_version": 1,',
    '"cache_version": 2,',
)

if "match_type: str | None = None" not in source:

    source = source.replace(
        '    status: str = "miss"',
        '    status: str = "miss"\n'
        '    match_type: str | None = None',
        1,
    )

if 'result.match_type = "exact"' not in source:

    source = source.replace(
        "result.similarity = 1.0",
        'result.similarity = 1.0\n'
        '            result.match_type = "exact"',
        1,
    )

if 'result.match_type = "semantic"' not in source:

    source = source.replace(
        "result.similarity = similarity",
        'result.similarity = similarity\n'
        '                result.match_type = "semantic"',
        1,
    )

# Track the closest candidate even when it fails
# the configured similarity or keyword constraints.

marker = '            similarity = float(candidate["similarity"])'

if "best_similarity = result.similarity" not in source:

    source = source.replace(
        marker,
        marker + '''

            best_similarity = result.similarity

            if (
                best_similarity is None
                or similarity > best_similarity
            ):
                result.similarity = similarity
''',
        1,
    )

required = [
    "create_embedding(embedding_text(prompt))",
    '"cache_version": 2',
    'result.match_type = "exact"',
    'result.match_type = "semantic"',
]

for item in required:
    if item not in source:
        raise RuntimeError("Cache integration incomplete")

path.write_text(source, encoding="utf-8")

print("Embedding normalization installed.")
print("Original request hashes preserved.")
print("Similarity threshold unchanged.")
print("Cache isolation unchanged.")

# 2. Expose the real cache matching mechanism.

path = ROOT / "backend/gateway/router.py"
source = path.read_text(encoding="utf-8")

marker = '"X-Tomato-Cache": "hit",'

if '"X-Tomato-Cache-Match":' not in source:

    source = source.replace(
        marker,
        marker + '''
                    "X-Tomato-Cache-Match": (
                        cache_result.match_type or "unknown"
                    ),''',
        1,
    )

if 'headers["X-Tomato-Cache-Similarity"]' not in source:

    marker = "    if body.stream and validator is None:"

    source = source.replace(
        marker,
        '''    if (
        cache_result is not None
        and cache_result.similarity is not None
    ):
        headers["X-Tomato-Cache-Similarity"] = str(
            cache_result.similarity
        )

''' + marker,
        1,
    )

path.write_text(source, encoding="utf-8")

print("Cache matching diagnostics installed.")

# 3. Verify exact and semantic hits separately.

path = ROOT / "scripts/verify_guardrails.py"
source = path.read_text(encoding="utf-8")

marker = '            assert exact.headers["X-Tomato-Cache"] == "hit"'

if 'exact.headers["X-Tomato-Cache-Match"]' not in source:

    source = source.replace(
        marker,
        marker + '''
            assert (
                exact.headers["X-Tomato-Cache-Match"]
                == "exact"
            )''',
        1,
    )

marker = '            assert similar.headers["X-Tomato-Cache"] == "hit"'

if 'similar.headers["X-Tomato-Cache-Match"]' not in source:

    source = source.replace(
        marker,
        '''            print(
                "Semantic lookup status:",
                similar.headers.get("X-Tomato-Cache"),
            )

            print(
                "Candidate similarity:",
                similar.headers.get(
                    "X-Tomato-Cache-Similarity",
                    "unavailable",
                ),
            )

            print(
                "Match mechanism:",
                similar.headers.get("X-Tomato-Cache-Match"),
            )

''' + marker + '''
            assert (
                similar.headers["X-Tomato-Cache-Match"]
                == "semantic"
            )
''',
        1,
    )

path.write_text(source, encoding="utf-8")

print("Exact and semantic match verification updated.")

# 4. Add normalization safety tests.

path = ROOT / "backend/tests/test_cache_normalization.py"

path.write_text(
    '''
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
'''.lstrip(),
    encoding="utf-8",
)

print("Normalization safety tests created.")