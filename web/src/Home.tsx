import { AlertCircle, ArrowRight, Check, FileUp, LoaderCircle, Search } from "lucide-react";
import { useRef, useState, type DragEvent } from "react";
import { type Row, type System } from "./api";
import { open, type Upload } from "./App";
import { day, useI18n, yen } from "./i18n";
import { isWorking, Pill, Stamp, useReasons } from "./ui";

type Filter = "all" | "review" | "registered" | "rejected";
type Props = { rows: Row[]; system: System | null; uploads: Upload[]; onUpload: (files: File[]) => void };

export function Home({ rows, system, uploads, onUpload }: Props) {
  const { lang, t } = useI18n();
  const reasons = useReasons();
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");

  const held = rows.filter((r) => r.status === "review");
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
    <main>
      <section className="hero">
        <div className="wrap">
          <div className="lead">
            <h1>{title}</h1>
            {working.length > 0 && (
              <div className="progress">
                <progress max={rows.length} value={rows.length - working.length} aria-label={t.heroReading(working.length)} />
                <span>{t.readProgress(rows.length - working.length, rows.length)}</span>
              </div>
            )}
            {registered.length > 0 && <p className="sum">{t.summary(registered.length, yen(total))}</p>}
            {system && <p>{system.auto_register ? t.policyAuto : t.policyManual}</p>}
          </div>
          <Uploader rows={rows} uploads={uploads} onUpload={onUpload} />
        </div>
      </section>

      {held.length > 0 && (
        <section className="wrap held">
          <h2>{t.needsDecision}</h2>
          <p className="note">{t.needsNote}</p>
          <ul className="cards">
            {held.map((row) => (
              <li key={row.id}>
                <button onClick={() => open(row.id)}>
                  <span className="sheet">
                    {row.pages > 0 && <img src={`/api/invoices/${row.id}/thumbnail`} alt="" loading="lazy" />}
                    <Stamp status="review" />
                  </span>
                  <span className="about">
                    <span className="tags">{reasons(row.findings).slice(0, 2).map((r) => <span key={r}>{r}</span>)}</span>
                    <strong lang={row.supplier_name ? "ja" : undefined}>{row.supplier_name || t.unknownSupplier}</strong>
                    <span className="quiet">{row.invoice_number || row.filename}</span>
                    <span className="money">{yen(row.total)}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {rows.length > 0 && (
        <section className="all">
          <div className="wrap">
            <div className="tools">
              <h2>{t.allInvoices}</h2>
              <div className="filters" role="group" aria-label={t.columns.status}>
                {(["all", "review", "registered", "rejected"] as Filter[]).map((f) => (
                  <button key={f} aria-pressed={filter === f} onClick={() => setFilter(f)}>{t.filters[f]} <b>{count(f)}</b></button>
                ))}
              </div>
              <label className="search">
                <Search size={17} aria-hidden="true" />
                <input type="search" placeholder={t.search} aria-label={t.search} value={query} onChange={(e) => setQuery(e.target.value)} />
              </label>
            </div>
            <div className="table">
              <table>
                <thead>
                  <tr>
                    <th>{t.columns.supplier}</th><th>{t.columns.number}</th><th>{t.columns.issued}</th>
                    <th>{t.columns.due}</th><th className="n">{t.columns.total}</th><th>{t.columns.status}</th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((row) => (
                    <tr key={row.id} onClick={() => open(row.id)}>
                      <td><a href={`#invoice-${row.id}`} lang={row.supplier_name ? "ja" : undefined}>{row.supplier_name || row.filename}</a></td>
                      <td>{row.invoice_number}</td>
                      <td>{day(row.issue_date, lang)}</td>
                      <td>{day(row.due_date, lang)}</td>
                      <td className="n">{yen(row.total)}</td>
                      <td>
                        <Pill status={row.status} />
                        <span className="quiet">
                          {row.status === "registered" && (row.route === "auto" ? t.automatic : t.byPerson)}
                          {row.status === "review" && reasons(row.findings)[0]}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {shown.length === 0 && <p className="nothing">{t.noMatch}</p>}
            </div>
          </div>
        </section>
      )}
    </main>
  );
}

function Uploader({ rows, uploads, onUpload }: Pick<Props, "rows" | "uploads" | "onUpload">) {
  const { lang, t } = useI18n();
  const reasons = useReasons();
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  function drop(e: DragEvent) {
    e.preventDefault();
    setOver(false);
    if (e.dataTransfer.files.length) onUpload(Array.from(e.dataTransfer.files));
  }

  return (
    <div className="uploader">
      <div className={`drop${over ? " over" : ""}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={drop}>
        <FileUp size={34} strokeWidth={1.6} aria-hidden="true" />
        <p className="big">{t.dropTitle}</p>
        <p>{t.dropHint}</p>
        <button onClick={() => input.current?.click()}>{t.choose}</button>
        <input ref={input} type="file" hidden multiple accept=".pdf,.jpg,.jpeg,.png" aria-label={t.choose}
          onChange={(e) => { onUpload(Array.from(e.target.files ?? [])); e.target.value = ""; }} />
      </div>
      {uploads.length > 0 && (
        <div className="added" aria-live="polite">
          <h2>{t.uploads}</h2>
          <ul>
            {uploads.map((u) => {
              const row = rows.find((r) => r.id === u.id);
              const busy = u.state === "sending" || (u.state !== "failed" && (!row || isWorking(row.status)));
              const good = row?.status === "registered";
              let text = u.state === "failed" ? u.error![lang] : t.uploading;
              if (row) text = row.status === "review" ? reasons(row.findings).join(", ") : t.status[row.status];
              if (u.state === "known") text = `${t.already} (${text})`;
              return (
                <li key={u.key} className={busy ? "" : good ? "good" : "look"}>
                  {busy ? <LoaderCircle className="spin" size={18} /> : good ? <Check size={18} /> : <AlertCircle size={18} />}
                  <span><b>{u.name}</b>{text}</span>
                  {row && !isWorking(row.status) && <a href={`#invoice-${row.id}`}>{t.open}<ArrowRight size={15} aria-hidden="true" /></a>}
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </div>
  );
}
