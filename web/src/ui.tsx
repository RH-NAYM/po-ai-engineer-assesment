import { type Finding, type Status } from "./api";
import { useI18n } from "./i18n";

const KANJI: Partial<Record<Status, string>> = { review: "保留", registered: "済", rejected: "却下" };

/** The ink stamp an office puts on paper. Always Japanese: it is a picture, and the status is written beside it. */
export function Stamp({ status }: { status: Status }) {
  const { t } = useI18n();
  return KANJI[status] ? <span className={`stamp is-${status}`} role="img" aria-label={t.status[status]} lang="ja">{KANJI[status]}</span> : null;
}

export function Pill({ status }: { status: Status }) {
  const { t } = useI18n();
  return <span className={`pill is-${status}`}>{t.status[status]}</span>;
}

export const isWorking = (status: Status) => status === "queued" || status === "reading" || status === "read";

export function useReasons() {
  const { t } = useI18n();
  return (findings: Finding[]) => {
    const names = [...new Set(findings.map((f) => t.reasons[f.code] ?? t.reasons.other))];
    return names.length ? names : [t.reasons.none];
  };
}
