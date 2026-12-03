package demo;

/** A small shipping rule used to compare two test suites against the same code. */
public final class ShippingCalculator {
    public int shippingFee(int subtotalCents, boolean member) {
        if (subtotalCents < 0) {
            throw new IllegalArgumentException("Subtotal must not be negative");
        }
        if (subtotalCents >= 10000) {
            return 0;
        }
        return member ? 500 : 1000;
    }
}
