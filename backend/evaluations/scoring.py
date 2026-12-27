import json
import unicodedata


def normalize(value):

    return " ".join(
        unicodedata.normalize(
            "NFKC", value
        ).casefold().split()
    )


def score_output(actual, expected):

    if not isinstance(actual, str):
        return 0.0

    if isinstance(expected, str):

        return float(
            normalize(actual) == normalize(expected)
        )

    try:
        parsed = json.loads(actual)

    except (ValueError, TypeError):
        return 0.0

    return float(
        type(parsed) is type(expected)
        and parsed == expected
    )