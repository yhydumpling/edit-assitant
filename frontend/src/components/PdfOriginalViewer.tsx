import React, { useEffect, useRef, useState } from "react";
import { api, IssueRow } from "@/lib/api";

interface OverlayData {
  page: number;
  width: number;
  height: number;
  highlights: {
    issue_id: number;
    status: string;
    severity: string;
    category: string;
    stage: string;
    rects: number[][];
  }[];
}

interface PageCardProps {
  bookId: number;
  pageNum: number;
  zoomPct: number;
  annotateMode: boolean;
  activeIssueId: number | null;
  overlayVersion: number;
  onSelectIssue: (issueId: number) => void;
  onBoxDrawn: (pageNum: number, pdfRect: number[]) => void;
  registerRef: (pageNum: number, el: HTMLDivElement | null) => void;
}

function PdfPageCard({
  bookId,
  pageNum,
  zoomPct,
  annotateMode,
  activeIssueId,
  overlayVersion,
  onSelectIssue,
  onBoxDrawn,
  registerRef,
}: PageCardProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const pageSurfaceRef = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(pageNum <= 3);
  const [overlay, setOverlay] = useState<OverlayData | null>(null);

  // 鼠标拖拽框选状态（百分比坐标 0~1）
  const [dragBox, setDragBox] = useState<{ x0: number; y0: number; x1: number; y1: number } | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const obs = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting) setVisible(true);
      },
      { rootMargin: "700px 0px" }
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, []);

  useEffect(() => {
    if (!visible) return;
    let alive = true;
    api.getPdfOverlay(bookId, pageNum).then((d) => {
      if (alive) setOverlay(d);
    }).catch(() => {});
    return () => { alive = false; };
  }, [visible, bookId, pageNum, overlayVersion]);

  const handleMouseDown = (e: React.MouseEvent) => {
    // 框选模式，或者浏览模式下按住 Shift 直接拖拽拉框
    if (!annotateMode && !e.shiftKey) return;
    const surface = pageSurfaceRef.current;
    if (!surface || !overlay) return;
    e.preventDefault();
    const rect = surface.getBoundingClientRect();
    const startX = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const startY = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));
    let cur = { x0: startX, y0: startY, x1: startX, y1: startY };
    setDragBox(cur);

    const onMove = (ev: MouseEvent) => {
      const nx = Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width));
      const ny = Math.max(0, Math.min(1, (ev.clientY - rect.top) / rect.height));
      cur = { x0: startX, y0: startY, x1: nx, y1: ny };
      setDragBox(cur);
    };
    const onUp = () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
      setDragBox(null);
      const x0 = Math.min(cur.x0, cur.x1);
      const x1 = Math.max(cur.x0, cur.x1);
      const y0 = Math.min(cur.y0, cur.y1);
      const y1 = Math.max(cur.y0, cur.y1);
      if ((x1 - x0) * rect.width >= 10 && (y1 - y0) * rect.height >= 8) {
        const pdfRect = [
          x0 * overlay.width,
          y0 * overlay.height,
          x1 * overlay.width,
          y1 * overlay.height,
        ];
        onBoxDrawn(pageNum, pdfRect);
      }
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  };

  const baseWidth = Math.round(720 * (zoomPct / 100));

  return (
    <div
      ref={(el) => {
        (containerRef as any).current = el;
        registerRef(pageNum, el);
      }}
      className="flex flex-col items-center gap-1.5"
    >
      <div className="text-[11px] text-muted-foreground select-none">第 {pageNum} 页</div>
      <div
        ref={pageSurfaceRef}
        onMouseDown={handleMouseDown}
        style={{
          width: `${baseWidth}px`,
          aspectRatio: overlay ? `${overlay.width} / ${overlay.height}` : "1 / 1.414",
        }}
        className={`relative bg-white shadow-sm border border-border overflow-hidden select-none ${
          annotateMode ? "cursor-crosshair" : ""
        }`}
      >
        {visible ? (
          <img
            src={api.pdfPageImgUrl(bookId, pageNum, zoomPct > 125 ? 2.0 : 1.6)}
            alt={`第 ${pageNum} 页`}
            draggable={false}
            className="w-full h-full block pointer-events-none"
          />
        ) : (
          <div className="w-full h-full flex items-center justify-center text-xs text-muted-foreground bg-muted/20">
            第 {pageNum} 页
          </div>
        )}

        {/* 原位高亮标注叠层 */}
        {overlay &&
          overlay.highlights.map((hl) => {
            if (hl.status === "rejected" && hl.issue_id !== activeIssueId) return null;
            const isSelected = hl.issue_id === activeIssueId;
            const isDone = hl.status === "accepted" || hl.status === "manual";
            const boxColor = isDone
              ? "bg-emerald-400/25 border-emerald-500/80 hover:bg-emerald-400/40"
              : hl.severity === "high"
              ? "bg-red-400/25 border-red-500/80 hover:bg-red-400/40"
              : "bg-amber-300/35 border-amber-500/80 hover:bg-amber-400/45";
            return hl.rects.map((r, rIdx) => (
              <div
                key={`${hl.issue_id}-${rIdx}`}
                onClick={(e) => {
                  e.stopPropagation();
                  onSelectIssue(hl.issue_id);
                }}
                title={`【${hl.category}】点击在左侧查看注释`}
                style={{
                  left: `${(r[0] / overlay.width) * 100}%`,
                  top: `${(r[1] / overlay.height) * 100}%`,
                  width: `${Math.max(1.2, ((r[2] - r[0]) / overlay.width) * 100)}%`,
                  height: `${Math.max(1.2, ((r[3] - r[1]) / overlay.height) * 100)}%`,
                }}
                className={`absolute cursor-pointer border-b-2 transition-all ${boxColor} ${
                  isSelected ? "ring-2 ring-primary ring-offset-1 z-10" : ""
                }`}
              />
            ));
          })}

        {/* 正在拖拽的蓝框 */}
        {dragBox && (
          <div
            style={{
              left: `${Math.min(dragBox.x0, dragBox.x1) * 100}%`,
              top: `${Math.min(dragBox.y0, dragBox.y1) * 100}%`,
              width: `${Math.abs(dragBox.x1 - dragBox.x0) * 100}%`,
              height: `${Math.abs(dragBox.y1 - dragBox.y0) * 100}%`,
            }}
            className="absolute border-2 border-blue-600 bg-blue-500/15 pointer-events-none z-20"
          />
        )}
      </div>
    </div>
  );
}

interface ViewerProps {
  bookId: number;
  pageCount: number;
  zoomPct: number;
  annotateMode: boolean;
  activeIssue: IssueRow | null;
  overlayVersion: number;
  targetPageTrigger: { page: number; seq: number } | null;
  onSelectIssueId: (issueId: number) => void;
  onBoxDrawn: (pageNum: number, pdfRect: number[]) => void;
}

export function PdfOriginalViewer({
  bookId,
  pageCount,
  zoomPct,
  annotateMode,
  activeIssue,
  overlayVersion,
  targetPageTrigger,
  onSelectIssueId,
  onBoxDrawn,
}: ViewerProps) {
  const pageRefs = useRef<Record<number, HTMLDivElement | null>>({});

  useEffect(() => {
    if (!targetPageTrigger) return;
    const node = pageRefs.current[targetPageTrigger.page];
    if (node) node.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [targetPageTrigger]);

  const pages = Array.from({ length: Math.max(1, pageCount) }, (_, i) => i + 1);

  return (
    <div className="flex-1 overflow-auto bg-zinc-100/80 px-6 py-5 min-w-0">
      <div className="space-y-6">
        {pages.map((pNum) => (
          <PdfPageCard
            key={`${bookId}-${pNum}`}
            bookId={bookId}
            pageNum={pNum}
            zoomPct={zoomPct}
            annotateMode={annotateMode}
            activeIssueId={activeIssue?.id ?? null}
            overlayVersion={overlayVersion}
            onSelectIssue={onSelectIssueId}
            onBoxDrawn={onBoxDrawn}
            registerRef={(p, el) => { pageRefs.current[p] = el; }}
          />
        ))}
      </div>
    </div>
  );
}
