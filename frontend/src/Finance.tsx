import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { lazy, Suspense, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, Navigate, NavLink, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Briefcase, CreditCard, House, ShoppingBag, Tag, Wallet } from "lucide-react";
import { IdentityFrame } from "./Identity";
import { ApiError, identityApi, profileKey, type Organization, type Profile } from "./identityApi";
import { formatAmount, type Account, type Category, type Currency, type Dashboard, type Entry, type Rule, type Transfer } from "./financeData";
import { Empty, Modal, Panel } from "./ui";
import Planning, { PlanningHighlights } from "./Planning";
import { planningPages, type PlanningPage } from "./planningData";
import Reports from "./Reports";
import ReportImport from "./ReportImport";

const DashboardView = lazy(() => import("./FinanceDashboard"));
const Intelligence = lazy(() => import("./Intelligence"));
const sections = [
  ["overview", "fTitle"], ["accounts", "fAccounts"], ["transactions", "transactions"],
  ["categories", "fCategories"], ["transfers", "fTransfers"], ["recurrences", "fRules"],
] as const;
type Section = typeof sections[number][0];
type Resource = Exclude<Section, "overview">;
type Field = { name: string; label: string; options?: [string, string][]; value?: string; type?: string; optional?: boolean };
type Editor = { method: string; path: string; fields?: Field[]; body?: object; label: string };
const currencies: Currency[] = ["USD", "BRL", "EUR"];
const categoryIcons = { tag: Tag, briefcase: Briefcase, wallet: Wallet, shopping: ShoppingBag, home: House, card: CreditCard };

async function directory<T>(path: string): Promise<T[]> {
  const rows: T[] = [];
  for (let offset = 0; ; offset += 100) {
    const page = await identityApi<T[]>(`${path}?limit=100&offset=${offset}`);
    rows.push(...page);
    if (page.length < 100) return rows;
  }
}

export default function Finance() {
  const { t } = useTranslation();
  const { section = "overview" } = useParams();
  const profile = useQuery({ queryKey: profileKey, queryFn: () => identityApi<Profile>("/auth/me"), retry: false, gcTime: 0, refetchOnWindowFocus: "always" });
  const organizations = useQuery({ queryKey: ["identity", "finance-organizations", profile.data?.id],
    queryFn: () => identityApi<Organization[]>("/organizations"), enabled: !!profile.data, retry: false });
  if ([profile.error, organizations.error].some(error => error instanceof ApiError && error.status === 401)) {
    return <Navigate to="/login" replace state={{ expired: true }}/>;
  }
  const org = organizations.data?.find(row => row.id === profile.data?.active_organization_id);
  const planning = Object.hasOwnProperty.call(planningPages, section) ? section as PlanningPage : null;
  return <IdentityFrame>
    <Link className="button compact" to="/account">{t("account")}</Link>
    {profile.isPending || (profile.data && organizations.isPending) ? <p role="status">{t("accountLoading")}</p> :
      profile.error || organizations.error ? <p role="alert">{t("fFailed")}</p> :
        org && profile.data ? <>
          <nav className="finance-nav" aria-label={t("fWorkspace")}>
            {[...sections, ...Object.entries(planningPages)].map(([key, label]) =>
              <NavLink key={key} end to={key === "overview" ? "/finance" : "/finance/" + key}>{t(label)}</NavLink>)}
            <NavLink to="/finance/reports">{t("rReports")}</NavLink>
            {org.role !== "member" && <NavLink to="/finance/import">{t("rExchange")}</NavLink>}
            <NavLink to="/finance/intelligence">{t("aiTitle")}</NavLink>
          </nav>
          {section === "reports" ? <Reports key={org.id} org={org} user={profile.data.id}/> :
            section === "import" ? <ReportImport key={org.id} org={org} user={profile.data.id}/> :
            section === "intelligence" ? <Suspense fallback={<p role="status">{t("accountLoading")}</p>}>
              <Intelligence key={org.id + profile.data.id} org={org.id} user={profile.data.id}/>
            </Suspense> :
            planning ? <Planning key={org.id + planning} page={planning} org={org} user={profile.data.id}/> :
            <Workspace key={profile.data.id + org.id} org={org} user={profile.data.id}/>}
        </> : <Empty title={t("fNoOrg")}/>}
  </IdentityFrame>;
}

function Workspace({ org, user }: { org: Organization; user: string }) {
  const { t, i18n } = useTranslation();
  const { section = "overview" } = useParams();
  const selected = sections.find(([id]) => id === section);
  const page: Section = selected?.[0] ?? "overview";
  const writable = org.role !== "member";
  const queryClient = useQueryClient();
  const scope = ["finance", user, org.id];
  const root = `/organizations/${org.id}/finance`;
  const [editor, setEditor] = useState<Editor | null>(null);
  const [notice, setNotice] = useState("");
  const [currency, setCurrency] = useState<Currency>("USD");
  const [days, setDays] = useState("30");
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [pagination, setPagination] = useState({ page, offset: 0 });
  const offset = pagination.page === page ? pagination.offset : 0;
  const accounts = useQuery({ queryKey: [...scope, "accounts"], queryFn: () => directory<Account>(root + "/accounts"), retry: false, gcTime: 0 });
  const categories = useQuery({ queryKey: [...scope, "categories"], queryFn: () => directory<Category>(root + "/categories"), retry: false, gcTime: 0 });
  const query = new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
  query.set("offset", String(offset));
  const entries = useQuery({ queryKey: [...scope, "transactions", query.toString()], enabled: page === "transactions",
    queryFn: () => identityApi<{ items: Entry[]; total: number }>(root + "/transactions?" + query), retry: false, gcTime: 0 });
  const transfers = useQuery({ queryKey: [...scope, "transfers", offset], enabled: page === "transfers",
    queryFn: () => identityApi<Transfer[]>(root + "/transfers?offset=" + offset), retry: false, gcTime: 0 });
  const rules = useQuery({ queryKey: [...scope, "recurrences", offset], enabled: page === "recurrences",
    queryFn: () => identityApi<Rule[]>(root + "/recurrences?offset=" + offset), retry: false, gcTime: 0 });
  const dashboard = useQuery({ queryKey: [...scope, "dashboard", currency, days], enabled: page === "overview",
    queryFn: () => identityApi<Dashboard>(root + `/dashboard?currency=${currency}&days=${days}`), retry: false, gcTime: 0 });
  const action = useMutation({
    mutationFn: ({ path, method, body, key }: { path: string; method: string; body?: object; key?: string }) =>
      identityApi<{ posted?: number }>(root + path, method, body, key),
    onSuccess: async data => {
      setEditor(null);
      setNotice(data?.posted === undefined ? t("fSaved") : t("fPosted", { count: data.posted }));
      await queryClient.invalidateQueries({ queryKey: scope });
    },
  });
  const outstanding = [accounts, categories, page === "overview" ? dashboard : page === "transactions" ? entries :
    page === "transfers" ? transfers : page === "recurrences" ? rules : undefined];
  const writeError = action.error;
  if ([...outstanding.map(item => item?.error), writeError].some(error => error instanceof ApiError && error.status === 401)) {
    return <Navigate to="/login" replace state={{ expired: true }}/>;
  }
  const options = (values: string[]): [string, string][] => values.map(value => [value, t(value)]);
  const accountOptions = (accounts.data ?? []).filter(row => !row.archived).map((row): [string, string] => [row.id, `${row.name} · ${row.currency}`]);
  const categoryOptions = (categories.data ?? []).filter(row => !row.archived).map((row): [string, string][][number] => [row.id, `${row.name} · ${t(row.direction)}`]);
  function open(model: Editor) {
    action.reset();
    setNotice("");
    setEditor(model);
  }
  function edit(resource: Resource, row?: Account | Category | Entry) {
    const fields: Field[] = [];
    const add = (name: string, label: string, value = "", choices?: [string, string][], type?: string, optional?: boolean) =>
      fields.push({ name, label, value, options: choices, type, optional });
    if (resource === "accounts") {
      const data = row as Account | undefined;
      add("name", "fName", data?.name); add("description", "fDetails", data?.description, undefined, undefined, true);
      add("kind", "fKind", data?.kind, options(["checking", "savings", "cash", "wallet", "other"]));
      if (!data) { add("currency", "currency", "USD", options(currencies)); add("opening_balance", "fOpening", "0", undefined, "decimal"); }
    } else if (resource === "categories") {
      const data = row as Category | undefined;
      add("name", "fName", data?.name);
      if (!data) add("direction", "direction", "expense", options(["income", "expense"]));
      add("icon", "fIcon", data?.icon ?? "tag", options(Object.keys(categoryIcons)));
      add("color", "fColor", data?.color ?? "#08775d", undefined, "color");
    } else {
      const data = row as Entry | undefined;
      add("description", "fDetails", data?.description);
      add("amount", "amount", data?.amount, undefined, "decimal");
      if (resource === "transfers") {
        add("source_id", "fSource", "", accountOptions); add("destination_id", "fDestination", "", accountOptions);
      } else {
        add("direction", "direction", data?.direction ?? "income", options(["income", "expense"]));
        add("account_id", "fAccount", data?.account_id, accountOptions);
        add("category_id", "category", data?.category_id, categoryOptions);
      }
      const current = new Date().toISOString().slice(0, 10);
      if (resource === "recurrences") {
        add("frequency", "fFrequency", "monthly", options(["weekly", "monthly", "annual"]));
        add("start_date", "fStart", current, undefined, "date"); add("end_date", "fEnd", "", undefined, "date", true);
      } else add("date", "date", data?.date ?? current, undefined, "date");
      if (resource === "transactions") add("notes", "fNotes", data?.notes, undefined, undefined, true);
    }
    open({ method: row ? "PUT" : "POST", path: "/" + resource + (row ? "/" + row.id : ""), fields, label: row ? "edit" : "fNew" });
  }

  const cash = (value: string, unit: Currency) => formatAmount(value, unit, i18n.language);
  const dateLabel = (value: string) => new Intl.DateTimeFormat(i18n.language, {
    dateStyle: "medium", timeZone: "UTC",
  }).format(new Date(value));
  const accountName = (id: string) => accounts.data?.find(row => row.id === id)?.name ?? id;
  const categoryName = (id: string) => categories.data?.find(row => row.id === id)?.name ?? id;
  const control = (label: string, handler: () => void) => <button className="button compact" type="button" onClick={handler}>{t(label)}</button>;
  const confirm = (resource: Resource, id: string, label: string) => open({ method: "DELETE", path: `/${resource}/${id}`, label });
  const filter = (name: string, value: string) => {
    setFilters(current => ({ ...current, [name]: value }));
    setPagination({ page, offset: 0 });
  };
  const select = (name: string, label: string, choices: [string, string][]) =>
    <label>{t(label)}<select value={filters[name] ?? ""} onChange={event => filter(name, event.target.value)}>
      <option value="">{t("fAll")}</option>{choices.map(([key, text]) => <option key={key} value={key}>{text}</option>)}
    </select></label>;
  let list: ReactNode[] = [];
  if (page === "accounts") list = (accounts.data ?? []).map(row => <li key={row.id}>
    <span><strong>{row.name}</strong><small>{t(row.kind)} · {row.currency}{row.archived ? " · " + t("fArchived") : ""}</small><small>{row.description}</small></span>
    <span><strong>{cash(row.balance, row.currency)}</strong><small>{t("fOpening")} {cash(row.opening_balance, row.currency)}</small></span>
    {writable && !row.archived && <span className="finance-actions">{control("edit", () => edit("accounts", row))}{control("fArchive", () => confirm("accounts", row.id, "fArchive"))}</span>}
  </li>);
  if (page === "categories") list = (categories.data ?? []).map(row => {
    const Icon = categoryIcons[row.icon as keyof typeof categoryIcons] ?? Tag;
    return <li key={row.id}><span className="finance-category"><Icon size={18} style={{ color: row.color }}/><span><strong>{row.name}</strong><small>{t(row.direction)}{row.archived ? " · " + t("fArchived") : ""}</small></span></span>
      {writable && !row.archived && <span className="finance-actions">{control("edit", () => edit("categories", row))}{control("fArchive", () => confirm("categories", row.id, "fArchive"))}</span>}</li>;
  });
  if (page === "transactions") list = (entries.data?.items ?? []).map(row => <li key={row.id}>
    <span><strong>{row.description}</strong><small>{dateLabel(row.date)} · {accountName(row.account_id)} · {categoryName(row.category_id)}{row.cancelled_at ? " · " + t("fCancelled") : ""}</small>{row.notes && <small>{row.notes}</small>}</span>
    <strong>{cash(row.direction === "expense" ? "-" + row.amount : row.amount, row.currency)}</strong>
    {writable && !row.cancelled_at && <span className="finance-actions">{control("edit", () => edit("transactions", row))}{control("fCancelRecord", () => confirm("transactions", row.id, "fCancelRecord"))}</span>}
  </li>);
  if (page === "transfers") list = (transfers.data ?? []).map(row => <li key={row.id}>
    <span><strong>{row.description}</strong><small>{dateLabel(row.date)} · {accountName(row.source_id)} → {accountName(row.destination_id)}{row.cancelled_at ? " · " + t("fCancelled") : ""}</small></span>
    <strong>{cash(row.amount, row.currency)}</strong>{writable && !row.cancelled_at && control("fCancelRecord", () => confirm("transfers", row.id, "fCancelRecord"))}</li>);
  if (page === "recurrences") list = (rules.data ?? []).map(row => <li key={row.id}>
    <span><strong>{row.description}</strong><small>{t(row.frequency)} · {t("fNext")} {dateLabel(row.next_date)}</small></span>
    <strong>{cash(row.amount, row.currency)}</strong>
    {writable && control(row.active ? "fPause" : "fResume", () => open({
      path: `/recurrences/${row.id}`, method: "PATCH", body: { active: !row.active }, label: row.active ? "fPause" : "fResume",
    }))}</li>);
  const loading = outstanding.some(item => item?.isPending);
  const errors = outstanding.some(item => item?.error);
  const next = page === "transactions" ? offset + 20 < (entries.data?.total ?? 0) :
    page === "transfers" || page === "recurrences" ? list.length === 20 : false;
  return <>
    <div className="page-heading"><div><h1>{t(selected?.[1] ?? "fTitle")}</h1><p>{org.name} · {t(org.role)}{!writable ? " · " + t("fReadOnly") : ""}</p></div>
      {page === "overview" ? <div className="page-actions finance-dashboard-controls">
        <select aria-label={t("currency")} value={currency} onChange={event => setCurrency(event.target.value as Currency)}>{currencies.map(unit => <option key={unit}>{unit}</option>)}</select>
        <select aria-label={t("period")} value={days} onChange={event => setDays(event.target.value)}>{[30, 90, 180].map(period => <option key={period} value={period}>{t("days", { count: period })}</option>)}</select>
      </div> : writable && <button type="button" className="button primary" disabled={loading || errors} onClick={() => edit(page)}>{t("fNew")}</button>}
    </div>
    <p role="status" className="positive">{notice}</p>
    {page === "overview" && <p>{t("fIntro")}</p>}
    {page === "transactions" && <Panel><div className="filters finance-filters">
      <label>{t("search")}<input value={filters.search ?? ""} maxLength={100} onChange={event => filter("search", event.target.value)}/></label>
      {select("currency", "currency", options(currencies))}{select("direction", "direction", options(["income", "expense"]))}
      {select("account_id", "fAccount", (accounts.data ?? []).map(row => [row.id, row.name]))}
      {select("category_id", "category", (categories.data ?? []).map(row => [row.id, row.name]))}
      {select("sort", "sort", options(["newest", "oldest", "largest", "smallest"]))}
      <label>{t("fStart")}<input type="date" onChange={event => filter("start", event.target.value)}/></label>
      <label>{t("fEnd")}<input type="date" onChange={event => filter("end", event.target.value)}/></label>
      <label>{t("fShowCancelled")}<select onChange={event => filter("include_cancelled", event.target.value)}><option value="false">{t("fAll")} · {t("fCancelled")} ✕</option><option value="true">{t("fAll")}</option></select></label>
    </div></Panel>}
    {page === "recurrences" && <div className="finance-process"><p>{t("fManual")}</p>{writable && control("fProcess", () => open({
      path: "/recurrences/process", method: "POST", label: "fProcess",
    }))}</div>}
    {loading ? <p role="status">{t("accountLoading")}</p> : errors ?
      <div role="alert">{t("fFailed")} {control("retry", () => { void queryClient.invalidateQueries({ queryKey: scope }); })}</div> :
        page === "overview" && dashboard.data ? <Suspense fallback={<p role="status">{t("loading")}</p>}><DashboardView data={dashboard.data}/></Suspense> :
          <Panel>{list.length ? <ul className="finance-list">{list}</ul> : <Empty title={t("fNone")}/>}
            {(offset > 0 || next) && <div className="pagination">
              {offset > 0 && control("previous", () => setPagination({ page, offset: offset - 20 }))}
              {next && control("next", () => setPagination({ page, offset: offset + 20 }))}
            </div>}</Panel>}
    {page === "overview" && <PlanningHighlights user={user} org={org.id} currency={currency}/>}
    {editor && <FinanceEditor editor={editor} pending={action.isPending} failed={!!writeError} categories={categories.data ?? []}
      close={() => { if (!action.isPending) setEditor(null); }} save={data => action.mutate(data)}/>}
  </>;
}

function FinanceEditor({ editor, pending, failed, categories, close, save }: {
  editor: Editor; pending: boolean; failed: boolean; categories: Category[]; close: () => void;
  save: (data: { path: string; method: string; body?: object; key?: string }) => void;
}) {
  const { t, i18n } = useTranslation();
  const [direction, setDirection] = useState(editor.fields?.find(field => field.name === "direction")?.value ?? "income");
  const last = useRef<{ fingerprint: string; key: string } | null>(null);
  const [invalid, setInvalid] = useState(false);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    const body: Record<string, string | null> = {};
    for (const field of editor.fields ?? []) {
      const value = String(new FormData(event.currentTarget).get(field.name) ?? "").trim();
      body[field.name] = field.type === "decimal" && i18n.language === "pt-BR" ? value.replace(",", ".") :
        field.optional && field.type === "date" && !value ? null : value;
      if (field.type === "decimal" && !/^-?\d{1,12}(\.\d{1,2})?$/.test(body[field.name] ?? "")) {
        setInvalid(true);
        return;
      }
    }
    setInvalid(false);
    const payload = editor.fields ? body : editor.body;
    const fingerprint = JSON.stringify(payload) ?? "";
    if (last.current?.fingerprint !== fingerprint) last.current = { fingerprint, key: crypto.randomUUID() };
    save({ method: editor.method, path: editor.path, body: payload, key: last.current.key });
  }
  return <Modal title={t(editor.label)} closeLabel={t("cancel")} onClose={close}>
    <form className="transaction-form" onSubmit={submit}>
      {!editor.fields && <p>{t("fConfirmText")}</p>}
      {editor.path.startsWith("/accounts/") && editor.method === "PUT" && <small>{t("fCurrencyLock")}</small>}
      {editor.fields?.map(field => <label key={field.name}>{t(field.label)}
        {field.options ? <select name={field.name} key={field.name === "category_id" ? direction : field.name}
          defaultValue={field.value || undefined} required={!field.optional}
          onChange={field.name === "direction" ? event => setDirection(event.target.value) : undefined}>
          {["account_id", "source_id", "destination_id", "category_id"].includes(field.name) && <option value="">{t("fAll")}</option>}
          {field.options.filter(([id]) => field.name !== "category_id" || categories.some(row => row.id === id && row.direction === direction))
            .map(([id, text]) => <option key={id} value={id}>{text}</option>)}
        </select> : <input name={field.name} type={field.type === "decimal" ? "text" : field.type}
          inputMode={field.type === "decimal" ? "decimal" : undefined} defaultValue={field.value} required={!field.optional}/>}
      </label>)}
      {invalid && <p role="alert" className="form-error">{t("fMoneyHint")}</p>}
      {failed && <p role="alert" className="form-error">{t("fFailed")}</p>}
      <div className="modal-actions"><button type="button" className="button" disabled={pending} onClick={close}>{t("cancel")}</button>
        <button className="button primary" disabled={pending}>{t(editor.fields ? "fSave" : "fConfirm")}</button></div>
    </form>
  </Modal>;
}
