import { Maximize, Minus, Plus } from "lucide-react";
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type PointerEvent } from "react";
import { type Doc } from "./api";
import { useI18n } from "./i18n";

const MIN = 0.5, MAX = 5, STEP = 1.25;

/** The pages of the file: buttons, Ctrl + wheel, double click or the + - 0 keys zoom; dragging moves the page. */
export function Viewer({ doc, version }: { doc: Doc; version: string }) {
  const { t } = useI18n();
  const box = useRef<HTMLDivElement>(null);
  const [zoom, setZoom] = useState(1);
  // The spot that must stay where it is while the pages change size: its place in the window and in the pages
  const keep = useRef<{ x: number; y: number; left: number; top: number; from: number } | null>(null);
  const drag = useRef<{ x: number; y: number; left: number; top: number } | null>(null);
  const [dragging, setDragging] = useState(false);

  const change = useCallback((to: (zoom: number) => number, at?: { clientX: number; clientY: number }) => {
    const el = box.current;
    if (!el) return;
    const area = el.getBoundingClientRect();
    const x = at ? at.clientX - area.left : el.clientWidth / 2;
    const y = at ? at.clientY - area.top : el.clientHeight / 2;
    setZoom((from) => {
      const next = Math.min(MAX, Math.max(MIN, to(from)));
      if (next !== from) keep.current = { x, y, left: el.scrollLeft, top: el.scrollTop, from };
      return next;
    });
  }, []);

  useLayoutEffect(() => {
    const el = box.current, spot = keep.current;
    if (!el || !spot) return;
    keep.current = null;
    el.scrollLeft = (spot.left + spot.x) * (zoom / spot.from) - spot.x;
    el.scrollTop = (spot.top + spot.y) * (zoom / spot.from) - spot.y;
  }, [zoom]);

  // React listens to the wheel passively, so the browser would zoom the whole page as well
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const wheel = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      change((z) => z * Math.exp(-Math.max(-60, Math.min(60, e.deltaY)) / 300), e);
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => el.removeEventListener("wheel", wheel);
  }, [change]);

  function down(e: PointerEvent<HTMLDivElement>) {
    const el = e.currentTarget;
    if (e.pointerType !== "mouse" || e.button !== 0) return; // a finger already scrolls
    if (e.clientX - el.getBoundingClientRect().left > el.clientWidth || e.clientY - el.getBoundingClientRect().top > el.clientHeight) return; // scrollbar
    drag.current = { x: e.clientX, y: e.clientY, left: el.scrollLeft, top: el.scrollTop };
    el.setPointerCapture(e.pointerId);
    setDragging(true);
  }
  function move(e: PointerEvent<HTMLDivElement>) {
    if (!drag.current) return;
    e.currentTarget.scrollLeft = drag.current.left - (e.clientX - drag.current.x);
    e.currentTarget.scrollTop = drag.current.top - (e.clientY - drag.current.y);
  }
  const up = () => { drag.current = null; setDragging(false); };

  return (
    <section className="viewer">
      <div className="viewtools">
        <span>{doc.filename}</span>
        {doc.pages > 0 && (
          <div className="zoom" role="group" aria-label={t.zoom} title={t.zoomHint}>
            <button className="icon" aria-label={t.zoomOut} disabled={zoom <= MIN} onClick={() => change((z) => z / STEP)}><Minus size={17} /></button>
            <output>{Math.round(zoom * 100)}%</output>
            <button className="icon" aria-label={t.zoomIn} disabled={zoom >= MAX} onClick={() => change((z) => z * STEP)}><Plus size={17} /></button>
            <button className="icon" aria-label={t.zoomFit} title={t.zoomFit} disabled={zoom === 1} onClick={() => change(() => 1)}><Maximize size={16} /></button>
          </div>
        )}
      </div>
      <div ref={box} className={`pages${dragging ? " dragging" : ""}`} tabIndex={0} aria-label={doc.filename}
        onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up}
        onDoubleClick={(e) => change((z) => (z < 2 ? 2 : 1), e)}
        onKeyDown={(e) => {
          if (e.ctrlKey || e.metaKey) return;
          if (e.key === "+" || e.key === "=") change((z) => z * STEP);
          else if (e.key === "-") change((z) => z / STEP);
          else if (e.key === "0") change(() => 1);
        }}>
        <div style={{ width: `${zoom * 100}%` }}>
          {Array.from({ length: doc.pages }, (_, i) => (
            <img key={i} draggable={false} src={`/api/invoices/${doc.id}/pages/${i + 1}?v=${encodeURIComponent(version)}`} alt={t.page(i + 1, doc.pages)} />
          ))}
        </div>
        {doc.pages === 0 && <p className="nothing">{t.noPage}</p>}
      </div>
    </section>
  );
}
