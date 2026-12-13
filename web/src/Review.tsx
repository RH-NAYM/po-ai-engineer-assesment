import { useEffect, useState, type ReactNode } from "react";
import { api, yen, type Doc, type Finding, type Invoice, type Line, type System } from "./api";
import { Stamp } from "./App";

type Props = { id: number; partners: System["partners"]; onChanged: () => void };

export function Review({ id, partners, onChanged }: Props) {
  const [doc, setDoc] = useState<Doc | null>(null);
  const [draft, setDraft] = useState<Invoice | null>(null);
  const [confirmed, setConfirmed] = useState<string[]>([]);
  const [rejecting, setRejecting] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [zoom, setZoom] = useState(false);

  function show(next: Doc) {
    setDoc(next);
    setDraft(next.invoice);
    setConfirmed((ticks) => ticks.filter((m) => next.findings.some((f) => f.message === m)));
  }

  useEffect(() => {
    let live = true;
    api.get(id).then((d) => live && show(d)).catch((e: Error) => live && setError(e.message));
    return () => { live = false; };
  }, [id]);

  async function act(action: () => Promise<Doc>) {
    setBusy(true);
    setError("");
    try {
      show(await action());
    } catch (e) {
      setError((e as Error).message);
      await api.get(id).then(show).catch(() => undefined); // findings may have changed
    }
    setBusy(false);
    onChanged();
  }

  if (!doc) return <p className="nothing">{error || "Opening…"}</p>;
  if (!draft) return <p className="nothing">{doc.filename} is being read.</p>;

  const open = doc.status === "review";
  const changed = JSON.stringify(draft) !== JSON.stringify(doc.invoice);
  const blocks = doc.findings.filter((f) => f.level === "block");
  const reviews = doc.findings.filter((f) => f.level === "review");
  const unticked = reviews.filter((f) => !confirmed.includes(f.message)).length;
  const set = (patch: Partial<Invoice>) => setDraft({ ...draft, ...patch });
  const setLine = (index: number, patch: Partial<Line>) =>
    set({ lines: draft.lines.map((line, i) => (i === index ? { ...line, ...patch } : line)) });
  const flag = (field: string) => doc.findings.find((f) => f.field === field || f.field.startsWith(`${field}.`));

  let hint = "";
  if (changed) hint = "Check your changes before registering.";
  else if (blocks.length) hint = "Fix the points marked in red, or reject the invoice.";
  else if (unticked) hint = `Tick ${unticked === 1 ? "the point" : `all ${unticked} points`} above once you have looked.`;

  return (
    <div className="workspace">
      <div className={`paper${zoom ? " zoomed" : ""}`}>
        {Array.from({ length: doc.pages }, (_, i) => (
          <button key={i} onClick={() => setZoom(!zoom)} title={zoom ? "Fit to width" : "Enlarge"}>
            <img src={`/api/invoices/${id}/pages/${i + 1}`} alt={`Page ${i + 1} of ${doc.filename}`} />
          </button>
        ))}
        {doc.pages === 0 && <p className="nothing">This file has no page to show.</p>}
      </div>

      <div className="form">
        <div className="title">
          <div>
            <h2>{draft.supplier_name || "Unknown supplier"}</h2>
            <p>{draft.invoice_number || "No invoice number"}, {doc.filename}</p>
          </div>
          <Stamp status={doc.status} large />
        </div>

        {open && doc.findings.length > 0 && (
          <ul className="findings" aria-label="Points to settle">
            {blocks.map((f, i) => <li key={`b${i}`} className="block">{f.message}</li>)}
            {reviews.map((f, i) => (
              <li key={`r${i}`}>
                <label>
                  <input type="checkbox" checked={confirmed.includes(f.message)} disabled={changed}
                    onChange={(e) => setConfirmed(e.target.checked ? [...confirmed, f.message] : confirmed.filter((m) => m !== f.message))} />
                  {f.message}
                </label>
              </li>
            ))}
          </ul>
        )}
        {open && doc.findings.length === 0 && <p className="clear">All checks pass.</p>}
        {doc.status === "registered" && (
          <p className="clear">Registered as {doc.accounting_id} {doc.route === "auto" ? "automatically" : "by a person"}, then read back and compared.</p>
        )}

        <fieldset disabled={!open || busy}>
          <div className="fields">
            <Field label="Supplier in accounting" ja="取引先" finding={flag("partner_code")} wide>
              <select value={draft.partner_code ?? ""} onChange={(e) => set({ partner_code: e.target.value || null })}>
                <option value="">Not in the master</option>
                {partners.map((p) => <option key={p.code} value={p.code}>{p.name} ({p.code})</option>)}
              </select>
            </Field>
            <Text label="Printed supplier" ja="請求元" value={draft.supplier_name} finding={flag("supplier_name")} onChange={(v) => set({ supplier_name: v })} />
            <Text label="Registration number" ja="登録番号" value={draft.registration_no} finding={flag("registration_no")} onChange={(v) => set({ registration_no: v })} />
            <Text label="Invoice number" ja="請求書番号" value={draft.invoice_number} finding={flag("invoice_number")} onChange={(v) => set({ invoice_number: v })} />
            <Text label="Addressed to" ja="宛先" value={draft.addressee} finding={flag("addressee")} onChange={(v) => set({ addressee: v })} />
            <Text label="Issue date" ja="発行日" type="date" value={draft.issue_date ?? ""} finding={flag("issue_date")} onChange={(v) => set({ issue_date: v || null })} />
            <Text label="Due date" ja="お支払期日" type="date" value={draft.due_date ?? ""} finding={flag("due_date")} onChange={(v) => set({ due_date: v || null })} />
            <Text label="Bank account" ja="お振込先" value={draft.bank_details} finding={flag("bank_details")} onChange={(v) => set({ bank_details: v })} wide />
            {draft.handwriting.length > 0 && (
              <div className="field wide marked">
                <span>Handwriting as the AI read it <i lang="ja">手書き</i></span>
                <p className="note" lang="ja">{draft.handwriting.join(" / ")}</p>
              </div>
            )}
          </div>

          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Description <i lang="ja">品名</i></th><th className="n">Qty <i lang="ja">数量</i></th><th>Unit <i lang="ja">単位</i></th>
                  <th className="n">Unit price <i lang="ja">単価</i></th><th className="n">Tax <i lang="ja">税率</i></th><th className="n">Amount <i lang="ja">金額</i></th>
                  {open && <th><span className="sr">Remove</span></th>}
                </tr>
              </thead>
              <tbody>
                {draft.lines.map((line, i) => (
                  <tr key={i} className={flag(`lines.${i}`) ? "marked" : ""}>
                    <td><input aria-label={`Line ${i + 1} description`} value={line.description} onChange={(e) => setLine(i, { description: e.target.value })} /></td>
                    <td><Num label={`Line ${i + 1} quantity`} value={line.quantity} onChange={(v) => setLine(i, { quantity: v })} /></td>
                    <td><input aria-label={`Line ${i + 1} unit`} value={line.unit} onChange={(e) => setLine(i, { unit: e.target.value })} /></td>
                    <td><Num label={`Line ${i + 1} unit price`} value={line.unit_price} onChange={(v) => setLine(i, { unit_price: v })} /></td>
                    <td>
                      <select aria-label={`Line ${i + 1} tax rate`} value={line.tax_rate ?? ""} onChange={(e) => setLine(i, { tax_rate: e.target.value ? Number(e.target.value) : null })}>
                        <option value="">?</option><option value="10">10%</option><option value="8">8%</option>
                      </select>
                    </td>
                    <td><Num label={`Line ${i + 1} amount`} value={line.amount} onChange={(v) => setLine(i, { amount: v })} /></td>
                    {open && <td><button type="button" className="quiet" aria-label={`Remove line ${i + 1}`} onClick={() => set({ lines: draft.lines.filter((_, j) => j !== i) })}>×</button></td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {open && (
            <p className="adders">
              <button type="button" className="quiet" onClick={() => set({ lines: [...draft.lines, { description: "", quantity: null, unit: "", unit_price: null, tax_rate: 10, amount: null }] })}>Add line</button>
              {draft.taxes.length < 2 && (
                <button type="button" className="quiet" onClick={() => set({ taxes: [...draft.taxes, { rate: draft.taxes[0]?.rate === 10 ? 8 : 10, taxable: null, tax: null }] })}>Add tax row</button>
              )}
            </p>
          )}

          <div className="totals">
            <Amount label="Subtotal" ja="小計" value={draft.subtotal} marked={!!flag("subtotal")} onChange={(v) => set({ subtotal: v })} />
            {draft.taxes.map((tax, i) => (
              <Amount key={i} label={`Tax ${tax.rate ?? "?"}%${tax.taxable === null ? "" : ` on ${yen(tax.taxable)}`}`} ja="消費税" value={tax.tax} marked={!!flag("taxes")}
                onChange={(v) => set({ taxes: draft.taxes.map((t, j) => (j === i ? { ...t, tax: v } : t)) })} />
            ))}
            <Amount label="Total" ja="合計" value={draft.total} marked={!!flag("total")} strong onChange={(v) => set({ total: v })} />
          </div>
        </fieldset>

        <details>
          <summary>History</summary>
          <ol>
            {doc.events.map((e) => (
              <li key={e.id}><time>{new Date(e.at).toLocaleString()}</time> <b>{e.action}</b> by {e.actor}{e.detail && <span>{e.detail}</span>}</li>
            ))}
          </ol>
        </details>

        {open && (
          <div className="actions">
            {error && <p className="bad" role="alert">{error}</p>}
            {rejecting === null ? (
              <>
                <p>{hint}</p>
                <button className="plain" disabled={busy} onClick={() => setRejecting(blocks.some((f) => f.code === "DUPLICATE") ? "Duplicate" : "")}>Reject</button>
                {changed ? (
                  <button className="main" disabled={busy} onClick={() => act(() => api.correct(id, draft))}>Check changes</button>
                ) : (
                  <>
                    <button className="plain" disabled={busy} onClick={() => act(() => api.recheck(id))}>Check again</button>
                    <button className="main" disabled={busy || blocks.length > 0 || unticked > 0} onClick={() => act(() => api.approve(id, confirmed))}>Register in accounting</button>
                  </>
                )}
              </>
            ) : (
              <>
                <input autoFocus aria-label="Reason for rejecting" placeholder="Why is it rejected?" value={rejecting} onChange={(e) => setRejecting(e.target.value)} />
                <button className="plain" onClick={() => setRejecting(null)}>Cancel</button>
                <button className="danger" disabled={busy || !rejecting.trim()} onClick={() => act(() => api.reject(id, rejecting))}>Reject invoice</button>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function Field(props: { label: string; ja: string; finding?: Finding; wide?: boolean; children: ReactNode }) {
  return (
    <label className={`field${props.wide ? " wide" : ""}${props.finding ? " marked" : ""}`}>
      <span>{props.label} <i lang="ja">{props.ja}</i></span>
      {props.children}
    </label>
  );
}

function Text(props: { label: string; ja: string; value: string; finding?: Finding; wide?: boolean; type?: string; onChange: (value: string) => void }) {
  return (
    <Field label={props.label} ja={props.ja} finding={props.finding} wide={props.wide}>
      <input type={props.type ?? "text"} value={props.value} onChange={(e) => props.onChange(e.target.value)} />
    </Field>
  );
}

function Amount(props: { label: string; ja: string; value: number | null; marked: boolean; strong?: boolean; onChange: (value: number | null) => void }) {
  return (
    <label className={`${props.strong ? "strong" : ""}${props.marked ? " marked" : ""}`}>
      <span>{props.label} <i lang="ja">{props.ja}</i></span>
      <Num label={props.label} value={props.value} onChange={props.onChange} />
    </label>
  );
}

/** Shows 1,250 but edits plain digits, and keeps half-typed text such as "-" until it is a number. */
function Num(props: { label: string; value: number | null; onChange: (value: number | null) => void }) {
  const [typing, setTyping] = useState<string | null>(null);
  return (
    <input className="n" inputMode="decimal" aria-label={props.label}
      value={typing ?? props.value?.toLocaleString("en-US") ?? ""}
      onFocus={() => setTyping(props.value?.toString() ?? "")}
      onBlur={() => setTyping(null)}
      onChange={(e) => {
        const text = e.target.value;
        setTyping(text);
        const value = Number(text.replace(/[,\s¥]/g, ""));
        props.onChange(text.trim() === "" || Number.isNaN(value) ? null : value);
      }} />
  );
}
