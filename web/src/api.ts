export type Status = "queued" | "reading" | "review" | "registered" | "rejected";
export type Finding = { code: string; level: "block" | "review"; field: string; message: string };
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
  due_date: string | null;
  total: number | null;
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
  accounting_up: boolean;
  missing_in_accounting: number[];
  partners: { code: string; name: string }[];
};

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, init);
  } catch {
    throw new Error("The intake server is not responding. Check that it is still running.");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(typeof body?.detail === "string" ? body.detail : `The server answered ${response.status}.`);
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
  recheck: (id: number) => call<Doc>(`/invoices/${id}/recheck`, send("POST")),
  approve: (id: number, confirmed: string[]) => call<Doc>(`/invoices/${id}/approve`, send("POST", { confirmed })),
  reject: (id: number, reason: string) => call<Doc>(`/invoices/${id}/reject`, send("POST", { reason })),
  upload: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return call<{ id: number; new: boolean }>("/upload", { method: "POST", body: form });
  },
};

export const yen = (value: number | null) => (value === null ? "" : `¥${value.toLocaleString("en-US")}`);
