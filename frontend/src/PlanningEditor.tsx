import { useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { ApiError } from "./identityApi";
import { tomorrowDate, type Adjustment } from "./planningData";
import { Modal } from "./ui";

export type Field = {
  name: string; label: string; value?: string; options?: [string, string][];
  type?: "text" | "date" | "amount" | "integer" | "boolean"; optional?: boolean; disabled?: boolean;
};
export type PlanWrite = { path: string; method: string; body?: object; key?: string };
export type PlanEdit = {
  path: string; method: string; title: string; fields?: Field[]; body?: object; hint?: string;
  adjustments?: Adjustment[];
};

export function PlanningEditor({ editor, error, busy, close, save }: {
  editor: PlanEdit; error: unknown; busy: boolean; close: () => void; save: (value: PlanWrite) => void;
}) {
  const { t, i18n } = useTranslation();
  const [invalid, setInvalid] = useState(false);
  const [changes, setChanges] = useState(() => editor.adjustments?.map(row => ({ ...row, id: row.id ?? crypto.randomUUID() })));
  const last = useRef<{ fingerprint: string; key: string } | null>(null);
  const decimal = (value: string) => i18n.language === "pt-BR" ? value.replace(",", ".") : value;
  const validMoney = (value: string) => /^-?\d{1,16}(\.\d{1,2})?$/.test(value);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const inputs = new FormData(event.currentTarget);
    const body: Record<string, unknown> = {};
    for (const field of editor.fields ?? []) {
      const value = String(field.disabled ? field.value : inputs.get(field.name) ?? "").trim();
      if (field.type === "amount" && !validMoney(decimal(value))) { setInvalid(true); return; }
      body[field.name] = field.type === "amount" ? decimal(value)
        : field.type === "integer" ? Number(value) : field.type === "boolean" ? value === "true"
        : field.optional && field.type === "date" && !value ? null : value;
    }
    if (changes) {
      if (changes.some(item => !validMoney(decimal(item.amount.trim())))) { setInvalid(true); return; }
      body.adjustments = changes.map(({ label, kind, amount, event_date }) => ({
        label: label.trim(), kind, amount: decimal(amount.trim()), event_date,
      }));
    }
    setInvalid(false);
    const payload = editor.fields ? body : editor.body;
    const fingerprint = JSON.stringify(payload) ?? "";
    if (last.current?.fingerprint !== fingerprint) last.current = { fingerprint, key: crypto.randomUUID() };
    save({ path: editor.path, method: editor.method, body: payload, key: last.current.key });
  }

  return <Modal title={t(editor.title)} closeLabel={t("cancel")} onClose={close}>
    <form className="transaction-form" onSubmit={submit}>
      {editor.hint && <p>{t(editor.hint)}</p>}
      {!editor.fields && !editor.hint && <p>{t("fConfirmText")}</p>}
      {editor.fields?.map(field => <label key={field.name}>{t(field.label)}
        {field.options ? <select name={field.name} defaultValue={field.value ?? ""} required={!field.optional} disabled={field.disabled}>
          {field.options.map(([key, label]) => <option value={key} key={key}>{label}</option>)}
        </select> : <input name={field.name}
          type={field.type === "amount" ? "text" : field.type === "integer" ? "number" : (field.type ?? "text")}
          inputMode={field.type === "amount" ? "decimal" : undefined} required={!field.optional}
          defaultValue={field.type === "amount" && i18n.language === "pt-BR" ? field.value?.replace(".", ",") : field.value}/>}
      </label>)}
      {changes?.map((item, index) => {
        const update = (field: keyof Adjustment, value: string) =>
          setChanges(current => current?.map(row => row.id === item.id ? { ...row, [field]: value } : row));
        return <fieldset key={item.id} className="planning-adjustment">
          <legend>{t("pAlternative")} {index + 1}</legend>
          <label>{t("fName")}<input value={item.label} maxLength={100} required onChange={event => update("label", event.target.value)}/></label>
          <label>{t("direction")}<select value={item.kind} onChange={event => update("kind", event.target.value)}>
            {["expense", "income", "investment"].map(kind => <option key={kind} value={kind}>{t(kind)}</option>)}
          </select></label>
          <label>{t("amount")}<input value={item.amount} required inputMode="decimal" onChange={event => update("amount", event.target.value)}/></label>
          <label>{t("date")}<input type="date" value={item.event_date} required onChange={event => update("event_date", event.target.value)}/></label>
          <button type="button" className="button compact" onClick={() => setChanges(current => current?.filter(row => row.id !== item.id))}>{t("pRemoveAdjust")}</button>
        </fieldset>;
      })}
      {changes && changes.length < 100 && <button type="button" className="button" onClick={() => setChanges([
        ...changes, { id: crypto.randomUUID(), amount: "", kind: "expense", label: "", event_date: tomorrowDate() },
      ])}>{t("pAdjust")}</button>}
      {(invalid || Boolean(error)) && <p role="alert" className="form-error">{t(invalid ? "pInvalid" :
        error instanceof ApiError && error.status === 409 ? "pConflict" :
          error instanceof ApiError && error.status === 422 ? "pInvalid" : "fFailed")}</p>}
      <div className="modal-actions">
        <button className="button" type="button" onClick={close} disabled={busy}>{t("cancel")}</button>
        <button className="button primary" disabled={busy}>{t(editor.fields ? "fSave" : "fConfirm")}</button>
      </div>
    </form>
  </Modal>;
}
