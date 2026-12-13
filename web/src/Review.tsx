import { ArrowLeft, ChevronLeft, ChevronRight, LoaderCircle, Play, X } from "lucide-react";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { api, AppError, type Doc, type Finding, type Invoice, type Line, type Row, type System } from "./api";
import { open } from "./App";
import { useI18n, yen } from "./i18n";
import { heldOf, isWorking, Rerun, Stamp, Took } from "./ui";
import { Viewer } from "./Viewer";

type Props = { id: number; rows: Row[]; partners: System["partners"]; onChanged: () => void; onRun: (row: Row) => void };

export function Review({ id, rows, partners, onChanged, onRun }: Props) {
  const { lang, t } = useI18n();
  const [doc, setDoc] = useState<Doc | null>(null);
  const [draft, setDraft] = useState<Invoice | null>(null);
  const [confirmed, setConfirmed] = useState<string[]>([]);
  const [rejecting, setRejecting] = useState<string | null>(null);
  const [error, setError] = useState<AppError | null>(null);
  const [busy, setBusy] = useState(false);

  const show = useCallback((next: Doc) => {
    setDoc(next);
    setDraft(next.invoice);
    setConfirmed((ticks) => ticks.filter((m) => next.findings.some((f) => f.message === m)));
  }, []);

  // Load once, and again only when an invoice that was being read becomes ready. Never over someone's typing.
  const row = rows.find((r) => r.id === id);
  const working = isWorking(row?.status ?? "review");
  useEffect(() => {
    let live = true;
    api.get(id).then((d) => live && show(d), (e: AppError) => live && setError(e));
    return () => { live = false; };
  }, [id, working, row?.started, show]);

  async function act(action: () => Promise<Doc>) {
    setBusy(true);
    setError(null);
    try {
      show(await action());
      setRejecting(null);
    } catch (e) {
      setError(e as AppError);
      await api.get(id).then((d) => setDoc(d), () => undefined); // the findings may have changed; keep the typing
    }
    setBusy(false);
    onChanged();
  }

  if (!doc) return <main className="empty">{error ? error[lang] : t.opening}</main>;

  const held = heldOf(rows);
  const place = held.findIndex((r) => r.id === id);
  const following = held.find((r) => r.id !== id);
  const waiting = row?.status === "waiting";
  const ready = draft !== null && !working && !isWorking(doc.status);
  const editable = doc.status === "review";
  const changed = JSON.stringify(draft) !== JSON.stringify(doc.invoice);
  const say = (f: Finding) => (lang === "ja" ? f.message_ja : f.message);
  const blocks = doc.findings.filter((f) => f.level === "block");
  const looks = doc.findings.filter((f) => f.level === "review");
  const open_ = looks.filter((f) => !confirmed.includes(f.message)).length;

  let hint = "";
  if (changed) hint = t.hintChanged;
  else if (blocks.length) hint = t.hintBlocked;
  else if (open_) hint = t.hintTick(open_);

  return (
    <main className="review">
      <div className="path">
        <button className="text" onClick={() => open(null)}><ArrowLeft size={17} aria-hidden="true" />{t.back}</button>
        {place >= 0 && held.length > 1 && (
          <div className="steps">
            <span>{t.position(place + 1, held.length)}</span>
            <button className="icon" aria-label={t.previous} disabled={place === 0} onClick={() => open(held[place - 1].id)}><ChevronLeft size={19} /></button>
            <button className="icon" aria-label={t.next} disabled={place === held.length - 1} onClick={() => open(held[place + 1].id)}><ChevronRight size={19} /></button>
          </div>
        )}
      </div>

      <Viewer doc={doc} version={row?.took === null ? "" : row?.started ?? ""} />

      <section className="panel">
        {row && <RunBar row={row} reader={doc.reader} onRun={() => { setConfirmed([]); setError(null); onRun({ ...row, edited: row.edited || (ready && changed) }); }} />}
        {!ready ? (
          <p className="nothing">{waiting ? t.notRunYet : t.beingRead}</p>
        ) : (
          <>
            <div className="heading">
              <div>
                <h1 lang={draft.supplier_name ? "ja" : undefined}>{draft.supplier_name || t.unknownSupplier}</h1>
                <p>{draft.invoice_number}</p>
              </div>
              <Stamp status={doc.status} />
            </div>

            {editable && blocks.length > 0 && (
              <div className="issue">
                <h2>{t.mustFix}</h2>
                {blocks.map((f, i) => <p key={i}>{say(f)}</p>)}
              </div>
            )}
            {editable && looks.length > 0 && (
              <div className="issue">
                <h2>{t.mustLook}</h2>
                {looks.map((f, i) => (
                  <label key={i}>
                    <input type="checkbox" checked={confirmed.includes(f.message)} disabled={changed || busy}
                      onChange={(e) => setConfirmed(e.target.checked ? [...confirmed, f.message] : confirmed.filter((m) => m !== f.message))} />
                    <span>{say(f)}</span>
                  </label>
                ))}
              </div>
            )}
            {editable && doc.findings.length === 0 && !changed && <p className="result">{t.allClear}</p>}
            {!editable && (
              <div className="result">
                <p>{doc.status === "registered" ? t.registeredAs(doc.accounting_id, doc.route === "auto") : t.rejectedNote}</p>
                {doc.route !== "auto" && (following
                  ? <button className="primary" onClick={() => open(following.id)}>{t.nextHeld}</button>
                  : <span>{t.noneLeft}</span>)}
              </div>
            )}

            <Form draft={draft} findings={editable ? doc.findings : []} partners={partners} editable={editable && !busy} onChange={setDraft} />
            <History events={doc.events} />
          </>
        )}

        {ready && editable && (
          <div className="actions">
            {error && <p className="error" role="alert">{error[lang]}</p>}
            {rejecting === null ? (
              <>
                <p>{hint}</p>
                <button className="danger" disabled={busy} onClick={() => setRejecting(blocks.some((f) => f.code === "DUPLICATE") ? t.duplicate : "")}>{t.reject}</button>
                {changed ? (
                  <button className="primary" disabled={busy} onClick={() => act(() => api.correct(id, draft))}>{t.checkChanges}</button>
                ) : (
                  <>
                    <button className="secondary" disabled={busy} onClick={() => act(() => api.recheck(id))}>{t.recheck}</button>
                    <button className="primary" disabled={busy || blocks.length > 0 || open_ > 0} onClick={() => act(() => api.approve(id, confirmed))}>{t.register}</button>
                  </>
                )}
              </>
            ) : (
              <form onSubmit={(e) => { e.preventDefault(); act(() => api.reject(id, rejecting)); }}>
                <input autoFocus aria-label={t.rejectAsk} placeholder={t.rejectAsk} value={rejecting} onChange={(e) => setRejecting(e.target.value)} />
                <button type="button" className="secondary" onClick={() => setRejecting(null)}>{t.cancel}</button>
                <button className="danger solid" disabled={busy || !rejecting.trim()}>{t.rejectConfirm}</button>
              </form>
            )}
          </div>
        )}
      </section>
    </main>
  );
}

/** Run or run again, with what is known about the last run. */
function RunBar({ row, reader, onRun }: { row: Row; reader: string; onRun: () => void }) {
  const { lang, t } = useI18n();
  const working = isWorking(row.status), waiting = row.status === "waiting";
  return (
    <div className="runbar">
      <button className={waiting ? "primary" : "secondary"} disabled={working} onClick={onRun}>
        {working ? <LoaderCircle size={17} aria-hidden="true" /> : <Play size={15} aria-hidden="true" />}
        {working ? t.status.reading : waiting ? t.run : t.runAgain}
      </button>
      {!waiting && (
        <dl>
          <div><dt>{t.columns.time}</dt><dd><Took row={row} /></dd></div>
          {!working && row.started && <div><dt>{t.lastRun}</dt><dd>{new Date(row.started).toLocaleString(lang === "ja" ? "ja-JP" : "en-GB", { dateStyle: "medium", timeStyle: "short" })}</dd></div>}
          {!working && reader && <div><dt>{t.readBy}</dt><dd>{reader}</dd></div>}
        </dl>
      )}
      <Rerun row={row} />
    </div>
  );
}

type FormProps = { draft: Invoice; findings: Finding[]; partners: System["partners"]; editable: boolean; onChange: (invoice: Invoice) => void };

function Form({ draft, findings, partners, editable, onChange }: FormProps) {
  const { t } = useI18n();
  const set = (patch: Partial<Invoice>) => onChange({ ...draft, ...patch });
  const setLine = (index: number, patch: Partial<Line>) =>
    set({ lines: draft.lines.map((line, i) => (i === index ? { ...line, ...patch } : line)) });
  const level = (field: string) => findings.find((f) => f.field === field || f.field.startsWith(`${field}.`))?.level ?? "";

  const text = (key: "supplier_name" | "registration_no" | "invoice_number" | "addressee" | "bank_details", wide = false) => (
    <Field label={t.fields[key]} level={level(key)} wide={wide}>
      <input value={draft[key]} onChange={(e) => set({ [key]: e.target.value })} />
    </Field>
  );
  const date = (key: "issue_date" | "due_date") => (
    <Field label={t.fields[key]} level={level(key)}>
      <input type="date" value={draft[key] ?? ""} onChange={(e) => set({ [key]: e.target.value || null })} />
    </Field>
  );

  return (
    <fieldset disabled={!editable}>
      <h2>{t.sections.invoice}</h2>
      <div className="grid">
        {text("invoice_number")}
        {text("addressee")}
        {date("issue_date")}
        {date("due_date")}
        {draft.handwriting.length > 0 && (
          <div className="field wide"><span>{t.fields.handwriting}</span><p className="pen" lang="ja">{draft.handwriting.join(" / ")}</p></div>
        )}
      </div>

      <h2>{t.sections.supplier}</h2>
      <div className="grid">
        <Field label={t.fields.partner_code} level={level("partner_code")} wide>
          <select value={draft.partner_code ?? ""} onChange={(e) => set({ partner_code: e.target.value || null })}>
            <option value="">{t.notInList}</option>
            {partners.map((p) => <option key={p.code} value={p.code}>{p.name} ({p.code})</option>)}
          </select>
        </Field>
        {text("supplier_name")}
        {text("registration_no")}
        {text("bank_details", true)}
      </div>

      <h2>{t.sections.lines}</h2>
      <div className="lines">
        <table>
          <thead>
            <tr>
              <th>{t.fields.description}</th><th className="n">{t.fields.quantity}</th><th>{t.fields.unit}</th>
              <th className="n">{t.fields.unit_price}</th><th>{t.fields.tax_rate}</th><th className="n">{t.fields.amount}</th>{editable && <th aria-hidden="true" />}
            </tr>
          </thead>
          <tbody>
            {draft.lines.map((line, i) => {
              const name = (key: string) => `${t.fields.lines} ${i + 1} ${t.fields[key]}`;
              return (
                <tr key={i} className={level(`lines.${i}`) && "marked"}>
                  <td><input aria-label={name("description")} title={line.description} value={line.description} onChange={(e) => setLine(i, { description: e.target.value })} /></td>
                  <td><Num label={name("quantity")} value={line.quantity} onChange={(v) => setLine(i, { quantity: v })} /></td>
                  <td><input aria-label={name("unit")} value={line.unit} onChange={(e) => setLine(i, { unit: e.target.value })} /></td>
                  <td><Num label={name("unit_price")} value={line.unit_price} onChange={(v) => setLine(i, { unit_price: v })} /></td>
                  <td>
                    <select aria-label={name("tax_rate")} value={line.tax_rate ?? ""} onChange={(e) => setLine(i, { tax_rate: e.target.value ? Number(e.target.value) : null })}>
                      <option value="">?</option><option value="10">10%</option><option value="8">8%</option>
                    </select>
                  </td>
                  <td><Num label={name("amount")} value={line.amount} onChange={(v) => setLine(i, { amount: v })} /></td>
                  {editable && <td><button type="button" className="icon" aria-label={t.removeLine(i + 1)} onClick={() => set({ lines: draft.lines.filter((_, j) => j !== i) })}><X size={16} /></button></td>}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {editable && (
        <p className="adders">
          <button type="button" className="text" onClick={() => set({ lines: [...draft.lines, { description: "", quantity: null, unit: "", unit_price: null, tax_rate: 10, amount: null }] })}>{t.addLine}</button>
          {draft.taxes.length < 2 && (
            <button type="button" className="text" onClick={() => set({ taxes: [...draft.taxes, { rate: draft.taxes[0]?.rate === 10 ? 8 : 10, taxable: null, tax: null }] })}>{t.addTax}</button>
          )}
        </p>
      )}

      <div className="totals">
        <Amount label={t.fields.subtotal} level={level("subtotal")} value={draft.subtotal} onChange={(v) => set({ subtotal: v })} />
        {draft.taxes.map((tax, i) => (
          <Amount key={i} label={t.taxOn(String(tax.rate ?? "?"), yen(tax.taxable))} level={level("taxes")} value={tax.tax}
            onChange={(v) => set({ taxes: draft.taxes.map((x, j) => (j === i ? { ...x, tax: v } : x)) })} />
        ))}
        <Amount label={t.fields.total} level={level("total")} value={draft.total} strong onChange={(v) => set({ total: v })} />
      </div>
    </fieldset>
  );
}

function Field({ label, level, wide, children }: { label: string; level: string; wide?: boolean; children: ReactNode }) {
  return <label className={`field${level ? " flagged" : ""}${wide ? " wide" : ""}`}><span>{label}</span>{children}</label>;
}

function Amount(props: { label: string; level: string; value: number | null; strong?: boolean; onChange: (value: number | null) => void }) {
  return (
    <label className={`field${props.level ? " flagged" : ""}${props.strong ? " strong" : ""}`}>
      <span>{props.label}</span>
      <Num label={props.label} value={props.value} onChange={props.onChange} />
    </label>
  );
}

/** Shows 1,250 but edits plain digits, and keeps half-typed text such as "-" until it is a number. */
function Num({ label, value, onChange }: { label: string; value: number | null; onChange: (value: number | null) => void }) {
  const [typing, setTyping] = useState<string | null>(null);
  return (
    <input className="n" inputMode="decimal" aria-label={label}
      value={typing ?? value?.toLocaleString("en-US") ?? ""}
      onFocus={() => setTyping(value?.toString() ?? "")}
      onBlur={() => setTyping(null)}
      onChange={(e) => {
        setTyping(e.target.value);
        const clean = e.target.value.replace(/[,\s¥]/g, "");
        onChange(clean === "" || Number.isNaN(Number(clean)) ? null : Number(clean));
      }} />
  );
}

function History({ events }: { events: Doc["events"] }) {
  const { lang, t } = useI18n();

  function detail(event: Doc["events"][number]) {
    if (event.detail.startsWith('{"en"')) return (JSON.parse(event.detail) as { en: string; ja: string })[lang];
    if (event.action !== "corrected") return event.detail;
    // "due_date: 2026-02-25 -> 2026-03-15" with the field names in the reader's language
    return event.detail.replace(/(^|; |\d )([a-z_]+)(?=:| \d)/g, (_, before, key) => `${before}${t.fields[key] ?? key}`).replace(/->/g, "→").replace(/None/g, "-");
  }

  return (
    <details>
      <summary>{t.sections.history}</summary>
      <ol>
        {events.map((e) => (
          <li key={e.id}>
            <b>{t.actions[e.action] ?? e.action}</b>
            <span className="quiet">{t.actors[e.actor] ?? e.actor}, {new Date(e.at).toLocaleString(lang === "ja" ? "ja-JP" : "en-GB", { dateStyle: "medium", timeStyle: "short" })}</span>
            {e.detail && <p>{detail(e)}</p>}
          </li>
        ))}
      </ol>
    </details>
  );
}
