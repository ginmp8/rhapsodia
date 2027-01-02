"""Causal oracle strength regression for ordered guards and bound occurrences."""

import unittest
from collections import Counter

GOOD_DIGEST = "sha256:good"
WRONG_DIGEST = "sha256:wrong"
INVALID_PAYLOAD = {"status": "invalid"}
VALID_PAYLOAD = {"status": "valid"}


class GuardError(ValueError):
    def __init__(self, code, field):
        super().__init__(f"{code}:{field}")
        self.code = code
        self.field = field


def ordered_guard(digest, payload):
    if digest != GOOD_DIGEST:
        raise ValueError("digest mismatch")
    if not isinstance(payload, dict) or payload.get("status") != "valid":
        raise GuardError("invalid_payload", "payload")
    return "accepted"


def missing_payload_guard(digest, payload):
    if digest != GOOD_DIGEST:
        raise ValueError("digest mismatch")
    return "accepted"


def broad_value_error_passes(guard):
    try:
        guard(WRONG_DIGEST, INVALID_PAYLOAD)
    except ValueError:
        return True
    return False


def exact_structured_rejection_passes(guard):
    try:
        guard(GOOD_DIGEST, INVALID_PAYLOAD)
    except GuardError as exc:
        return (exc.code, exc.field) == ("invalid_payload", "payload")
    except Exception:
        return False
    return False


def positive_accepts_valid(guard):
    try:
        return guard(GOOD_DIGEST, VALID_PAYLOAD) == "accepted"
    except Exception:
        return False


def correct_polarity_guard(digest, payload):
    if digest != GOOD_DIGEST:
        raise ValueError("digest mismatch")
    if not isinstance(payload, dict) or payload.get("status") != "valid":
        raise GuardError("invalid_payload", "payload")
    return "accepted"


def swapped_polarity_guard(digest, payload):
    if digest != GOOD_DIGEST:
        raise ValueError("digest mismatch")
    if not isinstance(payload, dict) or payload.get("status") != "valid":
        return "accepted"
    raise GuardError("invalid_payload", "payload")


def observe_guard(guard, digest, payload):
    try:
        return ("accept", guard(digest, payload))
    except GuardError as exc:
        return ("reject", exc.code, exc.field)
    except Exception as exc:
        return ("unexpected", type(exc).__name__)


def polarity_observations(swapped):
    guard = swapped_polarity_guard if swapped else correct_polarity_guard
    return tuple(
        observe_guard(guard, GOOD_DIGEST, payload)
        for payload in (INVALID_PAYLOAD, VALID_PAYLOAD)
    )


def unbound_multiset_passes(observed, expected):
    return Counter(observed) == Counter(expected)


def positional_passes(observed, expected):
    return tuple(observed) == tuple(expected)


class CausalNegativeOracleTest(unittest.TestCase):
    def test_broad_value_error_passes_both_correct_and_missing_guard_on_wrong_digest(self):
        self.assertTrue(broad_value_error_passes(ordered_guard))
        self.assertTrue(broad_value_error_passes(missing_payload_guard))

    def test_exact_structured_code_accepts_correct_guard_and_detects_missing_guard(self):
        self.assertTrue(exact_structured_rejection_passes(ordered_guard))
        self.assertFalse(exact_structured_rejection_passes(missing_payload_guard))

    def test_matching_digest_valid_payload_positive_passes_both(self):
        self.assertTrue(positive_accepts_valid(ordered_guard))
        self.assertTrue(positive_accepts_valid(missing_payload_guard))

    def test_unbound_multiset_accepts_both_ordered_and_polarity_swapped_observations(self):
        expected = (
            ("reject", "invalid_payload", "payload"),
            ("accept", "accepted"),
        )
        self.assertTrue(unbound_multiset_passes(polarity_observations(swapped=False), expected))
        self.assertTrue(unbound_multiset_passes(polarity_observations(swapped=True), expected))

    def test_position_bound_expectation_rejects_polarity_swapped_mutant(self):
        expected = (
            ("reject", "invalid_payload", "payload"),
            ("accept", "accepted"),
        )
        self.assertTrue(positional_passes(polarity_observations(swapped=False), expected))
        self.assertFalse(positional_passes(polarity_observations(swapped=True), expected))


if __name__ == "__main__":
    unittest.main()
