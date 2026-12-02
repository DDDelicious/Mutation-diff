# PIT mutation comparison

Compare reports from the same source, PIT version and mutation configuration.
Added and removed identities are listed separately; they are not proof of better or worse tests.

## Filter scope

Totals and changes below cover only the selected identities.
- Class patterns (case-sensitive glob, OR): demo.Calculator
- Statuses (match either report, OR): KILLED
Both sides of each selected identity are retained.

## Status totals

| Status | Before | After |
| --- | ---: | ---: |
| KILLED | 1 | 1 |
| SURVIVED | 1 | 1 |
| TOTAL | 2 | 2 |

## Newly killed (matching identities) (1)

| Location | Method | Mutator | Indexes / blocks | Before | After | Killing test (after) |
| --- | --- | --- | --- | --- | --- | --- |
| demo.Calculator (Calculator.java:12) | calculate(I)I | example.MathMutator | 1 / 0 | SURVIVED | KILLED | demo.CalculatorTest.check |

## Changed from KILLED to another status (1)

| Location | Method | Mutator | Indexes / blocks | Before | After | Killing test (after) |
| --- | --- | --- | --- | --- | --- | --- |
| demo.Calculator (Calculator.java:12) | calculate(I)I | example.MathMutator | 2 / 0 | KILLED | SURVIVED |  |

## Still SURVIVED (0)

None.

## Other status changes (0)

None.

## Added identities (0)

None.

## Removed identities (0)

None.
