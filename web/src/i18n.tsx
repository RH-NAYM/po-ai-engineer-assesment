import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

export type Lang = "ja" | "en";

const en = {
  brand: "Invoice intake",
  language: "Language",
  accountingUp: "Accounting connected",
  accountingDown: "Accounting not responding",

  heroHeld: (n: number) => (n === 1 ? "1 invoice needs your decision" : `${n} invoices need your decision`),
  heroClear: "Nothing is waiting for you",
  heroReading: (n: number) => (n === 1 ? "Running 1 invoice" : `Running ${n} invoices`),
  heroWaiting: (n: number) => (n === 1 ? "1 invoice is ready to run" : `${n} invoices are ready to run`),
  heroHelp: (n: number) => `Press the play button beside an invoice. Up to ${n} can run at the same time.`,
  heroEmpty: "Add your first invoice",
  summary: (n: number, sum: string) => `${n} registered in accounting, ${sum} in total`,

  dropTitle: "Drop to add these invoices",
  dropHint: "or drop PDF, photo, scan or Excel files anywhere",
  choose: "Add invoices",
  uploads: "Just added",
  run: "Run",
  runAgain: "Run again",
  seconds: (n: number) => (n < 60 ? `${n} s` : `${Math.floor(n / 60)} min ${n % 60} s`),
  loseChanges: "Running this invoice again replaces what you typed in. Continue?",
  sameResult: "Run again, same result",
  otherResult: "Run again, read differently",
  rerunFailed: "Run again, could not be read",
  notRunYet: "Look at the file, then run it. The result appears here.",
  more: (n: number) => `Show ${n} more`,
  uploading: "Uploading",
  already: (date: string) => `Already added on ${date}, so it was not added twice.`,
  clearUploads: "Clear",
  open: "Open",
  dueOn: (date: string) => `Due ${date}`,

  needsDecision: "Needs a decision",
  allInvoices: "All invoices",
  search: "Search supplier or number",
  noMatch: "No invoice matches.",
  filters: { all: "All", waiting: "Not run", review: "Needs a decision", registered: "Registered", rejected: "Rejected" },
  columns: { supplier: "Supplier", number: "Invoice number", issued: "Issued", due: "Due", total: "Total", status: "Status", time: "Time", run: "Run" },
  status: { waiting: "Not run yet", queued: "Starting", reading: "Running", read: "Checking", review: "On hold", registered: "Registered", rejected: "Rejected" },
  automatic: "Automatic",
  byPerson: "By a person",
  unknownSupplier: "Supplier not read",
  mismatch: (ids: string) => `Accounting no longer holds the same record for document ${ids}. Find out why before paying.`,
  sendAgain: "Send them again",

  back: "All invoices",
  position: (i: number, n: number) => `${i} of ${n} on hold`,
  previous: "Previous",
  next: "Next",
  zoom: "Zoom",
  zoomIn: "Zoom in",
  zoomOut: "Zoom out",
  zoomFit: "Fit to width",
  zoomHint: "Ctrl + mouse wheel zooms. Drag to move the page.",
  lastRun: "Last run",
  readBy: "Read by",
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
    run: "Run", run_again: "Run again", same_again: "Read again with the same result. The registration was not touched",
    differs: "Read differently this time. The registration was not touched",
    received: "Received", same_file: "Same file received again", read: "Read", split: "Separated: the file holds several invoices", read_failed: "Could not be read",
    corrected: "Corrected", rechecked: "Checked again", confirmed: "Confirmed", registered: "Registered",
    refused: "Refused by accounting", rejected: "Rejected", sent_again: "Sent to accounting again",
  } as Record<string, string>,
  reasons: {
    DUPLICATE: "Duplicate", POSSIBLE_DUPLICATE: "Possible duplicate", PARTNER_NOT_FOUND: "Unknown supplier",
    PARTNER_UNSURE: "Supplier unclear", TOTAL: "Wrong total", SUBTOTAL: "Lines do not add up", TAX: "Tax does not match",
    TAX_RATE: "Tax rate unclear", HANDWRITING: "Handwriting", NOT_CONFIRMED: "Reading not confirmed", MISSING: "Missing detail",
    LINE_MATH: "Line does not multiply", LINE_INCOMPLETE: "Missing quantity", ROW_MIXED: "Rows mixed up", DATE: "Unusual date",
    BANK_CHANGED: "Bank account changed", ADDRESSEE: "Not addressed to us", READ_FAILED: "Not readable",
    DUE_FROM_TERMS: "Due date from terms", TAX_INCLUDED: "Prices include tax", CURRENCY: "Not in yen",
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
  heroReading: (n) => `${n}件の請求書を処理中`,
  heroWaiting: (n) => `未処理の請求書が${n}件あります`,
  heroHelp: (n) => `請求書の横の再生ボタンを押すと処理を開始します。同時に処理できるのは${n}件までです。`,
  heroEmpty: "最初の請求書を追加してください",
  summary: (n, sum) => `会計システムに${n}件登録済み、合計${sum}`,

  dropTitle: "ドロップして請求書を追加",
  dropHint: "PDF・写真・スキャン・Excelをこの画面にドロップしても追加できます",
  choose: "請求書を追加",
  uploads: "追加した請求書",
  run: "処理を開始",
  runAgain: "もう一度処理",
  seconds: (n) => (n < 60 ? `${n}秒` : `${Math.floor(n / 60)}分${n % 60}秒`),
  loseChanges: "もう一度処理すると、入力した内容は置き換えられます。続けますか？",
  sameResult: "再処理：結果は同じ",
  otherResult: "再処理：読み取り結果が異なる",
  rerunFailed: "再処理：読み取り不可",
  notRunYet: "ファイルを確認してから処理を開始してください。結果はここに表示されます。",
  more: (n) => `さらに${n}件を表示`,
  uploading: "アップロード中",
  already: (date) => `${date}に追加済みのため、重複して追加していません。`,
  clearUploads: "表示を消す",
  open: "開く",
  dueOn: (date) => `支払期日 ${date}`,

  needsDecision: "確認が必要",
  allInvoices: "請求書一覧",
  search: "取引先・番号で検索",
  noMatch: "該当する請求書はありません。",
  filters: { all: "すべて", waiting: "未処理", review: "確認が必要", registered: "登録済み", rejected: "却下" },
  columns: { supplier: "取引先", number: "請求書番号", issued: "発行日", due: "支払期日", total: "合計", status: "状態", time: "処理時間", run: "処理" },
  status: { waiting: "未処理", queued: "開始中", reading: "処理中", read: "チェック中", review: "保留", registered: "登録済み", rejected: "却下" },
  automatic: "自動",
  byPerson: "担当者",
  unknownSupplier: "取引先を読み取れません",
  mismatch: (ids) => `書類 ${ids} の登録内容が会計システムと一致しません。支払いの前に原因を確認してください。`,
  sendAgain: "もう一度送信",

  back: "請求書一覧",
  position: (i, n) => `保留 ${n}件中 ${i}件目`,
  previous: "前へ",
  next: "次へ",
  zoom: "表示倍率",
  zoomIn: "拡大",
  zoomOut: "縮小",
  zoomFit: "幅に合わせる",
  zoomHint: "Ctrlキーを押しながらホイールで拡大・縮小。ドラッグで移動できます。",
  lastRun: "前回の処理",
  readBy: "読み取り",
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
    run: "処理を開始", run_again: "もう一度処理", same_again: "再読み取りの結果は同じ。登録内容は変更していません",
    differs: "再読み取りの結果が異なる。登録内容は変更していません",
    received: "受付", same_file: "同じファイルを再受付", read: "読み取り", split: "1つのファイルに複数の請求書があるため分割", read_failed: "読み取り失敗",
    corrected: "修正", rechecked: "再チェック", confirmed: "確認", registered: "登録",
    refused: "会計システムが拒否", rejected: "却下", sent_again: "会計システムに再送信",
  },
  reasons: {
    DUPLICATE: "重複", POSSIBLE_DUPLICATE: "重複の可能性", PARTNER_NOT_FOUND: "未登録の取引先",
    PARTNER_UNSURE: "取引先が不明確", TOTAL: "合計の誤り", SUBTOTAL: "明細と小計の不一致", TAX: "消費税の不一致",
    TAX_RATE: "税率が不明", HANDWRITING: "手書きあり", NOT_CONFIRMED: "読み取り要確認", MISSING: "項目の不足",
    LINE_MATH: "明細の計算不一致", LINE_INCOMPLETE: "数量の不足", ROW_MIXED: "行の取り違え", DATE: "日付の確認",
    BANK_CHANGED: "振込先の変更", ADDRESSEE: "宛先が異なる", READ_FAILED: "読み取り不可",
    DUE_FROM_TERMS: "支払条件から期日を計算", TAX_INCLUDED: "税込価格", CURRENCY: "円建てではない",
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
