import { useQuery } from "@tanstack/react-query";
import { lazy, Suspense, useEffect, useState } from "react";
import { NavLink, Link, Route, Routes, useLocation } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { ArrowLeftRight, Bot, CalendarDays, ChevronDown, ChevronRight, CircleCheck, CircleHelp, ClipboardList, Globe2, LayoutDashboard, Menu, Moon, PanelLeftClose, PanelLeftOpen, Settings, Sun, Tag, Target, Wallet, WalletCards, X } from "lucide-react";
import { currencies, demoRowLimit, loadTransactions, originalTransactions, readStorage, writeStorage, type Currency, type Transaction } from "./demo";
import { TransactionForm, Transactions } from "./Transactions";
import { IconButton, Modal, Panel } from "./ui";
import { PortfolioPanel, type PortfolioPage } from "./PortfolioPanel";

const Overview = lazy(() => import("./Overview"));

const portfolio = import.meta.env.MODE === "portfolio";
const rowKey = portfolio ? "finora.portfolio.transactions.v1" : "finora.transactions.v1";
const extraPages = [
  { key: "fAccounts", path: "/accounts", icon: Wallet },
  { key: "fCategories", path: "/categories", icon: Tag },
  { key: "fTransfers", path: "/transfers", icon: ArrowLeftRight },
  { key: "pGoals", path: "/goals", icon: Target },
  { key: "pAlerts", path: "/alerts", icon: WalletCards },
  { key: "pPlanning", path: "/planning", icon: CalendarDays },
  { key: "pScenarios", path: "/scenarios", icon: WalletCards },
  { key: "pCalendar", path: "/calendar", icon: CalendarDays },
] as const;
const pages = [
  { key: "overview", path: "/", icon: LayoutDashboard },
  { key: "transactions", path: "/transactions", icon: ClipboardList },
  { key: "budgets", path: "/budgets", icon: WalletCards },
  { key: "reports", path: "/reports", icon: ClipboardList },
  ...(portfolio ? extraPages : []),
  { key: "assistant", path: "/assistant", icon: Bot },
  { key: "settings", path: "/settings", icon: Settings },
] as const;

type Theme = "light" | "dark";
type Editor = { mode: "create" } | { mode: "edit" | "delete"; row: Transaction };
type Notice = "added" | "updated" | "deleted" | "demoCapacity" | "portfolioRestored";

async function fetchHealth({ signal }: { signal: AbortSignal }) {
  const base = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";
  const response = await fetch(`${base}/api/v1/health`, { signal });
  if (!response.ok) throw new Error("Backend health request failed");
  const result: unknown = await response.json();
  if (!result || typeof result !== "object" || !("status" in result) || result.status !== "healthy") {
    throw new Error("Unexpected backend health response");
  }
  return true;
}

function Connectivity() {
  const { t } = useTranslation();
  const status = useQuery({ queryKey: ["health"], queryFn: fetchHealth, refetchInterval: 60_000 });
  if (status.isPending) return <div className="connection skeleton" role="status"><span>{t("checking")}</span></div>;
  if (status.isError) return <button className="connection offline" title={t("retry")} onClick={() => { void status.refetch(); }}>
    <i/>{t("offline")}<span className="sr-only"> · {t("retry")}</span>
  </button>;
  return <div className="connection" role="status"><i/>{t("connected")}</div>;
}

function Placeholder({ page }: { page: "budgets" | "reports" | "missing" }) {
  const { t } = useTranslation();
  const Icon = pages.find(item => item.key === page)?.icon ?? CircleHelp;
  return <><div className="page-heading"><h1>{t(page)}</h1></div>
    <Panel className="placeholder"><span className="placeholder-icon"><Icon size={26}/></span>
      <h2>{t(page === "missing" ? "missing" : "planned")}</h2><p>{t(`${page}Note`)}</p>
      {(page === "budgets" || page === "missing") && <Link className="button" to="/">{t("back")}</Link>}
    </Panel></>;
}

export default function App() {
  const { t, i18n } = useTranslation();
  const location = useLocation();
  const path = location.pathname.replace(/\/+$/, "") || "/";
  const active = pages.find(page => page.path === path)?.key ?? "missing";
  const locale = i18n.language === "pt-BR" ? "pt-BR" : "en-US";
  const [theme, setTheme] = useState<Theme>(() => readStorage("finora.theme") === "dark" ? "dark" : "light");
  const [currency, setCurrency] = useState<Currency>(() => currencies.find(value => value === readStorage("finora.currency")) ?? "USD");
  const [rows, setRows] = useState(() => loadTransactions(rowKey));
  const [collapsed, setCollapsed] = useState(false);
  const [mobile, setMobile] = useState(false);
  const [editor, setEditor] = useState<Editor | null>(null);
  const [notice, setNotice] = useState<{ key: Notice; id: number } | null>(null);
  const visibleRows = rows.filter(row => row.currency === currency);

  useEffect(() => { document.documentElement.dataset.theme = theme; writeStorage("finora.theme", theme); }, [theme]);
  useEffect(() => { document.documentElement.lang = locale; writeStorage("finora.language", locale); }, [locale]);
  useEffect(() => { document.title = `${t(active)} · Finora`; }, [active, t]);
  useEffect(() => { writeStorage("finora.currency", currency); }, [currency]);
  useEffect(() => { writeStorage(rowKey, JSON.stringify(rows)); }, [rows]);
  useEffect(() => {
    if (!notice) return;
    const timer = window.setTimeout(() => setNotice(null), 4200);
    return () => window.clearTimeout(timer);
  }, [notice]);

  const create = () => setEditor({ mode: "create" });
  const closeEditor = () => setEditor(null);
  const notify = (key: Notice) => setNotice({ key, id: Date.now() });
  function save(row: Transaction) {
    if (editor?.mode === "create" && rows.length >= demoRowLimit) {
      notify("demoCapacity");
      closeEditor();
      return;
    }
    setRows(current => editor?.mode === "edit" ? current.map(item => item.id === row.id ? row : item) : [row, ...current]);
    notify(editor?.mode === "edit" ? "updated" : "added");
    closeEditor();
  }
  function remove(row: Transaction) {
    setRows(current => current.filter(item => item.id !== row.id));
    notify("deleted");
    closeEditor();
  }

  const languageSelect = (compact = false) => <select aria-label={t("language")} value={locale} onChange={event => { void i18n.changeLanguage(event.target.value); }}>
    <option value="en-US" lang="en">{compact ? "EN" : "English (US)"}</option>
    <option value="pt-BR" lang="pt-BR">{compact ? "PT" : "Português (BR)"}</option>
  </select>;
  const currencySelect = <select aria-label={t("currency")} value={currency} onChange={event => setCurrency(event.target.value as Currency)}>
    {currencies.map(value => <option key={value}>{value}</option>)}
  </select>;
  const navigation = (onNavigate?: () => void) => <nav aria-label={t("navigation")}>
    <p>{t("workspace")}</p>
    {pages.filter(page => page.key !== "assistant" && page.key !== "settings").map(({ path, key, icon: Icon }) => <NavLink key={key} to={path} end title={t(key)} onClick={onNavigate}><Icon size={19}/><span>{t(key)}</span></NavLink>)}
    <p>{t("intelligence")}</p>
    <NavLink to="/assistant" title={t("assistant")} onClick={onNavigate}><Bot size={19}/><span>{t("assistant")}</span></NavLink>
    <div className="nav-settings"><NavLink to="/settings" title={t("settings")} onClick={onNavigate}><Settings size={19}/><span>{t("settings")}</span></NavLink></div>
  </nav>;

  return <div className={`shell ${collapsed ? "collapsed" : ""}`}>
    <a className="skip" href="#content">{t("skip")}</a>
    <aside className="sidebar">
      <Link to="/" className="brand" aria-label="Finora"><img src="/finora.svg" alt="" width="34" height="34"/><span>finora</span></Link>
      <div className="workspace-card"><span>F</span><div><strong>Finora Studio</strong><small>{t("demo")}</small></div></div>
      {navigation()}
      <div className="sidebar-footer"><IconButton label={t(collapsed ? "expand" : "collapse")} onClick={() => setCollapsed(!collapsed)}>{collapsed ? <PanelLeftOpen size={18}/> : <PanelLeftClose size={18}/>}</IconButton></div>
    </aside>
    <div className="body-column">
      <header className="topbar">
        <div className="breadcrumb"><div className="mobile-menu"><IconButton label={t("menu")} onClick={() => setMobile(true)}><Menu size={21}/></IconButton></div>
          <span>{t("workspace")}</span><ChevronRight size={15}/><strong>{t(active)}</strong></div>
        <div className="top-controls">
          <div className="header-select">{currencySelect}</div>
          <label className="header-select language"><Globe2 size={17}/>{languageSelect(true)}</label>
          <IconButton label={t("theme")} pressed={theme === "dark"} onClick={() => setTheme(theme === "light" ? "dark" : "light")}>{theme === "light" ? <Moon size={19}/> : <Sun size={19}/>}</IconButton>
          <details className="profile" onKeyDown={event => {
            if (event.key === "Escape" && event.currentTarget.open) {
              event.currentTarget.open = false;
              event.currentTarget.querySelector("summary")?.focus();
            }
          }}><summary aria-label={t("profile")} title={t("profile")}><span>AM</span><ChevronDown size={14}/></summary>
            <div className="profile-menu"><strong>{t("demoUser")}</strong><small>{t("demoRole")}</small><Link to="/settings" onClick={event => event.currentTarget.closest("details")?.removeAttribute("open")}>{t("settings")}</Link>{!portfolio && <Link to="/account">{t("account")}</Link>}</div>
          </details>
        </div>
      </header>
      <main id="content" tabIndex={-1} className="content">
        <div className="demo-banner"><span className="demo-dot"/><strong>{t("demo")}</strong><span>{t(portfolio ? "portfolioNotice" : "demoNote")}</span>{!portfolio && <div className="banner-connection"><Connectivity/></div>}</div>
        <Routes>
          <Route path="/" element={<Suspense fallback={<div className="dashboard-skeleton" aria-busy="true" role="status" aria-label={t("loading")} />}>
            <Overview rows={visibleRows} currency={currency} locale={locale} onCreate={create}/>
          </Suspense>}/>
          <Route path="/transactions" element={<Transactions key={currency} rows={visibleRows} locale={locale} onCreate={create}
            onEdit={row => setEditor({ mode: "edit", row })} onDelete={row => setEditor({ mode: "delete", row })}/>}/>
          {portfolio && [...extraPages, { path: "/budgets" }, { path: "/reports" }, { path: "/assistant" }].map(({ path }) =>
            <Route key={path} path={path} element={<PortfolioPanel key={path + currency} page={path.slice(1) as PortfolioPage} rows={visibleRows} currency={currency} locale={locale}/>}/>)}
          {!portfolio && <Route path="/budgets" element={<Placeholder page="budgets"/>}/>}
          {!portfolio && <Route path="/reports" element={<Placeholder page="reports"/>}/>}
          {!portfolio && <Route path="/assistant" element={<><div className="page-heading"><h1>{t("aiTitle")}</h1></div>
            <Panel className="placeholder"><Bot size={26}/><p>{t("aiDemo")}</p>
              <Link className="button primary" to="/finance/intelligence">{t("aiOpen")}</Link>
            </Panel></>}/>}
          <Route path="/settings" element={<><div className="page-heading"><div><h1>{t("settings")}</h1><p>{t("settingsIntro")}</p></div></div>
            <Panel className="settings-panel"><div className="panel-heading"><h2>{t("preferences")}</h2></div><div className="settings-grid">
              <label>{t("language")}{languageSelect()}</label><label>{t("currency")}{currencySelect}</label>
              <label>{t("theme")}<select value={theme} onChange={event => setTheme(event.target.value as Theme)}><option value="light">{t("light")}</option><option value="dark">{t("dark")}</option></select></label>
            </div>{portfolio && <button className="button" onClick={() => {
              setRows(originalTransactions());
              notify("portfolioRestored");
            }}>{t("portfolioReset")}</button>}</Panel></>}/>
          <Route path="*" element={<Placeholder page="missing"/>}/>
        </Routes>
      </main>
    </div>
    {mobile && <Modal title={t("navigation")} closeLabel={t("cancel")} onClose={() => setMobile(false)}><div className="mobile-nav">{navigation(() => setMobile(false))}</div></Modal>}
    {editor?.mode === "delete" ? <Modal title={t("deleteEntry")} closeLabel={t("cancel")} onClose={closeEditor}>
      <div className="delete-body"><p>{t("deleteNote", { name: editor.row.name })}</p><div className="modal-actions">
        <button className="button" onClick={closeEditor}>{t("cancel")}</button><button className="button danger" onClick={() => remove(editor.row)}>{t("remove")}</button>
      </div></div>
    </Modal> : editor && <TransactionForm presetOnly={portfolio} row={editor.mode === "edit" ? editor.row : undefined} currency={currency} locale={locale} onClose={closeEditor} onSave={save}/>}
    {notice && <div className="toast" key={notice.id} role="status">{notice.key !== "demoCapacity" && <CircleCheck size={20}/>} {t(notice.key)}<IconButton label={t("cancel")} onClick={() => setNotice(null)}><X size={17}/></IconButton></div>}
  </div>;
}
