package demo;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;

class ShippingCalculatorTest {
    private final ShippingCalculator calculator = new ShippingCalculator();

    @Test
    void chargesNonMemberForSmallOrder() {
        assertEquals(1000, calculator.shippingFee(1000, false));
    }
}
