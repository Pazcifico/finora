import { expect, it } from "vitest";
import { headerCells, periodRange } from "./reportData";

it("preserves quoted CSV headers and rejects ambiguous mapping", () => {
  expect(headerCells('\uFEFF"date";"description;label";"amount"\r\nrow', ";")).toEqual(["date", "description;label", "amount"]);
  expect(headerCells('same,same\nrow', ",")).toEqual([]);
});
it("selects inclusive UTC calendar periods", () => {
  expect(periodRange("2024-02-13", "month")).toEqual(["2024-02-01", "2024-02-29"]);
  expect(periodRange("2024-11-13", "quarter")).toEqual(["2024-10-01", "2024-12-31"]);
});
