import { useCallback, useEffect, useRef, useState } from "react";
import { api, yen, type Row, type Status, type System } from "./api";
import { Review } from "./Review";

const STAMPS: Record<Status, [string, string]> = {
  review: ["保留", "On hold"],
  registered: ["済", "Registered"],
  rejected: ["却下", "Rejected"],
  reading: ["読取", "Reading"],
  queued: ["待", "Waiting"],
};

export function Stamp({ status, large }: { status: Status; large?: boolean }) {
  const [kanji, label] = STAMPS[status];
  return (
    <span className={`stamp ${status}${large ? " large" : ""}`} title={label} aria-label={label}>
      {kanji}
    </span>
  );
}

export function App() {
  const [rows, setRows] = useState<Row[]>([]);
  const [system, setSystem] = useState<System | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [notice, setNotice] = useState("");
  const picker = useRef<HTMLInputElement>(null);

  const refresh = useCallback(async () => {
    try {
      const [list, status] = await Promise.all([api.list(), api.system()]);
      setRows(list);
      setSystem(status);
      setNotice((n) => (n.startsWith("The intake server") ? "" : n));
    } catch (error) {
      setNotice((error as Error).message);
    }
  }, []);

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 2500);
    return () => clearInterval(timer);
  }, [refresh]);

  const held = rows.filter((r) => r.status === "review");
  const working = rows.filter((r) => r.status === "reading" || r.status === "queued");
  const done = rows.filter((r) => r.status === "registered" || r.status === "rejected");
  // Open the first held invoice; once the person has chosen one, leave their choice alone
  const current = selected ?? held[0]?.id ?? null;
  const currentStatus = rows.find((r) => r.id === current)?.status;

  async function upload(files: FileList | null) {
    setNotice("");
    for (const file of Array.from(files ?? [])) {
      try {
        const result = await api.upload(file);
        if (!result.new) setNotice(`${file.name} was already received as document #${result.id}.`);
        setSelected(result.id);
      } catch (error) {
        setNotice(`${file.name}: ${(error as Error).message}`);
      }
    }
    refresh();
  }

  return (
    <div
      className="app"
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        upload(e.dataTransfer.files);
      }}
    >
      <aside>
        <header>
          <h1>Invoice intake</h1>
          <button onClick={() => picker.current?.click()}>Add invoices</button>
          <input ref={picker} type="file" hidden multiple accept=".pdf,image/jpeg,image/png"
            onChange={(e) => { upload(e.target.files); e.target.value = ""; }} />
        </header>
        <nav aria-label="Invoices">
          <List title="Needs a decision" rows={held} current={current} onPick={setSelected}
            empty={working.length ? "Nothing yet." : "Nothing is waiting for you."} />
          {working.length > 0 && <List title="Being read" rows={working} current={current} onPick={setSelected} />}
          <List title="Finished" rows={done} current={current} onPick={setSelected} empty="Nothing yet." />
        </nav>
        {system && (
          <footer>
            <p>Reader: {system.reader}</p>
            <p>{system.auto_register ? "Invoices with no findings register automatically." : "A person approves every invoice."}</p>
            <p className={system.accounting_up ? "" : "bad"}>
              {system.accounting_up ? "Accounting system connected." : "Accounting system not responding."}
            </p>
          </footer>
        )}
      </aside>
      <main>
        {notice && <p className="notice" role="status">{notice}<button onClick={() => setNotice("")}>Close</button></p>}
        {system && system.missing_in_accounting.length > 0 && (
          <p className="notice bad" role="alert">
            The accounting system no longer matches our records for document{" "}
            {system.missing_in_accounting.map((id) => `#${id}`).join(", ")}. Check there before paying or registering again.
          </p>
        )}
        {current === null ? (
          <p className="nothing">
            {working.length ? "Reading the invoices. Anything that needs a decision opens here." : "Pick an invoice on the left, or drop a PDF or scan anywhere on this page."}
          </p>
        ) : (
          <Review key={`${current}-${currentStatus}`} id={current} partners={system?.partners ?? []}
            onChanged={() => { setSelected(current); refresh(); }} />
        )}
      </main>
    </div>
  );
}

function List(props: { title: string; rows: Row[]; current: number | null; onPick: (id: number) => void; empty?: string }) {
  return (
    <section>
      <h2>{props.title} <b>{props.rows.length}</b></h2>
      {props.rows.length === 0 && <p className="empty">{props.empty}</p>}
      <ul>
        {props.rows.map((row) => (
          <li key={row.id}>
            <button className="row" aria-current={row.id === props.current} onClick={() => props.onPick(row.id)}>
              <Stamp status={row.status} />
              <span className="who">{row.supplier_name || row.filename}</span>
              <span className="sum">{yen(row.total)}</span>
              <span className="why">
                {row.status === "review" ? reason(row) : row.invoice_number || row.filename}
              </span>
              <span className="how">{row.status === "registered" && (row.route === "auto" ? "automatic" : "by a person")}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

const REASONS: Record<string, string> = {
  DUPLICATE: "Duplicate", POSSIBLE_DUPLICATE: "Possible duplicate", PARTNER_NOT_FOUND: "Supplier not in master",
  PARTNER_UNSURE: "Supplier unclear", TOTAL: "Total is wrong", SUBTOTAL: "Lines do not add up", TAX: "Tax does not match",
  TAX_RATE: "Tax rate unclear", HANDWRITING: "Handwriting", NOT_CONFIRMED: "Readers disagree", MISSING: "Field missing",
  LINE_MATH: "Line does not multiply", LINE_INCOMPLETE: "Quantity missing", DATE: "Date looks wrong",
  BANK_CHANGED: "Bank account changed", ADDRESSEE: "Not addressed to us", READ_FAILED: "Could not be read",
  UNREACHABLE: "Accounting offline",
};

function reason(row: Row) {
  const names = [...new Set(row.findings.map((f) => REASONS[f.code] ?? "Refused by accounting"))];
  if (names.length === 0) return "Ready to register";
  return names.length > 2 ? `${names[0]} and ${names.length - 1} more` : names.join(", ");
}
