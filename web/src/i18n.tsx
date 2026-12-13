import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

export type Lang = "ja" | "en";

const en = {
  brand: "Invoice intake",
  language: "Language",
  accountingUp: "Accounting connected",
  accountingDown: "Accounting not responding",

  heroHeld: (n: number) => (n === 1 ? "1 invoice needs your decision" : `${n} invoices need your decision`),
  heroClear: "Nothing is waiting for you",
  heroReading: (n: number) => (n === 1 ? "Reading 1 invoice" : `Reading ${n} invoices`),
  heroEmpty: "Add your first invoice",
  summary: (n: number, sum: string) => `${n} registered in accounting, ${sum} in total`,
  readProgress: (done: number, all: number) => `${done} of ${all} read`,
  policyAuto: "Invoices that pass every check are registered automatically.",
  policyManual: "A person approves every invoice before it is registered.",

  dropTitle: "Drop invoices here",
  dropHint: "PDF, JPG or PNG, up to 20 MB each. Several at once is fine.",
  choose: "Choose files",
  uploads: "Added now",
  uploading: "Uploading",
  already: "Already received before",
  open: "Open",

  needsDecision: "Needs a decision",
  needsNote: "Each of these has something a person should look at first.",
  allInvoices: "All invoices",
  search: "Search supplier or number",
  noMatch: "No invoice matches.",
  filters: { all: "All", review: "Needs a decision", registered: "Registered", rejected: "Rejected" },
  columns: { supplier: "Supplier", number: "Invoice number", issued: "Issued", due: "Due", total: "Total", status: "Status" },
  status: { queued: "Waiting", reading: "Reading", read: "Checking", review: "On hold", registered: "Registered", rejected: "Rejected" },
  automatic: "Automatic",
  byPerson: "By a person",
  unknownSupplier: "Supplier not read",
  mismatch: (ids: string) => `Accounting no longer holds the same record for document ${ids}. Find out why before paying.`,
  sendAgain: "Send them again",

  back: "All invoices",
  position: (i: number, n: number) => `${i} of ${n} on hold`,
  previous: "Previous",
  next: "Next",
  zoomIn: "Enlarge",
  zoomOut: "Fit to width",
  page: (i: number, n: number) => `Page ${i} of ${n}`,
  noPage: "This file has no page to show.",
  beingRead: "This invoice is being read. It opens here as soon as it is ready.",
  opening: "Opening",

  mustFix: "Fix before registering",
  mustLook: "Look and confirm",
  allClear: "All checks pass. You can register it.",
  registeredAs: (id: string, auto: boolean) => `Registered ${auto ? "automatically" : "by a person"} as ${id}. The record was read back and matches.`,
  rejectedNote: "Rejected. It was not sent to accounting.",
  nextHeld: "Open the next one",
  noneLeft: "That was the last one.",

  sections: { supplier: "Supplier", invoice: "Invoice", lines: "Lines", amounts: "Amounts", history: "History" },
  fields: {
    partner_code: "Supplier in accounting", supplier_name: "Name on the invoice", registration_no: "Registration number",
    invoice_number: "Invoice number", addressee: "Addressed to", issue_date: "Issue date", due_date: "Due date",
    bank_details: "Bank account", handwriting: "Handwriting, as the AI read it", description: "Description",
    quantity: "Qty", unit: "Unit", unit_price: "Unit price", tax_rate: "Tax", amount: "Amount", subtotal: "Subtotal",
    total: "Total", taxes: "Tax", lines: "Line", taxable: "Taxable", rate: "Rate", tax: "Tax",
  } as Record<string, string>,
  notInList: "Not in the supplier list",
  taxOn: (rate: string, base: string) => `Tax ${rate}%${base ? ` on ${base}` : ""}`,
  addLine: "Add line",
  addTax: "Add tax row",
  removeLine: (n: number) => `Remove line ${n}`,

  hintChanged: "You changed something. Check it before registering.",
  hintBlocked: "Fix the red points, or reject the invoice.",
  hintTick: (n: number) => (n === 1 ? "Tick the point above once you have looked." : `Tick all ${n} points above once you have looked.`),
  reject: "Reject",
  recheck: "Check again",
  checkChanges: "Check changes",
  register: "Register in accounting",
  rejectAsk: "Why is it rejected?",
  duplicate: "Duplicate",
  cancel: "Cancel",
  rejectConfirm: "Reject invoice",
  close: "Close",

  actors: { system: "System", AI: "AI", reviewer: "Reviewer", accounting: "Accounting" } as Record<string, string>,
  actions: {
    received: "Received", same_file: "Same file received again", read: "Read", read_failed: "Could not be read",
    corrected: "Corrected", rechecked: "Checked again", confirmed: "Confirmed", registered: "Registered",
    refused: "Refused by accounting", rejected: "Rejected", sent_again: "Sent to accounting again",
  } as Record<string, string>,
  reasons: {
    DUPLICATE: "Duplicate", POSSIBLE_DUPLICATE: "Possible duplicate", PARTNER_NOT_FOUND: "Unknown supplier",
    PARTNER_UNSURE: "Supplier unclear", TOTAL: "Wrong total", SUBTOTAL: "Lines do not add up", TAX: "Tax does not match",
    TAX_RATE: "Tax rate unclear", HANDWRITING: "Handwriting", NOT_CONFIRMED: "Reading not confirmed", MISSING: "Missing detail",
    LINE_MATH: "Line does not multiply", LINE_INCOMPLETE: "Missing quantity", DATE: "Unusual date",
    BANK_CHANGED: "Bank account changed", ADDRESSEE: "Not addressed to us", READ_FAILED: "Not readable",
    UNREACHABLE: "Accounting offline", other: "Refused by accounting", none: "Ready to register",
  } as Record<string, string>,
};

const ja: typeof en = {
  brand: "請求書受付",
  language: "言語",
  accountingUp: "会計システム接続中",
  accountingDown: "会計システム応答なし",

  heroHeld: (n) => `確認が必要な請求書が${n}件あります`,
  heroClear: "確認待ちの請求書はありません",
  heroReading: (n) => `${n}件の請求書を読み取り中`,
  heroEmpty: "最初の請求書を追加してください",
  summary: (n, sum) => `会計システムに${n}件登録済み、合計${sum}`,
  readProgress: (done, all) => `${all}件中${done}件を読み取り済み`,
  policyAuto: "すべてのチェックに合格した請求書は自動で登録されます。",
  policyManual: "すべての請求書は、担当者の承認後に登録されます。",

  dropTitle: "ここに請求書をドロップ",
  dropHint: "PDF・JPG・PNG、1ファイル20MBまで。複数まとめて追加できます。",
  choose: "ファイルを選択",
  uploads: "追加した請求書",
  uploading: "アップロード中",
  already: "受付済みのファイルです",
  open: "開く",

  needsDecision: "確認が必要",
  needsNote: "登録する前に、担当者の確認が必要な請求書です。",
  allInvoices: "請求書一覧",
  search: "取引先・番号で検索",
  noMatch: "該当する請求書はありません。",
  filters: { all: "すべて", review: "確認が必要", registered: "登録済み", rejected: "却下" },
  columns: { supplier: "取引先", number: "請求書番号", issued: "発行日", due: "支払期日", total: "合計", status: "状態" },
  status: { queued: "待機中", reading: "読み取り中", read: "チェック中", review: "保留", registered: "登録済み", rejected: "却下" },
  automatic: "自動",
  byPerson: "担当者",
  unknownSupplier: "取引先を読み取れません",
  mismatch: (ids) => `書類 ${ids} の登録内容が会計システムと一致しません。支払いの前に原因を確認してください。`,
  sendAgain: "もう一度送信",

  back: "請求書一覧",
  position: (i, n) => `保留 ${n}件中 ${i}件目`,
  previous: "前へ",
  next: "次へ",
  zoomIn: "拡大",
  zoomOut: "幅に合わせる",
  page: (i, n) => `${i} / ${n} ページ`,
  noPage: "表示できるページがありません。",
  beingRead: "読み取り中です。完了するとここに表示されます。",
  opening: "読み込み中",

  mustFix: "登録前に解決が必要",
  mustLook: "内容を見て確認",
  allClear: "すべてのチェックに合格しました。登録できます。",
  registeredAs: (id, auto) => `${auto ? "自動で" : "担当者が"}登録しました（${id}）。登録内容が一致することを確認済みです。`,
  rejectedNote: "却下しました。会計システムには送信していません。",
  nextHeld: "次の請求書を開く",
  noneLeft: "これが最後の1件でした。",

  sections: { supplier: "取引先", invoice: "請求内容", lines: "明細", amounts: "金額", history: "履歴" },
  fields: {
    partner_code: "会計システムの取引先", supplier_name: "請求書の記載名", registration_no: "登録番号",
    invoice_number: "請求書番号", addressee: "宛先", issue_date: "発行日", due_date: "お支払期日",
    bank_details: "お振込先", handwriting: "手書き（AIの読み取り）", description: "品名・摘要",
    quantity: "数量", unit: "単位", unit_price: "単価", tax_rate: "税率", amount: "金額", subtotal: "小計",
    total: "合計", taxes: "消費税", lines: "明細", taxable: "対象額", rate: "税率", tax: "税額",
  },
  notInList: "取引先マスタに未登録",
  taxOn: (rate, base) => `消費税 ${rate}%${base ? `（対象 ${base}）` : ""}`,
  addLine: "明細を追加",
  addTax: "消費税の行を追加",
  removeLine: (n) => `明細${n}行目を削除`,

  hintChanged: "変更があります。登録する前にチェックしてください。",
  hintBlocked: "赤い項目を修正するか、却下してください。",
  hintTick: (n) => (n === 1 ? "内容を確認したら、上の項目にチェックを入れてください。" : `内容を確認したら、上の${n}項目すべてにチェックを入れてください。`),
  reject: "却下",
  recheck: "再チェック",
  checkChanges: "変更をチェック",
  register: "会計システムに登録",
  rejectAsk: "却下の理由",
  duplicate: "重複",
  cancel: "キャンセル",
  rejectConfirm: "却下する",
  close: "閉じる",

  actors: { system: "システム", AI: "AI", reviewer: "担当者", accounting: "会計システム" },
  actions: {
    received: "受付", same_file: "同じファイルを再受付", read: "読み取り", read_failed: "読み取り失敗",
    corrected: "修正", rechecked: "再チェック", confirmed: "確認", registered: "登録",
    refused: "会計システムが拒否", rejected: "却下", sent_again: "会計システムに再送信",
  },
  reasons: {
    DUPLICATE: "重複", POSSIBLE_DUPLICATE: "重複の可能性", PARTNER_NOT_FOUND: "未登録の取引先",
    PARTNER_UNSURE: "取引先が不明確", TOTAL: "合計の誤り", SUBTOTAL: "明細と小計の不一致", TAX: "消費税の不一致",
    TAX_RATE: "税率が不明", HANDWRITING: "手書きあり", NOT_CONFIRMED: "読み取り要確認", MISSING: "項目の不足",
    LINE_MATH: "明細の計算不一致", LINE_INCOMPLETE: "数量の不足", DATE: "日付の確認",
    BANK_CHANGED: "振込先の変更", ADDRESSEE: "宛先が異なる", READ_FAILED: "読み取り不可",
    UNREACHABLE: "会計システム停止中", other: "会計システムが拒否", none: "登録できます",
  },
};

type Value = { lang: Lang; setLang: (lang: Lang) => void; t: typeof en };
const Context = createContext<Value>(null!);
export const useI18n = () => useContext(Context);

function initial(): Lang {
  try {
    const saved = localStorage.getItem("language");
    if (saved === "ja" || saved === "en") return saved;
  } catch { /* storage can be blocked; the browser language is good enough */ }
  return navigator.language.startsWith("ja") ? "ja" : "en";
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLang] = useState<Lang>(initial);
  const t = lang === "ja" ? ja : en;
  useEffect(() => {
    document.documentElement.lang = lang;
    document.title = t.brand;
    try { localStorage.setItem("language", lang); } catch { /* see above */ }
  }, [lang, t]);
  return <Context.Provider value={{ lang, setLang, t }}>{children}</Context.Provider>;
}

export const yen = (value: number | null) => (value === null ? "" : `${value < 0 ? "-" : ""}¥${Math.abs(value).toLocaleString("en-US")}`);

export function day(iso: string | null, lang: Lang) {
  if (!iso || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return iso ?? "";
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString(lang === "ja" ? "ja-JP" : "en-GB", { year: "numeric", month: lang === "ja" ? "numeric" : "short", day: "numeric" });
}
