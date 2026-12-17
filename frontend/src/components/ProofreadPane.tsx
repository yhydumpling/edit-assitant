import React, { useMemo, useRef, useState } from "react";
import { Check, CheckCheck, Download, ExternalLink, Minus, Pencil, Plus, X } from "lucide-react";
import { api, Book, IssueRow, ParagraphRow } from "@/lib/api";
import { Button, Input } from "./ui/primitives";

interface Props {
  book: Book;
  paragraphs: ParagraphRow[];
  issues: IssueRow[];
  onRefresh: () => void;
}

export function ProofreadPane({ book, paragraphs, issues, onRefresh }: Props) {
  const [selectedId, setSelectedId] = useState<number | null>(issues[0]?.id ?? null);
  const [categoryFilter, setCategoryFilter] = useState<string>("全部");
  const [manualMode, setManualMode] = useState(false);
  const [manualText, setManualText] = useState("");

  // 自由拖拽尺寸与字号缩放状态
  const [listWidthPct, setListWidthPct] = useState(28); // 左栏问题列表宽度百分比
  const [topHeightPct, setTopHeightPct] = useState(64); // 上区原文+建议高度百分比
  const [fontSize, setFontSize] = useState(16);

  const splitContainerRef = useRef<HTMLDivElement>(null);
  const rightPaneRef = useRef<HTMLDivElement>(null);

  const categories = useMemo(
    () => ["全部", ...Array.from(new Set(issues.map((i) => i.category)))],
    [issues]
  );

  const filteredIssues = useMemo(
    () => (categoryFilter === "全部" ? issues : issues.filter((i) => i.category === categoryFilter)),
    [issues, categoryFilter]
  );

  const activeIssue = useMemo(
    () => filteredIssues.find((i) => i.id === selectedId) || filteredIssues[0] || null,
    [filteredIssues, selectedId]
  );

  const paraMap = useMemo(() => new Map(paragraphs.map((p) => [p.idx, p])), [paragraphs]);
  const activePara = activeIssue ? paraMap.get(activeIssue.para_idx) : paragraphs[0];

  const startHorizontalDrag = (e: React.MouseEvent) => {
    e.preventDefault();
    const container = splitContainerRef.current;
    if (!container) return;
    const rect = container.getBoundingClientRect();
    const onMove = (ev: MouseEvent) => {
      const pct = ((ev.clientX - rect.left) / rect.width) * 100;
      setListWidthPct(Math.max(16, Math.min(55, pct)));
    };
    const onUp = () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  };

  const startVerticalDrag = (e: React.MouseEvent) => {
    e.preventDefault();
    const pane = rightPaneRef.current;
    if (!pane) return;
    const rect = pane.getBoundingClientRect();
    const onMove = (ev: MouseEvent) => {
      const pct = ((ev.clientY - rect.top) / rect.height) * 100;
      setTopHeightPct(Math.max(30, Math.min(82, pct)));
    };
    const onUp = () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  };

  const handleAction = async (action: string, whitelistScope = "") => {
    if (!activeIssue) return;
    await api.actIssue(activeIssue.id, action, action === "manual" ? manualText : "", whitelistScope);
    setManualMode(false);
    const nextPending = filteredIssues.find((i) => i.id !== activeIssue.id && i.status === "pending");
    if (nextPending) setSelectedId(nextPending.id);
    onRefresh();
  };

  const renderLivePreview = () => {
    if (!activePara) return <p className="text-sm text-muted-foreground">暂无正文内容</p>;
    const paraIssues = issues.filter((i) => i.para_idx === activePara.idx);
    let parts: React.ReactNode[] = [activePara.text];

    for (const iss of paraIssues) {
      if (iss.status !== "accepted" && iss.status !== "manual") continue;
      const right = iss.status === "manual" ? iss.manual_text : iss.suggest_text;
      const nextParts: React.ReactNode[] = [];
      for (const part of parts) {
        if (typeof part !== "string" || !part.includes(iss.wrong_text)) {
          nextParts.push(part);
          continue;
        }
        const idx = part.indexOf(iss.wrong_text);
        nextParts.push(part.slice(0, idx));
        nextParts.push(
          <span key={`diff-${iss.id}`} className="mx-0.5">
            <del className="diff-del">{iss.wrong_text}</del>
            <ins className="diff-ins ml-0.5">{right}</ins>
          </span>
        );
        nextParts.push(part.slice(idx + iss.wrong_text.length));
      }
      parts = nextParts;
    }

    return (
      <p style={{ fontSize: `${fontSize}px`, lineHeight: 1.85 }} className="text-foreground">
        {parts}
      </p>
    );
  };

  const acceptedCount = issues.filter((i) => i.status === "accepted" || i.status === "manual").length;
  const pendingCount = issues.filter((i) => i.status === "pending").length;

  return (
    <div className="flex flex-col h-[calc(100vh-2.5rem)] gap-2.5">
      {/* 极简单行工具条 */}
      <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-border shrink-0">
        <div className="flex items-center gap-2.5">
          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="h-7 rounded-md border border-border bg-background px-2 text-xs focus:outline-none"
          >
            {categories.map((cat) => (
              <option key={cat} value={cat}>{cat}</option>
            ))}
          </select>
          <span className="text-xs text-muted-foreground">
            待审 <b className="text-foreground">{pendingCount}</b> / 已改 <b className="text-foreground">{acceptedCount}</b>
          </span>

          {/* 字号缩放 */}
          <div className="flex items-center border border-border rounded-md overflow-hidden ml-1">
            <button
              onClick={() => setFontSize((s) => Math.max(12, s - 1))}
              className="px-1.5 py-1 hover:bg-muted text-muted-foreground"
              title="缩小字号"
            >
              <Minus className="w-3 h-3" />
            </button>
            <span className="px-2 text-xs tabular-nums text-muted-foreground">{fontSize}px</span>
            <button
              onClick={() => setFontSize((s) => Math.min(24, s + 1))}
              className="px-1.5 py-1 hover:bg-muted text-muted-foreground"
              title="放大字号"
            >
              <Plus className="w-3 h-3" />
            </button>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <Button size="sm" variant="ghost" onClick={() => api.batchAccept(book.id).then(onRefresh)} disabled={pendingCount === 0}>
            <CheckCheck className="w-3.5 h-3.5" /> 批量采纳硬错
          </Button>
          <a href={api.exportUrl(book.id, "revised")}>
            <Button size="sm"><Download className="w-3.5 h-3.5" /> 导出留痕稿</Button>
          </a>
          <a href={api.exportUrl(book.id, "proofread_log")}>
            <Button size="sm" variant="outline">校对表</Button>
          </a>
          <a href={api.exportUrl(book.id, "provenance")}>
            <Button size="sm" variant="outline">溯源清单</Button>
          </a>
        </div>
      </div>

      {/* 主体：可左右拖拽拉宽 + 右侧可上下拖拽调高 */}
      <div ref={splitContainerRef} className="flex flex-1 min-h-0 border border-border rounded-lg overflow-hidden bg-card">
        {/* 左侧极简问题列表 */}
        <div style={{ width: `${listWidthPct}%` }} className="overflow-y-auto divide-y divide-border/60 shrink-0">
          {filteredIssues.length === 0 ? (
            <p className="text-xs text-muted-foreground p-6 text-center">暂无条目</p>
          ) : (
            filteredIssues.map((iss) => {
              const dotColor =
                iss.status === "accepted" || iss.status === "manual"
                  ? "bg-emerald-500"
                  : iss.status === "rejected"
                  ? "bg-zinc-300"
                  : iss.severity === "high"
                  ? "bg-red-500"
                  : "bg-amber-400";
              return (
                <button
                  key={iss.id}
                  onClick={() => {
                    setSelectedId(iss.id);
                    setManualMode(false);
                    setManualText(iss.suggest_text);
                  }}
                  className={`w-full text-left px-3 py-2.5 transition-colors ${
                    activeIssue?.id === iss.id ? "bg-muted" : "hover:bg-muted/40"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground mb-0.5">
                    <span className="flex items-center gap-1.5 truncate">
                      <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${dotColor}`} />
                      {iss.category}
                    </span>
                    <span className="shrink-0 tabular-nums">P{iss.page}·{iss.line_label}</span>
                  </div>
                  <div className="text-xs truncate">
                    <span className="text-red-600 line-through mr-1">{iss.wrong_text}</span>
                    <span className="text-foreground">→ {iss.status === "manual" ? iss.manual_text : iss.suggest_text || "删除"}</span>
                  </div>
                </button>
              );
            })
          )}
        </div>

        {/* 竖向拖拽拉宽手柄 */}
        <div
          onMouseDown={startHorizontalDrag}
          onDoubleClick={() => setListWidthPct(28)}
          title="左右拖拽调整宽度（双击复位）"
          className="w-1.5 bg-border/60 hover:bg-primary/40 cursor-col-resize shrink-0 transition-colors"
        />

        {/* 右侧：上下可拖拽调高的草图 2 工作区 */}
        <div ref={rightPaneRef} className="flex-1 flex flex-col min-w-0 min-h-0">
          {/* 上半区：原文 + 极简建议卡 */}
          <div style={{ height: `${topHeightPct}%` }} className="p-5 overflow-y-auto space-y-4">
            {activePara && (
              <div className="space-y-2">
                <div className="text-xs text-muted-foreground">
                  第 {activePara.page} 页 · 第 {activePara.line_label} 行
                </div>
                <p style={{ fontSize: `${fontSize}px`, lineHeight: 1.85 }} className="text-foreground">
                  {activeIssue && activePara.text.includes(activeIssue.wrong_text) ? (
                    <>
                      {activePara.text.slice(0, activePara.text.indexOf(activeIssue.wrong_text))}
                      <mark className="px-1 rounded bg-amber-100 border-b-2 border-amber-500 font-medium">
                        {activeIssue.wrong_text}
                      </mark>
                      {activePara.text.slice(
                        activePara.text.indexOf(activeIssue.wrong_text) + activeIssue.wrong_text.length
                      )}
                    </>
                  ) : (
                    activePara.text
                  )}
                </p>
              </div>
            )}

            {activeIssue && (
              <div className="rounded-md border border-border bg-muted/25 p-3.5 space-y-2.5">
                <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
                  <div>
                    <span className="text-muted-foreground mr-1.5">建议：</span>
                    <span className="font-semibold text-emerald-700">
                      {activeIssue.suggest_text || "（建议删除重复句段）"}
                    </span>
                  </div>
                  {activeIssue.source_url && (
                    <a
                      href={activeIssue.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-xs text-blue-600 hover:underline"
                    >
                      {activeIssue.source_title || "官方原文"} <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                </div>

                <p className="text-xs text-muted-foreground">{activeIssue.reason}</p>

                {activeIssue.source_excerpt && (
                  <div className="text-xs text-muted-foreground border-l-2 border-border pl-2.5 space-y-1">
                    <div>{activeIssue.source_excerpt}</div>
                    <div dangerouslySetInnerHTML={{ __html: activeIssue.diff_html }} />
                  </div>
                )}

                {manualMode && (
                  <div className="flex items-center gap-2 pt-1">
                    <Input
                      value={manualText}
                      onChange={(e) => setManualText(e.target.value)}
                      placeholder="输入自定义改法"
                      className="h-8 text-xs"
                    />
                    <Button size="sm" onClick={() => handleAction("manual")}>确认</Button>
                  </div>
                )}

                <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                  <div className="flex items-center gap-1.5">
                    <Button size="sm" onClick={() => handleAction("accept")}>
                      <Check className="w-3.5 h-3.5" /> 是
                    </Button>
                    <Button size="sm" variant="outline" onClick={() => handleAction("reject")}>
                      <X className="w-3.5 h-3.5" /> 否
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => {
                        setManualText(activeIssue.suggest_text);
                        setManualMode(!manualMode);
                      }}
                    >
                      <Pencil className="w-3.5 h-3.5" /> 手动
                    </Button>
                  </div>
                  <div className="flex items-center gap-3 text-xs text-muted-foreground">
                    <button onClick={() => handleAction("reject", "book")} className="hover:text-foreground underline-offset-2 hover:underline">
                      本书忽略此词
                    </button>
                    <button onClick={() => handleAction("reject", "global")} className="hover:text-foreground underline-offset-2 hover:underline">
                      全局放行
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* 红色横向拖拽调高手柄（还原草图 2 的实时分割线） */}
          <div
            onMouseDown={startVerticalDrag}
            onDoubleClick={() => setTopHeightPct(64)}
            title="上下拖拽调整预览区高度（双击复位）"
            className="flex items-center justify-between px-5 py-1 border-y border-red-200 bg-red-50/70 cursor-row-resize select-none shrink-0 hover:bg-red-100/70 transition-colors"
          >
            <span className="text-xs font-semibold text-red-600">实时预览 →</span>
            <span className="text-xs text-muted-foreground">拖拽此条可调上下高度</span>
          </div>

          {/* 下半区：实时改后预览 */}
          <div className="flex-1 p-5 overflow-y-auto bg-muted/15">{renderLivePreview()}</div>
        </div>
      </div>
    </div>
  );
}
