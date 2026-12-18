import "vitest";

// vitest-axe 0.1 augments the legacy `Vi` namespace; declare the matcher for current Vitest.
declare module "vitest" {
  interface Assertion<T = unknown> {
    toHaveNoViolations(): T;
  }
  interface AsymmetricMatchersContaining {
    toHaveNoViolations(): unknown;
  }
}
