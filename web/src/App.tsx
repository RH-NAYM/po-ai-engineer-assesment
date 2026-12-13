import { X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api, AppError, type Row, type System } from "./api";
import { Home } from "./Home";
import { useI18n, type Lang } from "./i18n";
import { Review } from "./Review";

export type Upload = { key: number; name: string; state: "sending" | "sent" | "known" | "failed"; id?: number; error?: AppError };
let uploadKey = 0;

const route = () => Number(/^#invoice-(\d+)$/.exec(location.hash)?.[1]) || null;

/** The address decides the page, so the browser's Back button works. */
export const open = (id: number | null) => { location.hash = id === null ? "" : `invoice-${id}`; };

export function App() {
  const { lang, setLang, t } = useI18n();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [system, setSystem] = useState<System | null>(null);
  const [current, setCurrent] = useState(route);
  const [error, setError] = useState<AppError | null>(null);
  const [uploads, setUploads] = useState<Upload[]>([]);
  const [notice, setNotice] = useState<AppError | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [list, status] = await Promise.all([api.list(), api.system()]);
      setRows(list);
      setSystem(status);
      setError(null);
    } catch (e) {
      setError(e as AppError);
    }
  }, []);

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 2000);
    const follow = () => { setCurrent(route()); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", follow);
    return () => { clearInterval(timer); window.removeEventListener("hashchange", follow); };
  }, [refresh]);

  // A warning stays long enough to read, and a new one starts the clock again
  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(null), 9000);
    return () => clearTimeout(timer);
  }, [notice]);

  async function run(row: Row) {
    if (row.edited && !window.confirm(t.loseChanges)) return;
    try {
      await api.run(row.id);
      setNotice(null);
    } catch (e) {
      setNotice(e as AppError);
    }
    await refresh();
  }

  async function upload(files: File[]) {
    const batch = files.map((file) => ({ file, key: ++uploadKey }));
    setUploads((list) => [...batch.map(({ file, key }): Upload => ({ key, name: file.name, state: "sending" })), ...list]);
    const settle = (key: number, patch: Partial<Upload>) =>
      setUploads((list) => list.map((u) => (u.key === key ? { ...u, ...patch } : u)));
    for (const { file, key } of batch) {
      try {
        const result = await api.upload(file);
        settle(key, { id: result.id, state: result.new ? "sent" : "known" });
      } catch (e) {
        settle(key, { state: "failed", error: e as AppError });
      }
    }
    refresh();
  }

  return (
    <>
      <header className="bar">
        <button className="brand" onClick={() => open(null)}>
          {t.brand}
        </button>
        {system && <span className={system.accounting_up ? "link" : "link act"}>{system.accounting_up ? t.accountingUp : t.accountingDown}</span>}
        <div className="switch" role="group" aria-label={t.language}>
          {([["ja", "日本語"], ["en", "English"]] as [Lang, string][]).map(([code, name]) => (
            <button key={code} lang={code} aria-pressed={lang === code} onClick={() => setLang(code)}>{name}</button>
          ))}
        </div>
      </header>
      {error && <p className="banner" role="alert">{error[lang]}</p>}
      {system && system.missing_in_accounting.length > 0 && (
        <p className="banner" role="alert">
          {t.mismatch(system.missing_in_accounting.map((id) => `#${id}`).join(", "))}
          <button onClick={() => api.sendAgain().then(setSystem, setError)}>{t.sendAgain}</button>
        </p>
      )}
      {rows && (current === null
        ? <Home rows={rows} uploads={uploads} limit={system?.max_running ?? 3} onUpload={upload} onRun={run} onClear={() => setUploads([])} />
        : <Review key={current} id={current} rows={rows} partners={system?.partners ?? []} onChanged={refresh} onRun={run} />)}
      {notice && (
        <div className="notice" role="alert">
          <p>{notice[lang]}</p>
          <button className="icon" aria-label={t.close} onClick={() => setNotice(null)}><X size={18} /></button>
        </div>
      )}
    </>
  );
}
