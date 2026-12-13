import { LoaderCircle, Play } from "lucide-react";
import { useEffect, useState } from "react";
import { type Finding, type Row, type Status } from "./api";
import { useI18n } from "./i18n";

const KANJI: Partial<Record<Status, string>> = { review: "保留", registered: "済", rejected: "却下" };

/** The ink stamp an office puts on paper. Always Japanese: it is a picture, and the status is written beside it. */
export function Stamp({ status }: { status: Status }) {
  const { t } = useI18n();
  return KANJI[status] ? <span className={`stamp is-${status}`} role="img" aria-label={t.status[status]} lang="ja">{KANJI[status]}</span> : null;
}

export const isWorking = (status: Status) => status === "queued" || status === "reading" || status === "read";

/** Starts one invoice. While it runs the button turns into a spinner, so it cannot be pressed twice. */
export function RunButton({ row, onRun }: { row: Row; onRun: (row: Row) => void }) {
  const { t } = useI18n();
  const name = row.invoice_number || row.filename;
  const label = isWorking(row.status) ? t.status.reading : row.status === "waiting" ? t.run : t.runAgain;
  return (
    <button type="button" className="run" aria-label={`${label}: ${name}`} title={label} disabled={isWorking(row.status)}
      onClick={(e) => { e.stopPropagation(); onRun(row); }}>
      {isWorking(row.status) ? <LoaderCircle size={18} aria-hidden="true" /> : <Play size={16} aria-hidden="true" />}
    </button>
  );
}

/** Counts up while the invoice runs, then stays at the time it took. */
export function Took({ row }: { row: Row }) {
  const { t } = useI18n();
  const working = isWorking(row.status);
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    if (!working) return;
    setNow(Date.now());
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [working]);
  const seconds = working ? (row.started ? Math.max(0, (now - Date.parse(row.started)) / 1000) : 0) : row.took;
  return seconds === null ? null : <span className={working ? undefined : "quiet"}>{t.seconds(working ? Math.floor(seconds) : Math.max(1, Math.round(seconds)))}</span>;
}

/** What running a registered invoice again found. */
export function Rerun({ row }: { row: Row }) {
  const { t } = useI18n();
  if (row.status !== "registered" || !row.rerun) return null;
  return <small className={row.rerun.same ? "" : "act"}>{row.rerun.failed ? t.rerunFailed : row.rerun.same ? t.sameResult : t.otherResult}</small>;
}

/** Invoices waiting for a person, the one that must be paid first on top. */
export const heldOf = (rows: Row[]) =>
  rows
    .filter((r) => r.status === "review")
    .sort((a, b) => (a.due_date ?? "9999").localeCompare(b.due_date ?? "9999") || a.id - b.id);

export function useReasons() {
  const { t } = useI18n();
  return (findings: Finding[]) => {
    const names = [...new Set(findings.map((f) => t.reasons[f.code] ?? t.reasons.other))];
    return names.length ? names : [t.reasons.none];
  };
}
