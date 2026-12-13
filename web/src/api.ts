export type Status = "waiting" | "queued" | "reading" | "read" | "review" | "registered" | "rejected";
export type Finding = { code: string; level: "block" | "review"; field: string; message: string; message_ja: string };
export type Line = {
  description: string;
  quantity: number | null;
  unit: string;
  unit_price: number | null;
  tax_rate: number | null;
  amount: number | null;
};
export type Tax = { rate: number | null; taxable: number | null; tax: number | null };
export type Invoice = {
  supplier_name: string;
  registration_no: string;
  partner_code: string | null;
  addressee: string;
  invoice_number: string;
  issue_date: string | null;
  due_date: string | null;
  lines: Line[];
  subtotal: number | null;
  taxes: Tax[];
  total: number | null;
  bank_details: string;
  handwriting: string[];
};
export type Row = {
  id: number;
  filename: string;
  status: Status;
  route: string;
  accounting_id: string;
  findings: Finding[];
  supplier_name: string;
  invoice_number: string;
  issue_date: string | null;
  due_date: string | null;
  total: number | null;
  pages: number;
  created: string;
  started: string;
  /** Seconds from start to result */
  took: number | null;
  /** What running a registered invoice again found */
  rerun: { same: boolean; failed: boolean } | null;
  edited: boolean;
};
export type Doc = {
  id: number;
  filename: string;
  status: Status;
  pages: number;
  reader: string;
  seconds: number;
  route: string;
  accounting_id: string;
  invoice: Invoice | null;
  original: Invoice | null;
  findings: Finding[];
  events: { id: number; at: string; actor: string; action: string; detail: string }[];
};
export type System = {
  reader: string;
  auto_register: boolean;
  max_running: number;
  accounting_up: boolean;
  missing_in_accounting: number[];
  partners: { code: string; name: string }[];
};

/** An error the person sees, in both languages, so it follows the language switch. */
export class AppError extends Error {
  constructor(public en: string, public ja: string) {
    super(en);
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, init);
  } catch {
    throw new AppError("The intake server is not responding. Check that it is still running.", "サーバーから応答がありません。起動しているか確認してください。");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body?.detail;
    if (detail?.en) throw new AppError(detail.en, detail.ja);
    throw new AppError(`The server answered with error ${response.status}.`, `サーバーエラーが発生しました（${response.status}）。`);
  }
  return body as T;
}

const send = (method: string, body: unknown = {}) => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  list: () => call<Row[]>("/invoices"),
  system: () => call<System>("/status"),
  get: (id: number) => call<Doc>(`/invoices/${id}`),
  correct: (id: number, invoice: Invoice) => call<Doc>(`/invoices/${id}`, send("PUT", invoice)),
  run: (id: number) => call<Doc>(`/invoices/${id}/run`, send("POST")),
  recheck: (id: number) => call<Doc>(`/invoices/${id}/recheck`, send("POST")),
  approve: (id: number, confirmed: string[]) => call<Doc>(`/invoices/${id}/approve`, send("POST", { confirmed })),
  reject: (id: number, reason: string) => call<Doc>(`/invoices/${id}/reject`, send("POST", { reason })),
  sendAgain: () => call<System>("/send-again", send("POST")),
  upload: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return call<{ id: number; new: boolean }>("/upload", { method: "POST", body: form });
  },
};

