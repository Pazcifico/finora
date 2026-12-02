import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { LockKeyhole, Moon, Sun } from "lucide-react";
import { readStorage, writeStorage } from "./demo";
import { ApiError, identityApi, profileKey, type Member, type Organization, type Profile, type Session } from "./identityApi";
import { IconButton, Panel } from "./ui";

export function IdentityFrame({ children }: { children: ReactNode }) {
  const { t, i18n } = useTranslation();
  const [dark, setDark] = useState(() => readStorage("finora.theme") === "dark");
  const locale = i18n.language === "pt-BR" ? "pt-BR" : "en-US";
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    writeStorage("finora.theme", dark ? "dark" : "light");
  }, [dark]);
  useEffect(() => {
    document.documentElement.lang = locale;
    writeStorage("finora.language", locale);
  }, [locale]);
  return <div className="identity-shell">
    <header className="topbar">
      <Link to="/" className="brand" aria-label="Finora"><img src="/finora.svg" alt="" width="34" height="34"/>finora</Link>
      <div className="top-controls">
        <select aria-label={t("language")} value={locale} onChange={event => { void i18n.changeLanguage(event.target.value); }}>
          <option value="en-US">EN</option><option value="pt-BR">PT</option>
        </select>
        <IconButton label={t("theme")} pressed={dark} onClick={() => setDark(!dark)}>{dark ? <Sun size={19}/> : <Moon size={19}/>}</IconButton>
      </div>
    </header>
    <main className="identity-main">{children}<Link className="identity-demo" to="/">{t("toDemo")}</Link></main>
  </div>;
}

function ErrorNote({ error, login }: { error: unknown; login?: boolean }) {
  const { t } = useTranslation();
  if (!error) return null;
  const status = error instanceof ApiError ? error.status : undefined;
  return <p role="alert" className="form-error">{t(status === 429 ? "limited" :
    status === 422 ? "identityInputError" : login && status === 401 ? "signInError" :
      status === 401 ? "expired" : "requestError")}</p>;
}

export function Credentials({ register = false }: { register?: boolean }) {
  const { t } = useTranslation();
  const location = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const form = useMutation({
    gcTime: 0,
    mutationFn: (data: object) => identityApi<void>(register ? "/auth/register" : "/auth/login", "POST", data),
    onSuccess: async () => {
      if (register) { navigate("/login", { replace: true, state: { registered: true } }); return; }
      queryClient.removeQueries({ queryKey: ["identity"] });
      navigate("/account", { replace: true });
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    form.mutate(Object.fromEntries(new FormData(event.currentTarget)));
  }

  return <IdentityFrame><div className="credentials"><Panel>
    <header className="panel-heading"><span className="placeholder-icon"><LockKeyhole size={23}/></span>
      <h1>{t(register ? "register" : "login")}</h1><p>{t("accountIntro")}</p></header>
    {location.state?.registered === true && <p className="identity-message" role="status">{t("registered")}</p>}
    {location.state?.expired === true && <p className="identity-message" role="status">{t("expired")}</p>}
    <form className="transaction-form" onSubmit={submit}>
      {register && <label>{t("name")}<input name="name" autoComplete="name" maxLength={100} required/></label>}
      <label>{t("email")}<input name="email" type="email" autoComplete="username" maxLength={254} required/></label>
      <label>{t("password")}<input name="password" type="password" autoComplete={register ? "new-password" : "current-password"}
        minLength={register ? 12 : undefined} maxLength={128} required/></label>
      {register && <small>{t("passwordRule")}</small>}
      <ErrorNote error={form.error} login={!register}/>
      <button className="button primary" disabled={form.isPending}>{t(register ? "register" : "login")}</button>
    </form>
    <footer><Link to={register ? "/login" : "/register"}>{t(register ? "login" : "register")}</Link></footer>
  </Panel></div></IdentityFrame>;
}

export function Account() {
  const { t } = useTranslation();
  const profile = useQuery({
    queryKey: profileKey, queryFn: () => identityApi<Profile>("/auth/me"),
    retry: false, gcTime: 0, refetchInterval: 60_000, refetchOnWindowFocus: "always",
  });
  if (profile.error instanceof ApiError && profile.error.status === 401) {
    return <Navigate to="/login" replace state={{ expired: true }}/>;
  }
  return <IdentityFrame>{profile.isPending ? <p role="status">{t("accountLoading")}</p> :
    !profile.data ? <><ErrorNote error={profile.error}/><button className="button" onClick={() => { void profile.refetch(); }}>{t("retry")}</button></> :
      <AccountContent key={profile.data.id} profile={profile.data}/>}</IdentityFrame>;
}

function AccountContent({ profile }: { profile: Profile }) {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [notice, setNotice] = useState("");
  const organizations = useQuery({ queryKey: ["identity", "organizations", profile.id], queryFn: () => identityApi<Organization[]>("/organizations"), retry: false });
  const active = organizations.data?.find(org => org.id === profile.active_organization_id);
  const canViewMembers = active?.role === "owner" || active?.role === "admin";
  const members = useQuery({ queryKey: ["identity", "members", profile.id, active?.id], enabled: canViewMembers,
    queryFn: () => identityApi<Member[]>(`/organizations/${active?.id}/members`), retry: false });
  const sessions = useQuery({ queryKey: ["identity", "sessions", profile.id], queryFn: () => identityApi<Session[]>("/auth/sessions"), retry: false });
  const action = useMutation({
    gcTime: 0,
    mutationFn: ({ path, method, body }: { path: string; method?: string; body?: object }) =>
      identityApi<void>(path, method ?? "POST", body),
    onSuccess: async (_data, { path, method }) => {
      if (path === "/auth/logout" || (method === "DELETE" && sessions.data?.some(item => item.current && path.endsWith(item.id)))) {
        queryClient.removeQueries({ queryKey: ["identity"] });
        navigate("/login", { replace: true });
        return;
      }
      setNotice(path === "/auth/password" ? "passwordUpdated" : method === "DELETE" ? "revoked" :
        path.endsWith("/members") ? "memberAdded" : "");
      await queryClient.invalidateQueries({ queryKey: ["identity"] });
    },
    onError: async error => {
      if (error instanceof ApiError && error.status === 401) {
        await queryClient.invalidateQueries({ queryKey: profileKey });
      }
    },
  });

  const errors = organizations.error ?? members.error ?? sessions.error;
  if (errors instanceof ApiError && errors.status === 401) return <Navigate to="/login" replace state={{ expired: true }}/>;
  const submit = (path: string) => (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    action.mutate({ path, body: Object.fromEntries(new FormData(form)) }, { onSuccess: () => form.reset() });
  };
  const date = (value: string) => new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
  const busy = action.isPending;

  return <div className="account-content">
    <div className="page-heading"><div><h1>{t("account")}</h1><p>{t("identityIntro")}</p></div>
      <Link className="button primary" to="/finance">{t("fWorkspace")}</Link>
      <button className="button" disabled={busy} onClick={() => action.mutate({ path: "/auth/logout" })}>{t("logout")}</button></div>
    <ErrorNote error={action.error ?? errors}/>
    {!!errors && <button className="button" onClick={() => { void queryClient.invalidateQueries({ queryKey: ["identity"] }); }}>{t("retry")}</button>}
    <p role="status" className="positive">{notice && t(notice)}</p>
    <div className="account-grid">
      <div className="account-stack">
        <Panel><div className="panel-heading"><h2>{t("profileTitle")}</h2><p>{profile.name}</p><p>{profile.email}</p>
          <p>{t("accountId")} <code>{profile.id}</code></p></div></Panel>
        <Panel><div className="panel-heading"><h2>{t("organizations")}</h2></div>
          <div className="transaction-form">
            {organizations.isPending ? <p role="status">{t("accountLoading")}</p> : organizations.data?.length ?
              <label>{t("activeOrg")}<select value={active?.id ?? ""} disabled={busy} onChange={event => {
                if (event.target.value) action.mutate({ path: `/organizations/${event.target.value}/select` });
              }}><option value="" disabled>{t("chooseOrganization")}</option>
                {organizations.data.map(org => <option key={org.id} value={org.id}>{org.name} · {t(org.role)}</option>)}</select></label>
              : organizations.isSuccess && <p>{t("noOrganizations")}</p>}
          </div>
          <form className="transaction-form" onSubmit={submit("/organizations")}>
            <label>{t("organizationName")}<input name="name" maxLength={100} required/></label>
            <button className="button primary" disabled={busy}>{t("organizationNew")}</button>
          </form>
          {active && canViewMembers && <div className="transaction-form"><h3>{t("members")}</h3>
            {members.isPending && <p role="status">{t("accountLoading")}</p>}
            <ul className="identity-list">{members.data?.map(member => <li key={member.id}>{member.name}<small>{t(member.role)}</small></li>)}</ul>
            {active.role === "owner" && <form className="account-stack" onSubmit={submit(`/organizations/${active.id}/members`)}>
              <label>{t("memberId")}<input name="user_id" maxLength={36} required aria-describedby="member-id-hint"/></label>
              <small id="member-id-hint">{t("memberIdHint")}</small>
              <label>{t("direction")}<select name="role"><option value="member">{t("member")}</option><option value="admin">{t("admin")}</option></select></label>
              <button className="button" disabled={busy}>{t("addMember")}</button>
            </form>}
          </div>}
        </Panel>
      </div>
      <div className="account-stack">
        <Panel><div className="panel-heading"><h2>{t("security")}</h2></div>
          <form className="transaction-form" onSubmit={submit("/auth/password")}>
            <label>{t("currentPassword")}<input name="current_password" type="password" autoComplete="current-password" maxLength={128} required/></label>
            <label>{t("newPassword")}<input name="new_password" type="password" autoComplete="new-password" minLength={12} maxLength={128} required/></label>
            <small>{t("passwordRule")}</small><button className="button" disabled={busy}>{t("changePassword")}</button>
          </form>
        </Panel>
        <Panel><div className="panel-heading"><h2>{t("sessions")}</h2></div>
          <div className="transaction-form">{sessions.isPending && <p role="status">{t("accountLoading")}</p>}
            <ul className="identity-list">{sessions.data?.map(item => <li key={item.id}>
              <div><strong>{t(item.current ? "sessionCurrent" : "sessionOther")}</strong>
                <small>{t("sessionStarted", { date: date(item.created_at) })}</small><small>{t("sessionEnds", { date: date(item.expires_at) })}</small></div>
              <button className="button compact" disabled={busy} onClick={() => action.mutate({ path: `/auth/sessions/${item.id}`, method: "DELETE" })}>{t("revoke")}</button>
            </li>)}</ul>
          </div>
        </Panel>
      </div>
    </div>
  </div>;
}
