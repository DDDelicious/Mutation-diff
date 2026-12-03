# PIT mutation comparison

Compare reports from the same source, PIT version and mutation configuration.
Added and removed identities are listed separately; they are not proof of better or worse tests.

## Status totals

| Status | Before | After |
| --- | ---: | ---: |
| KILLED | 4 | 6 |
| SURVIVED | 2 | 0 |
| TOTAL | 6 | 6 |

## Newly killed (matching identities) (2)

| Location | Method | Mutator | Indexes / blocks | Before | After | Killing test (after) |
| --- | --- | --- | --- | --- | --- | --- |
| demo.ShippingCalculator (ShippingCalculator.java:6) | shippingFee(IZ)I | org.pitest.mutationtest.engine.gregor.mutators.ConditionalsBoundaryMutator | 4 / 0 | SURVIVED | KILLED | demo.ShippingCalculatorTest.[engine:junit-jupiter]/[class:demo.ShippingCalculatorTest]/[method:acceptsZeroSubtotal()] |
| demo.ShippingCalculator (ShippingCalculator.java:9) | shippingFee(IZ)I | org.pitest.mutationtest.engine.gregor.mutators.ConditionalsBoundaryMutator | 17 / 3 | SURVIVED | KILLED | demo.ShippingCalculatorTest.[engine:junit-jupiter]/[class:demo.ShippingCalculatorTest]/[method:offersFreeShippingAtThreshold()] |

## Changed from KILLED to another status (0)

None.

## Still SURVIVED (0)

None.

## Other status changes (0)

None.

## Added identities (0)

None.

## Removed identities (0)

None.
