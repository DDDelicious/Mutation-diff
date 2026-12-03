package demo;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

class ShippingCalculatorTest {
    private final ShippingCalculator calculator = new ShippingCalculator();

    @Test
    void chargesNonMemberForSmallOrder() {
        assertEquals(1000, calculator.shippingFee(1000, false));
    }

    @Test
    void acceptsZeroSubtotal() {
        assertEquals(1000, calculator.shippingFee(0, false));
    }

    @Test
    void rejectsNegativeSubtotal() {
        assertThrows(IllegalArgumentException.class,
                () -> calculator.shippingFee(-1, false));
    }

    @Test
    void chargesImmediatelyBelowFreeShippingThreshold() {
        assertEquals(1000, calculator.shippingFee(9999, false));
    }

    @Test
    void offersFreeShippingAtThreshold() {
        assertEquals(0, calculator.shippingFee(10000, false));
    }

    @Test
    void offersFreeShippingAboveThreshold() {
        assertEquals(0, calculator.shippingFee(10001, true));
    }

    @Test
    void discountsShippingForMembers() {
        assertEquals(500, calculator.shippingFee(1000, true));
    }
}
