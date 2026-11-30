# PIT mutation comparison

Compare reports from the same source, PIT version and mutation configuration.
Added and removed identities are listed separately; they are not proof of better or worse tests.

## Status totals

| Status | Before | After |
| --- | ---: | ---: |
| KILLED | 1 | 2 |
| SURVIVED | 2 | 1 |
| TOTAL | 3 | 3 |

## Newly killed (matching identities) (1)

| Location | Method | Mutator | Indexes / blocks | Before | After | Killing test (after) |
| --- | --- | --- | --- | --- | --- | --- |
| demo.Calculator (Calculator.java:8) | add(II)I | org.pitest.mutationtest.engine.gregor.mutators.MathMutator | 4 / 0 | SURVIVED | KILLED | demo.CalculatorTest.testAdd |

## Changed from KILLED to another status (0)

None.

## Still SURVIVED (1)

| Location | Method | Mutator | Indexes / blocks | Before | After | Killing test (after) |
| --- | --- | --- | --- | --- | --- | --- |
| demo.Calculator (Calculator.java:12) | isPositive(I)Z | org.pitest.mutationtest.engine.gregor.mutators.ConditionalsBoundaryMutator | 3 / 0 | SURVIVED | SURVIVED |  |

## Other status changes (0)

None.

## Added identities (0)

None.

## Removed identities (0)

None.
