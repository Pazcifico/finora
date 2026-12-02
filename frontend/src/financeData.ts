export type Currency = "USD" | "BRL" | "EUR";
export type Account = { id: string; name: string; description: string; kind: string; currency: Currency; opening_balance: string; balance: string; archived: boolean };
export type Category = { id: string; name: string; direction: string; color: string; icon: string; archived: boolean };
export type Entry = { id: string; description: string; account_id: string; category_id: string; amount: string; currency: Currency; direction: string; date: string; notes: string; cancelled_at: string | null };
export type Transfer = { id: string; source_id: string; destination_id: string; amount: string; currency: Currency; date: string; description: string; cancelled_at: string | null };
export type Rule = { id: string; description: string; account_id: string; category_id: string; direction: string; frequency: string; start_date: string; end_date: string | null; next_date: string; amount: string; currency: Currency; active: boolean };
export type Dashboard = {
  currency: Currency; balance: string;
  totals: { income: string; expense: string; net: string };
  previous: { income: string; expense: string; net: string };
  flow: { date: string; end: string; income: string; expense: string }[];
  categories: { id: string; name: string; color: string; amount: string }[];
  recent: Entry[]; accounts: Account[];
};

export function minorUnits(amount: string) {
  const negative = amount.startsWith("-");
  const [integer, fraction = ""] = (negative ? amount.slice(1) : amount).split(".");
  return (BigInt(integer) * 100n + BigInt(fraction.padEnd(2, "0"))) * (negative ? -1n : 1n);
}

export function formatAmount(amount: string, currency: Currency, locale: string) {
  return formatMinorUnits(minorUnits(amount), currency, locale);
}

export function formatMinorUnits(cents: bigint, currency: Currency, locale: string) {
  const absolute = cents < 0 ? -cents : cents;
  const whole = absolute / 100n;
  const remainder = String(absolute % 100n).padStart(2, "0");
  const formatter = new Intl.NumberFormat(locale, { style: "currency", currency });
  const signed = cents < 0 ? (whole === 0n ? -0 : -whole) : whole;
  return formatter.formatToParts(signed).map(part => part.type === "fraction" ? remainder : part.value).join("");
}

export function formatPercent(basisPoints: bigint, locale: string, signed = false) {
  const absolute = basisPoints < 0n ? -basisPoints : basisPoints;
  const whole = new Intl.NumberFormat(locale).format(absolute / 100n);
  const fraction = String(absolute % 100n).padStart(2, "0");
  const percent = new Intl.NumberFormat(locale, {
    style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2,
    signDisplay: signed ? "exceptZero" : "auto",
  });
  return percent.formatToParts(basisPoints < 0n ? -1 : basisPoints > 0n ? 1 : 0)
    .map(part => part.type === "integer" ? whole : part.type === "fraction" ? fraction : part.value).join("");
}

export function chartScale(amounts: string[]) {
  const maximum = amounts.reduce((largest, amount) => {
    const value = minorUnits(amount);
    const absolute = value < 0n ? -value : value;
    return absolute > largest ? absolute : largest;
  }, 0n);
  const divisor = maximum === 0n ? 1n : (maximum + 999_999n) / 1_000_000n;
  return (amount: string) => Number(minorUnits(amount) / divisor);
}
