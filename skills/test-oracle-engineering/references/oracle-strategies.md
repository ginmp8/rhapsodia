# Oracle Strategies

Choose the strategy that can falsify the claim with the least unsupported inference. Strategy is independent from `claim_type`.

| Strategy | Use when | Required reasoning boundary |
|---|---|---|
| `specified` | source contract directly defines expected behavior | bind expected/failure semantics to that source |
| `invariant` | a state relation must always hold | state the invariant explicitly |
| `property` | many generated inputs share one semantic property | generators create cases; the property remains the oracle |
| `model-based` | an independent state/model predicts legal behavior | freeze the model identity and relevant transition semantics |
| `metamorphic` | direct expected output is unavailable but relations across transformed inputs are known | freeze source/follow-up transformation and relation before execution |
| `differential` | independent implementations/references can be compared | freeze references, normalization, undefined/excluded cases, and decision rule; disagreement alone does not assign correctness |
| `statistical` | correctness is probabilistic or distributional | predeclare sample/repetition rule and decision threshold; report uncertainty |
| `implicit` | crash, invariant violation, sanitizer finding, or impossible state itself is the rejection signal | keep scope narrow; absence of an implicit failure rarely proves full correctness |

## Strategy quality

Record:

- `assumptions`: conditions under which the oracle is sound enough for the claim;
- `blind_spots`: plausible faults the oracle does not observe;
- `quality.soundness_assumptions` and `quality.completeness_limits` when those distinctions affect interpretation;
- optional `strength_check` when a false `proven` result is costly.

Strength checks are not code coverage. Prefer a targeted negative control, oracle-gap check, or mutation analysis only when it materially tests whether the observation would detect the relevant fault class.

### Worked recipe: ordered guard negatives and bound occurrences

An ordered guard negative case needs valid preconditions: satisfy every earlier check so the intended guard, not an earlier rejection, is what fails. Assert exact stable structured failure identity (such as error code plus field), not only a broad exception class or loose message regex. Include a positive control that must pass and a mutant without the intended guard that must be rejected.

Observed runtime synthetic example: a broad `ValueError` oracle accepts a missing-manifest guard because a wrong-digest check rejects first; an exact-code oracle with matching digest preconditions and a valid control rejects the guard-removed mutant. When multiple observations share a source line or counts are unordered, bind each expectation to occurrence identity and polarity; an unbound multiset accepts a swapped pair, while a positional oracle rejects it.

Official Python `unittest` `assertRaisesRegex` and `pytest` `match` supplement but do not replace this binding: each matches an exception class and searches message text, so it can accept the earlier wrong-digest rejection. Public ECC TDD commit `e9d7b7f` (MIT) supplies test-first discipline for the control/mutant loop, not stable failure identity or occurrence binding.

Sources: [ECC TDD workflow @ e9d7b7fea1f123b175ae11730b3ddb9af27930d9 (MIT)](https://github.com/affaan-m/everything-claude-code/blob/e9d7b7fea1f123b175ae11730b3ddb9af27930d9/skills/tdd-workflow/SKILL.md); Python docs [unittest.TestCase.assertRaisesRegex](https://docs.python.org/3/library/unittest.html#unittest.TestCase.assertRaisesRegex); pytest docs [expected exceptions](https://docs.pytest.org/en/stable/how-to/assert.html#expected-exceptions).

## Generated and LLM-assisted oracles

Generation may author verification code, but it cannot become its own source of truth. For `generated`, `inferred`, or `llm-assisted` origins, record an independent validation path such as a requirement, formal/property invariant, independent model/reference, metamorphic relation, or separately frozen evaluator.
