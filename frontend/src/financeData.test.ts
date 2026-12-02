import { expect, it } from "vitest";
import { chartScale, formatAmount, formatPercent, minorUnits } from "./financeData";

it("keeps cents exact even beyond the safe integer range", () => {
  expect(minorUnits("0.10") + minorUnits("0.20")).toBe(30n);
  expect(minorUnits("9999999999999999.99")).toBe(999999999999999999n);
  expect(formatAmount("9999999999999999.99", "USD", "en-US")).toBe("$9,999,999,999,999,999.99");
  expect(formatAmount("-0.01", "BRL", "pt-BR")).toMatch(/^-R\$\s0,01$/);
});

it("preserves cents on each side of Number.MAX_SAFE_INTEGER", () => {
  expect(minorUnits("90071992547409.91")).toBe(BigInt(Number.MAX_SAFE_INTEGER));
  expect(minorUnits("90071992547409.92") - minorUnits("90071992547409.91")).toBe(1n);
  expect(formatAmount("90071992547409.93", "USD", "en-US")).toBe("$90,071,992,547,409.93");
  expect(formatPercent(-9007199254740993n, "en-US")).toBe("-90,071,992,547,409.93%");
  const scale = chartScale(["-9999999999999999.99", "9999999999999999.99"]);
  expect(scale("9999999999999999.99")).toBeLessThanOrEqual(1_000_000);
  expect(scale("-9999999999999999.99")).toBeLessThan(0);
});
