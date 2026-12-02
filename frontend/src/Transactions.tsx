import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { ArrowDownLeft, ArrowUpRight, ChevronLeft, ChevronRight, Pencil, Plus, Search, Trash2 } from "lucide-react";
import { categories, displayDate, inPeriod, isDate, money, moneyInput, parseCents, periods, today, type Category, type Currency, type Direction, type Period, type Transaction } from "./demo";
import { Empty, IconButton, Modal, Panel } from "./ui";

export function TransactionTable({ rows, locale, onEdit, onDelete }: {
  rows: Transaction[]; locale: string; onEdit?: (row: Transaction) => void; onDelete?: (row: Transaction) => void;
}) {
  const { t } = useTranslation();
  if (!rows.length) return <Empty title={t("empty")}>{t("emptyHint")}</Empty>;
  return <table className="transactions-table">
    <thead><tr><th>{t("description")}</th><th>{t("category")}</th><th>{t("date")}</th><th>{t("amount")}</th>
      {onEdit && <th>{t("actions")}</th>}</tr></thead>
    <tbody>{rows.map(row => {
      const Icon = row.direction === "income" ? ArrowDownLeft : ArrowUpRight;
      return <tr key={row.id}>
        <td><div className="transaction-name"><span className={`direction ${row.direction}`}><Icon size={16}/></span>
          <span><strong>{row.name}</strong><small>{t(row.direction)}<span className="mobile-category"> · {t(row.category)}</span></small></span></div></td>
        <td><span className="category">{t(row.category)}</span></td><td>{displayDate(row.date, locale)}</td>
        <td className={row.direction === "income" ? "positive" : ""}>{money(row.direction === "expense" ? -row.cents : row.cents, row.currency, locale, "exceptZero")}</td>
        {onEdit && onDelete && <td><div className="table-actions">
          <IconButton label={`${t("edit")} · ${row.name}`} onClick={() => onEdit(row)}><Pencil size={15}/></IconButton>
          <IconButton label={`${t("remove")} · ${row.name}`} onClick={() => onDelete(row)}><Trash2 size={15}/></IconButton>
        </div></td>}
      </tr>;
    })}</tbody>
  </table>;
}

const sorts = ["newest", "oldest", "largest", "smallest"] as const;
type Sort = typeof sorts[number];

export function Transactions({ rows, locale, onCreate, onEdit, onDelete }: {
  rows: Transaction[]; locale: string; onCreate: () => void;
  onEdit: (row: Transaction) => void; onDelete: (row: Transaction) => void;
}) {
  const { t } = useTranslation();
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [direction, setDirection] = useState("");
  const [days, setDays] = useState("");
  const [sort, setSort] = useState<Sort>("newest");
  const [page, setPage] = useState(0);
  const update = (setter: (value: string) => void, value: string) => { setter(value); setPage(0); };
  const results = rows.filter(row =>
    (!search.trim() || row.name.toLocaleLowerCase(locale).includes(search.trim().toLocaleLowerCase(locale)))
    && (!category || row.category === category) && (!direction || row.direction === direction)
    && (!days || inPeriod(row, Number(days) as Period)),
  ).sort((a, b) => {
    switch (sort) {
      case "oldest": return a.date.localeCompare(b.date);
      case "largest": return b.cents - a.cents;
      case "smallest": return a.cents - b.cents;
      default: return b.date.localeCompare(a.date);
    }
  });
  const size = 8;
  const current = Math.min(page, Math.max(0, Math.ceil(results.length / size) - 1));
  const start = current * size;
  return <>
    <div className="page-heading"><div><h1>{t("transactions")}</h1><p>{t("transactionIntro")}</p></div>
      <button className="button primary" onClick={onCreate}><Plus size={18}/>{t("newEntry")}</button>
    </div>
    <Panel>
      <div className="filters">
        <label className="search"><span>{t("search")}</span><div><Search size={17}/><input value={search} onChange={event => update(setSearch, event.target.value)} placeholder={t("search")}/></div></label>
        <label>{t("category")}<select value={category} onChange={event => update(setCategory, event.target.value)}><option value="">{t("allCategories")}</option>{categories.map(value => <option key={value} value={value}>{t(value)}</option>)}</select></label>
        <label>{t("direction")}<select value={direction} onChange={event => update(setDirection, event.target.value)}><option value="">{t("allTypes")}</option><option value="income">{t("income")}</option><option value="expense">{t("expense")}</option></select></label>
        <label>{t("period")}<select value={days} onChange={event => update(setDays, event.target.value)}><option value="">{t("allTime")}</option>{periods.map(value => <option key={value} value={value}>{t("days", { count: value })}</option>)}</select></label>
        <label>{t("sort")}<select value={sort} onChange={event => { setSort(event.target.value as Sort); setPage(0); }}>{sorts.map(value => <option key={value} value={value}>{t(value)}</option>)}</select></label>
      </div>
      <TransactionTable rows={results.slice(start, start + size)} locale={locale} onEdit={onEdit} onDelete={onDelete}/>
      {results.length > 0 && <div className="pagination">
        <span aria-live="polite">{t("results", { from: start + 1, to: Math.min(start + size, results.length), total: results.length })}</span>
        <button className="icon-button" aria-label={t("previous")} title={t("previous")} disabled={!current} onClick={() => setPage(current - 1)}><ChevronLeft size={18}/></button>
        <button className="icon-button" aria-label={t("next")} title={t("next")} disabled={start + size >= results.length} onClick={() => setPage(current + 1)}><ChevronRight size={18}/></button>
      </div>}
    </Panel>
  </>;
}

export function TransactionForm({ row, currency, locale, onClose, onSave, presetOnly = false }: {
  row?: Transaction; currency: Currency; locale: string; onClose: () => void; onSave: (row: Transaction) => void; presetOnly?: boolean;
}) {
  const { t } = useTranslation();
  const [error, setError] = useState(false);
  const [direction, setDirection] = useState<Direction>(row?.direction ?? "income");
  const available = direction === "income" ? categories.slice(0, 2) : categories.slice(2);
  const names = [...new Set([row?.name ?? "Finora Studio sample", "Finora Studio sample", "Atlas Studio", "Harbor Creative"])];
  const amounts = [...new Set([row?.cents ?? 2500, 2500, 7500, 12500])];
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const name = String(data.get("name")).trim();
    const date = String(data.get("date"));
    const category = String(data.get("category")) as Category;
    const cents = parseCents(String(data.get("amount")), locale);
    if (!name || name.length > 80 || !isDate(date) || date > today() || !cents || !available.includes(category)) {
      setError(true);
      return;
    }
    onSave({ id: row?.id ?? crypto.randomUUID(), name, date, currency, direction, category, cents });
  }
  return <Modal title={t(row ? "editEntry" : "newEntry")} closeLabel={t("cancel")} onClose={onClose}>
    <form className="transaction-form" onSubmit={submit} noValidate>
      <label>{t("description")}{presetOnly ? <select name="name">{names.map(name => <option key={name}>{name}</option>)}</select> :
        <input name="name" defaultValue={row?.name} maxLength={80} required/>}</label>
      <div className="form-grid">
        <label>{t("direction")}<select value={direction} onChange={event => setDirection(event.target.value as Direction)}>
          <option value="income">{t("income")}</option><option value="expense">{t("expense")}</option>
        </select></label>
        <label>{t("category")}<select key={direction} name="category" defaultValue={row?.direction === direction ? row.category : available[0]}>
          {available.map(category => <option key={category} value={category}>{t(category)}</option>)}
        </select></label>
        <label>{t("date")}<input name="date" type="date" max={today()} defaultValue={row?.date ?? today()} required/></label>
        <label>{t("amount")} ({currency}){presetOnly ? <select name="amount">{amounts.map(amount => <option key={amount} value={moneyInput(amount, locale)}>{money(amount, currency, locale)}</option>)}</select> :
          <input name="amount" inputMode="decimal" defaultValue={row ? moneyInput(row.cents, locale) : ""} required/>}</label>
      </div>
      {error && <p className="form-error" role="alert">{t("invalid")}</p>}
      <div className="modal-actions"><button type="button" className="button" onClick={onClose}>{t("cancel")}</button><button className="button primary" type="submit">{t("save")}</button></div>
    </form>
  </Modal>;
}
