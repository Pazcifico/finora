import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Navigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { ApiError, identityApi, identityResponse, type Organization } from "./identityApi";
import { formatAmount, type Account, type Category, type Currency } from "./financeData";
import { downloadBlob, headerCells, importFields, maxCsvBytes, type CsvInput, type ImportPreview, type ImportResult } from "./reportData";
import { reportColumns } from "./reportText";
import { Empty, Modal, Panel } from "./ui";

const rowErrors: Record<string, string> = {
  duplicate: "rDuplicate", invalid_amount: "rInvalidAmount", invalid_date: "rInvalidDate",
  invalid_financial_date: "rInvalidDate", invalid_account: "rInvalidAccount", invalid_category: "rInvalidCategory",
};
function apiIssue(error: unknown) {
  if (!(error instanceof ApiError)) return "fFailed";
  return ({ 403: "rDenied", 409: "rConflict", 413: "rTooLarge", 422: "rInvalid", 429: "rTooMany" } as Record<number, string>)[error.status] ?? "fFailed";
}

export default function ReportImport({ org, user }: { org: Organization; user: string }) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const root = `/organizations/${org.id}/finance`;
  const allowed = org.role !== "member";
  const [content, setContent] = useState("");
  const [delimiter, setDelimiter] = useState<"," | ";">(",");
  const [mapping, setMapping] = useState<CsvInput["mapping"]>({});
  const [fileIssue, setFileIssue] = useState("");
  const [page, setPage] = useState(0);
  const [confirming, setConfirming] = useState(false);
  const [reading, setReading] = useState(false);
  const columns = headerCells(content, delimiter);
  const input = { content, mapping, delimiter };
  const reference = useQuery({
    queryKey: ["finance", user, org.id, "import-reference"], enabled: allowed, retry: false,
    queryFn: async () => {
      const [accounts, categories] = await Promise.all([
        identityApi<Account[]>(root + "/accounts?limit=100"), identityApi<Category[]>(root + "/categories?limit=100"),
      ]);
      return { accounts: accounts.filter(row => !row.archived), categories: categories.filter(row => !row.archived) };
    },
  });
  const preview = useMutation({ mutationFn: (data: CsvInput) => identityApi<ImportPreview>(root + "/imports/preview", "POST", data) });
  const template = useMutation({ mutationFn: async () => downloadBlob(
    await (await identityResponse(root + "/imports/template")).blob(), "finora-import-template.csv",
  ) });
  const commit = useMutation({
    mutationFn: (data: CsvInput) => identityApi<ImportResult>(root + "/imports/confirm", "POST", data),
    onSuccess: async () => {
      setConfirming(false);
      await queryClient.invalidateQueries({ queryKey: ["finance", user, org.id] });
    },
  });
  const error = preview.error ?? commit.error ?? template.error ?? reference.error;
  if (error instanceof ApiError && error.status === 401) return <Navigate to="/login" replace state={{ expired: true }}/>;
  const busy = reading || preview.isPending || commit.isPending;
  function remap(text: string, separator: "," | ";") {
    const header = headerCells(text, separator);
    setMapping(Object.fromEntries(importFields.filter(field => header.includes(field)).map(field => [field, field])));
    preview.reset();
    commit.reset();
    setPage(0);
  }
  async function read(file?: File) {
    setFileIssue("");
    setContent("");
    setReading(true);
    remap("", delimiter);
    try {
      if (!file) return;
      if (file.size > maxCsvBytes || !file.name.toLowerCase().endsWith(".csv")) throw new Error();
      const decoded = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
      setContent(decoded);
      remap(decoded, delimiter);
    } catch { setFileIssue("rInvalidFile"); }
    finally { setReading(false); }
  }

  return <>
    <div className="page-heading"><div><h1>{t("rExchange")}</h1><p>{org.name}</p></div>
      {allowed && <button className="button" disabled={template.isPending} onClick={() => template.mutate()}>{t("rTemplate")}</button>}
    </div>
    {!allowed ? <Empty title={t("rDenied")}/> : <>
      <Panel><div className="report-form">
        <p>{t("rFileHelp")}</p>
        <label>{t("rFile")}<input aria-label={t("rFile")} type="file" accept=".csv,text/csv" disabled={busy} onChange={event => { void read(event.target.files?.[0]); }}/></label>
        <label>{t("rDelimiter")}<select value={delimiter} disabled={busy} onChange={event => {
          const value = event.target.value as "," | ";";
          setDelimiter(value); remap(content, value);
        }}><option value=",">{t("rComma")}</option><option value=";">{t("rSemicolon")}</option></select></label>
        {content && !columns.length && <p role="alert">{t("rInvalid")}</p>}
        {columns.length > 0 && <form onSubmit={event => {
          event.preventDefault(); setPage(0); commit.reset(); preview.mutate(input);
        }}>
          <h2>{t("rMapping")}</h2>
          <div className="report-fields">{importFields.map(field => <label key={field}>{t(reportColumns[field] ?? field)}
            <select name={field} value={mapping[field] ?? ""} disabled={busy} required={field !== "notes"} onChange={event => {
              const chosen = event.target.value;
              setMapping(previous => {
                const next = { ...previous };
                if (chosen) next[field] = chosen;
                else delete next[field];
                return next;
              });
              preview.reset(); commit.reset();
            }}><option value="">{t("rMissing")}</option>{columns.map(column => <option key={column}>{column}</option>)}</select>
          </label>)}</div>
          <button type="submit" className="button primary" disabled={busy}>{t("rValidate")}</button>
        </form>}
        {(fileIssue || error) && <p className="form-error" role="alert">{t(fileIssue || apiIssue(error))}</p>}
        {busy && <p role="status">{t("rWorking")}</p>}
      </div></Panel>
      {reference.data && <details className="report-reference"><summary>{t("fAccounts")} · {t("fCategories")}</summary>
        <div className="report-fields"><ul className="finance-list">{reference.data.accounts.map(item =>
          <li key={item.id}>{item.name} · {item.currency}<code>{item.id}</code></li>)}</ul>
          <ul className="finance-list">{reference.data.categories.map(item =>
            <li key={item.id}>{item.name} · {t(item.direction)}<code>{item.id}</code></li>)}</ul></div>
      </details>}
      {commit.data ? <Panel><div className="report-form" role="status">
        {t("rResults", commit.data)}{commit.data.replayed && <p>{t("rRepeat")}</p>}
      </div></Panel> : preview.data && <Panel>
        <div className="report-form">
          <h2>{t("rPreview")}</h2>
          <p>{t("rValid")} {preview.data.valid} · {t("rRejected")} {preview.data.rejected}</p><p>{t("rImportHelp")}</p>
          {preview.data.token && <button className="button primary" onClick={() => setConfirming(true)}>{t("rConfirm")}</button>}
        </div>
        <div className="report-table"><table><thead><tr>{["rLine", "fDetails", "date", "amount", "rStatus"].map(label =>
          <th scope="col" key={label}>{t(label)}</th>)}</tr></thead>
          <tbody>{preview.data.rows.slice(page * 20, page * 20 + 20).map(row => <tr key={row.line}>
            <td>{row.line}</td><td>{row.description ?? "—"}</td><td>{row.date ?? "—"}</td>
            <td>{row.amount && ["USD", "BRL", "EUR"].includes(row.currency) ? formatAmount(row.amount, row.currency as Currency, i18n.language) : "—"}</td>
            <td>{row.errors.length ? row.errors.map(code => t(rowErrors[code] ?? "rInvalidRow")).join(" · ") : t("rValid")}</td>
          </tr>)}</tbody></table></div>
        <div className="pagination">
          {page > 0 && <button className="button" onClick={() => setPage(page - 1)}>{t("previous")}</button>}
          {(page + 1) * 20 < preview.data.rows.length && <button className="button" onClick={() => setPage(page + 1)}>{t("next")}</button>}
        </div>
      </Panel>}
      {confirming && preview.data?.token && <Modal title={t("rConfirmTitle")} closeLabel={t("cancel")} onClose={() => { if (!busy) setConfirming(false); }}>
        <div className="transaction-form"><p>{t("rImportHelp")}</p><p>{t("rValid")} {preview.data.valid}</p>
          {commit.error && <p role="alert" className="form-error">{t(apiIssue(commit.error))}</p>}
          <div className="modal-actions">
            <button className="button" disabled={busy} onClick={() => setConfirming(false)}>{t("cancel")}</button>
            <button className="button primary" disabled={busy} onClick={() => {
              if (preview.data?.token) commit.mutate({ ...input, preview_token: preview.data.token });
            }}>{t("rConfirm")}</button>
          </div>
        </div>
      </Modal>}
    </>}
  </>;
}
