import { useEffect, useRef, useState } from "react";
import { type Row } from "./api";
import { type Upload } from "./App";
import { day, useI18n, yen } from "./i18n";
import { heldOf, isWorking, useReasons } from "./ui";

type Filter = "all" | "review" | "registered" | "rejected";
type Props = { rows: Row[]; uploads: Upload[]; onUpload: (files: File[]) => void };

export function Home({ rows, uploads, onUpload }: Props) {
  const { lang, t } = useI18n();
  const reasons = useReasons();
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const over = useFileDrop(onUpload);

  const held = heldOf(rows);
  const working = rows.filter((r) => isWorking(r.status));
  const registered = rows.filter((r) => r.status === "registered");
  const total = registered.reduce((sum, r) => sum + (r.total ?? 0), 0);

  const needle = query.trim().toLowerCase();
  const shown = rows
    .filter((r) => filter === "all" || r.status === filter)
    .filter((r) => !needle || `${r.supplier_name} ${r.invoice_number} ${r.filename}`.toLowerCase().includes(needle))
    .reverse();
  const count = (f: Filter) => (f === "all" ? rows.length : rows.filter((r) => r.status === f).length);

  let title = t.heroClear;
  if (working.length) title = t.heroReading(working.length);
  else if (held.length) title = t.heroHeld(held.length);
  else if (!rows.length) title = t.heroEmpty;

  return (
    <main className="home">
      <div className="opening">
        <div>
          <h1>{title}</h1>
          {working.length > 0 && (
            <div className="progress">
              <progress max={rows.length} value={rows.length - working.length} aria-label={t.heroReading(working.length)} />
              <span>{t.readProgress(rows.length - working.length, rows.length)}</span>
            </div>
          )}
          {registered.length > 0 && <p>{t.summary(registered.length, yen(total))}</p>}
        </div>
        <div className="add">
          <button className="primary" onClick={() => input.current?.click()}>{t.choose}</button>
          <span>{t.dropHint}</span>
          <input ref={input} type="file" hidden multiple accept=".pdf,.jpg,.jpeg,.png,.tif,.tiff,.webp,.heic,.heif,.bmp,.gif,.xlsx,.xlsm" aria-label={t.choose}
            onChange={(e) => { onUpload(Array.from(e.target.files ?? [])); e.target.value = ""; }} />
        </div>
      </div>

      {uploads.length > 0 && (
        <section aria-live="polite">
          <h2>{t.uploads}</h2>
          <ul className="uploads">
            {uploads.map((u) => {
              const row = rows.find((r) => r.id === u.id);
              const busy = u.state === "sending" || (u.state !== "failed" && (!row || isWorking(row.status)));
              let text = u.state === "failed" ? u.error![lang] : t.uploading;
              if (row) text = row.status === "review" ? reasons(row.findings).join(", ") : t.status[row.status];
              if (u.state === "known") text = `${t.already} (${text})`;
              return (
                <li key={u.key} className={busy ? "busy" : ""}>
                  <b>{u.name}</b>
                  <span className={u.state === "failed" || row?.status === "review" ? "act" : ""}>{text}</span>
                  {row && !isWorking(row.status) && <a href={`#invoice-${row.id}`}>{t.open}</a>}
                </li>
              );
            })}
          </ul>
        </section>
      )}

      {held.length > 0 && (
        <section>
          <h2>{t.needsDecision}</h2>
          <ul className="held">
            {held.map((row) => (
              <li key={row.id}>
                <a href={`#invoice-${row.id}`}>
                  <span className="sheet">{row.pages > 0 && <img src={`/api/invoices/${row.id}/thumbnail`} alt="" loading="lazy" />}</span>
                  <span className="who">
                    <strong lang={row.supplier_name ? "ja" : undefined}>{row.supplier_name || t.unknownSupplier}</strong>
                    <span>{row.invoice_number || row.filename}</span>
                  </span>
                  <span className="act">{reasons(row.findings).slice(0, 2).join(", ")}</span>
                  <span className="when">{row.due_date && t.dueOn(day(row.due_date, lang))}</span>
                  <span className="money">{yen(row.total)}</span>
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}

      {rows.length > 0 && (
        <section>
          <div className="tools">
            <h2>{t.allInvoices}</h2>
            <div className="filters" role="group" aria-label={t.columns.status}>
              {(["all", "review", "registered", "rejected"] as Filter[]).map((f) => (
                <button key={f} aria-pressed={filter === f} onClick={() => setFilter(f)}>{t.filters[f]} {count(f)}</button>
              ))}
            </div>
            <input type="search" placeholder={t.search} aria-label={t.search} value={query} onChange={(e) => setQuery(e.target.value)} />
          </div>
          <div className="table">
            <table>
              <thead>
                <tr>
                  <th>{t.columns.supplier}</th><th>{t.columns.number}</th><th>{t.columns.issued}</th>
                  <th>{t.columns.due}</th><th>{t.columns.status}</th><th className="n">{t.columns.total}</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((row) => (
                  <tr key={row.id} onClick={() => { location.hash = `invoice-${row.id}`; }}>
                    <td><a href={`#invoice-${row.id}`} lang={row.supplier_name ? "ja" : undefined}>{row.supplier_name || row.filename}</a></td>
                    <td>{row.invoice_number}</td>
                    <td>{day(row.issue_date, lang)}</td>
                    <td>{day(row.due_date, lang)}</td>
                    <td className={row.status === "review" ? "act" : ""}>
                      {t.status[row.status]}
                      {row.status === "registered" && <span className="quiet"> {row.route === "auto" ? t.automatic : t.byPerson}</span>}
                    </td>
                    <td className="n">{yen(row.total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {shown.length === 0 && <p className="nothing">{t.noMatch}</p>}
          </div>
        </section>
      )}
      {over && <div className="dropping">{t.dropTitle}</div>}
    </main>
  );
}

/** The whole page takes files, so there is no target to aim for. Returns whether files are being dragged over it. */
function useFileDrop(onFiles: (files: File[]) => void) {
  const [over, setOver] = useState(false);
  const latest = useRef(onFiles);
  latest.current = onFiles;
  useEffect(() => {
    const hasFiles = (e: DragEvent) => e.dataTransfer?.types.includes("Files") ?? false;
    const move = (e: DragEvent) => { if (hasFiles(e)) { e.preventDefault(); setOver(true); } };
    const leave = (e: DragEvent) => { if (!e.relatedTarget) setOver(false); };
    const drop = (e: DragEvent) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      setOver(false);
      latest.current(Array.from(e.dataTransfer!.files));
    };
    window.addEventListener("dragover", move);
    window.addEventListener("dragleave", leave);
    window.addEventListener("drop", drop);
    return () => {
      window.removeEventListener("dragover", move);
      window.removeEventListener("dragleave", leave);
      window.removeEventListener("drop", drop);
    };
  }, []);
  return over;
}
