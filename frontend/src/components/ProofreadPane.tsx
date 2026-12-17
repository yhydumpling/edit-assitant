import React, { useMemo, useRef, useState } from "react";
import {
  Check,
  CheckCheck,
  Copy,
  Download,
  ExternalLink,
  FolderOpen,
  Minus,
  Pencil,
  Plus,
  RefreshCw,
  RotateCcw,
  X,
} from "lucide-react";
import { api, Book, IssueRow, ParagraphRow } from "@/lib/api";
import { Button, Input } from "./ui/primitives";

interface Props {
  book: Book;
  paragraphs: ParagraphRow[];
  issues: IssueRow[];
  onRefresh: () => void;
}

export function ProofreadPane({ book, paragraphs, issues, onRefresh }: Props) {
  const [viewMode, setViewMode] = useState<"review" | "fulltext">("review");
  const [statusTab, setStatusTab] = useState<"pending" | "approved" | "rejected">("pending");
  const [fullDiffMode, setFullDiffMode] = useState(true);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [categoryFilter, setCategoryFilter] = useState<string>("全部");
  const [manualMode, setManualMode] = useState(false);
  const [manualText, setManualText] = useState("");
  const [rerunning, setRerunning] = useState(false);
  const [notice, setNotice] = useState("");

  // 自由拖拽尺寸与字号缩放
  const [listWidthPct, setListWidthPct] = useState(30);
  const [topHeightPct, setTopHeightPct] = useState(64);
  const [fontSize, setFontSize] = useState(16);

  const splitContainerRef = useRef<HTMLDivElement>(null);
  const rightPaneRef = useRef<HTMLDivElement>(null);

  const categories = useMemo(
    () => ["全部", ...Array.from(new Set(issues.map((i) => i.category)))],
    [issues]
  );

  const counts = useMemo(() => {
    let pending = 0;
    let approved = 0;
    let rejected = 0;
    for (const i of issues) {
      if (i.status === "pending") pending++;
      else if (i.status === "rejected") rejected++;
      else approved++;
    }
    return { pending, approved, rejected };
  }, [issues]);

  const filteredIssues = useMemo(() => {
    return issues.filter((i) => {
      if (categoryFilter !== "全部" && i.category !== categoryFilter) return false;
      if (statusTab === "pending") return i.status === "pending";
      if (statusTab === "approved") return i.status === "accepted" || i.status === "manual";
      return i.status === "rejected";
    });
  }, [issues, categoryFilter, statusTab]);

  const activeIssue = useMemo(
    () => filteredIssues.find((i) => i.id === selectedId) || filteredIssues[0] || null,
    [filteredIssues, selectedId]
  );

  const paraMap = useMemo(() => new Map(paragraphs.map((p) => [p.idx, p])), [paragraphs]);
  const activePara = activeIssue ? paraMap.get(activeIssue.para_idx) : paragraphs[0];

  const showNotice = (msg: string) => {
    setNotice(msg);
    setTimeout(() => setNotice(""), 4500);
  };

  const startHorizontalDrag = (e: React.MouseEvent) => {
    e.preventDefault();
    const container = splitContainerRef.current;
    if (!container) return;
    const rect = container.getBoundingClientRect();
    const onMove = (ev: MouseEvent) => {
      const pct = ((ev.clientX - rect.left) / rect.width) * 100;
      setListWidthPct(Math.max(18, Math.min(55, pct)));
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
    // 提前选定当前列表中的下一条，移出当前分组后丝滑衔接
    const curIdx = filteredIssues.findIndex((i) => i.id === activeIssue.id);
    const nextItem = filteredIssues[curIdx + 1] || filteredIssues[curIdx - 1] || null;
    await api.actIssue(activeIssue.id, action, action === "manual" ? manualText : "", whitelistScope);
    setManualMode(false);
    setSelectedId(nextItem ? nextItem.id : null);
    onRefresh();
  };

  const handleRerunAI = async () => {
    setRerunning(true);
    try {
      await api.rerunBook(book.id);
      setStatusTab("pending");
      showNotice("已触发重新审校（Skills 交叉复核 + 4 路并发），结果将实时刷新");
      onRefresh();
    } finally {
      setRerunning(false);
    }
  };

  const handleOpenFolder = async () => {
    const res = await api.openExportsFolder();
    showNotice(`已打开本地导出目录：${res.exports_dir}`);
  };

  const applyParaEditsPlain = (para: ParagraphRow): string => {
    let txt = para.text;
    for (const iss of issues) {
      if (iss.para_idx !== para.idx) continue;
      if (iss.status !== "accepted" && iss.status !== "manual") continue;
      const right = iss.status === "manual" ? iss.manual_text : iss.suggest_text;
      if (iss.wrong_text && iss.wrong_text !== right && txt.includes(iss.wrong_text)) {
        txt = txt.replace(iss.wrong_text, right);
      }
    }
    return txt;
  };

  const renderParaWithDiff = (para: ParagraphRow) => {
    const paraIssues = issues.filter((i) => i.para_idx === para.idx);
    let parts: React.ReactNode[] = [para.text];

    for (const iss of paraIssues) {
      if (iss.status !== "accepted" && iss.status !== "manual") continue;
      const right = iss.status === "manual" ? iss.manual_text : iss.suggest_text;
      if (iss.wrong_text === right) continue;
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
            {right && <ins className="diff-ins ml-0.5">{right}</ins>}
          </span>
        );
        nextParts.push(part.slice(idx + iss.wrong_text.length));
      }
      parts = nextParts;
    }
    return parts;
  };

  const handleCopyFullClean = async () => {
    const full = paragraphs.map(applyParaEditsPlain).join("\n\n");
    await navigator.clipboard.writeText(full);
    showNotice("已复制全部改后净稿到剪贴板");
  };

  return (
    <div className="flex flex-col h-[calc(100vh-2.5rem)] gap-2">
      {/* 极简单行工具条 */}
      <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-border shrink-0">
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-md border border-border overflow-hidden text-xs">
            <button
              onClick={() => setViewMode("review")}
              className={`px-2.5 py-1 font-medium ${viewMode === "review" ? "bg-primary text-primary-foreground" : "hover:bg-muted"}`}
            >
              逐条核验
            </button>
            <button
              onClick={() => setViewMode("fulltext")}
              className={`px-2.5 py-1 font-medium ${viewMode === "fulltext" ? "bg-primary text-primary-foreground" : "hover:bg-muted"}`}
            >
              全文成稿
            </button>
          </div>

          {viewMode === "review" && (
            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="h-7 rounded-md border border-border bg-background px-2 text-xs focus:outline-none"
            >
              {categories.map((cat) => (
                <option key={cat} value={cat}>{cat}</option>
              ))}
            </select>
          )}

          <span className="text-xs text-muted-foreground">
            AI调用 <b className="text-foreground">{book.api_calls ?? 0}</b>次
            {(book.total_tokens ?? 0) > 0 ? ` (${book.total_tokens} tok)` : ""}
          </span>

          <div className="flex items-center border border-border rounded-md overflow-hidden">
            <button onClick={() => setFontSize((s) => Math.max(12, s - 1))} className="px-1.5 py-1 hover:bg-muted text-muted-foreground" title="缩小字号">
              <Minus className="w-3 h-3" />
            </button>
            <span className="px-2 text-xs tabular-nums text-muted-foreground">{fontSize}px</span>
            <button onClick={() => setFontSize((s) => Math.min(24, s + 1))} className="px-1.5 py-1 hover:bg-muted text-muted-foreground" title="放大字号">
              <Plus className="w-3 h-3" />
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <Button size="sm" variant="outline" onClick={handleRerunAI} disabled={rerunning || book.status === "running"}>
            <RefreshCw className={`w-3.5 h-3.5 ${book.status === "running" ? "animate-spin" : ""}`} />
            {book.status === "running" ? `审校中 ${book.done_chunks}/${book.total_chunks}` : "重新 AI 审校"}
          </Button>
          {viewMode === "review" && statusTab === "pending" && (
            <Button size="sm" variant="ghost" onClick={() => api.batchAccept(book.id).then(onRefresh)} disabled={counts.pending === 0}>
              <CheckCheck className="w-3.5 h-3.5" /> 批量采纳硬错
            </Button>
          )}
          <a
            href={api.exportUrl(book.id, "revised")}
            onClick={() => showNotice("正在导出留痕稿（原稿高亮标注 + 批注注释），备份位于 data\\exports")}
          >
            <Button size="sm"><Download className="w-3.5 h-3.5" /> 导出留痕稿</Button>
          </a>
          <a
            href={api.exportUrl(book.id, "revised_clean")}
            onClick={() => showNotice("正在导出改后净稿（已直接应用全部已通过修改）")}
          >
            <Button size="sm" variant="outline">导出净稿</Button>
          </a>
          <a href={api.exportUrl(book.id, "proofread_log")}>
            <Button size="sm" variant="outline">校对表</Button>
          </a>
          <a href={api.exportUrl(book.id, "provenance")}>
            <Button size="sm" variant="outline">溯源表</Button>
          </a>
          <Button size="sm" variant="ghost" onClick={handleOpenFolder} title="打开本地导出目录">
            <FolderOpen className="w-3.5 h-3.5" />
          </Button>
        </div>
      </div>

      {book.last_error && (
        <div className="text-xs px-3 py-1.5 rounded-md bg-red-50 border border-red-200 text-red-700 shrink-0">
          AI 调用提示：{book.last_error}
        </div>
      )}
      {notice && (
        <div className="text-xs px-3 py-1.5 rounded-md bg-muted border border-border text-foreground shrink-0">
          {notice}
        </div>
      )}

      {viewMode === "fulltext" ? (
        <div className="flex-1 min-h-0 flex flex-col border border-border rounded-lg overflow-hidden bg-card">
          <div className="flex items-center justify-between px-4 py-2 border-b border-border bg-muted/20 shrink-0 text-xs">
            <div className="flex items-center gap-3">
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input type="radio" checked={fullDiffMode} onChange={() => setFullDiffMode(true)} />
                留痕对比视图
              </label>
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input type="radio" checked={!fullDiffMode} onChange={() => setFullDiffMode(false)} />
                改后净稿视图
              </label>
            </div>
            <div className="flex items-center gap-2">
              <Button size="sm" variant="outline" onClick={handleCopyFullClean}>
                <Copy className="w-3.5 h-3.5" /> 复制全文净稿
              </Button>
              <Button size="sm" variant="outline" onClick={handleOpenFolder}>
                <FolderOpen className="w-3.5 h-3.5" /> 打开导出目录
              </Button>
            </div>
          </div>
          <div className="flex-1 overflow-y-auto p-6 space-y-4">
            {paragraphs.map((p) => (
              <p key={p.idx} style={{ fontSize: `${fontSize}px`, lineHeight: 1.9 }} className="text-foreground">
                <span className="text-[11px] text-muted-foreground mr-2 select-none">P{p.page}</span>
                {fullDiffMode ? renderParaWithDiff(p) : applyParaEditsPlain(p)}
              </p>
            ))}
          </div>
        </div>
      ) : (
        <div ref={splitContainerRef} className="flex flex-1 min-h-0 border border-border rounded-lg overflow-hidden bg-card">
          {/* 左侧：待审 / 已通过 / 已拒绝 三态分组列表 */}
          <div style={{ width: `${listWidthPct}%` }} className="flex flex-col min-h-0 shrink-0">
            <div className="grid grid-cols-3 border-b border-border bg-muted/20 text-xs shrink-0">
              {([
                ["pending", `待审 (${counts.pending})`],
                ["approved", `已通过 (${counts.approved})`],
                ["rejected", `已拒绝 (${counts.rejected})`],
              ] as const).map(([key, label]) => (
                <button
                  key={key}
                  onClick={() => {
                    setStatusTab(key);
                    setSelectedId(null);
                  }}
                  className={`py-2 font-medium border-b-2 transition-colors ${
                    statusTab === key
                      ? "border-primary text-foreground bg-background"
                      : "border-transparent text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            <div className="flex-1 overflow-y-auto divide-y divide-border/60">
              {filteredIssues.length === 0 ? (
                <p className="text-xs text-muted-foreground p-6 text-center">
                  {statusTab === "pending" ? "全部审完啦！可切换“已通过”查看或导出留痕稿" : "该分组暂无条目"}
                </p>
              ) : (
                filteredIssues.map((iss) => {
                  const target = iss.status === "manual" ? iss.manual_text : iss.suggest_text;
                  const isReviewOnly = iss.wrong_text === target;
                  const dotColor =
                    statusTab === "approved"
                      ? "bg-emerald-500"
                      : statusTab === "rejected"
                      ? "bg-zinc-400"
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
                        {isReviewOnly ? (
                          <span className="text-foreground">核验：{iss.wrong_text}</span>
                        ) : (
                          <>
                            <span className="text-red-600 line-through mr-1">{iss.wrong_text}</span>
                            <span className="text-foreground">→ {target || "删除"}</span>
                          </>
                        )}
                      </div>
                    </button>
                  );
                })
              )}
            </div>
          </div>

          {/* 竖向拖拽拉宽手柄 */}
          <div
            onMouseDown={startHorizontalDrag}
            onDoubleClick={() => setListWidthPct(30)}
            title="左右拖拽调整宽度（双击复位）"
            className="w-1.5 bg-border/60 hover:bg-primary/40 cursor-col-resize shrink-0 transition-colors"
          />

          {/* 右侧：上下可拖拽调高的草图 2 工作区 */}
          <div ref={rightPaneRef} className="flex-1 flex flex-col min-w-0 min-h-0">
            <div style={{ height: `${topHeightPct}%` }} className="p-5 overflow-y-auto space-y-4">
              {activeIssue && activePara ? (
                <>
                  <div className="space-y-2">
                    <div className="text-xs text-muted-foreground">
                      第 {activePara.page} 页 · 第 {activePara.line_label} 行
                    </div>
                    <p style={{ fontSize: `${fontSize}px`, lineHeight: 1.85 }} className="text-foreground">
                      {activePara.text.includes(activeIssue.wrong_text) ? (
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

                  <div className="rounded-md border border-border bg-muted/25 p-3.5 space-y-2.5">
                    <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
                      <div>
                        <span className="text-muted-foreground mr-1.5">
                          {activeIssue.wrong_text === activeIssue.suggest_text ? "请核验：" : "建议改为："}
                        </span>
                        <span className="font-semibold text-emerald-700">
                          {activeIssue.status === "manual"
                            ? activeIssue.manual_text
                            : activeIssue.suggest_text || "（建议删除重复句段）"}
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
                        {activeIssue.wrong_text !== activeIssue.suggest_text && (
                          <div dangerouslySetInnerHTML={{ __html: activeIssue.diff_html }} />
                        )}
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
                        {statusTab === "pending" ? (
                          <>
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
                          </>
                        ) : (
                          <>
                            <Button size="sm" variant="outline" onClick={() => handleAction("pending")}>
                              <RotateCcw className="w-3.5 h-3.5" /> 移回待审
                            </Button>
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => {
                                setManualText(activeIssue.status === "manual" ? activeIssue.manual_text : activeIssue.suggest_text);
                                setManualMode(!manualMode);
                              }}
                            >
                              <Pencil className="w-3.5 h-3.5" /> 重新修改
                            </Button>
                          </>
                        )}
                      </div>

                      {statusTab === "pending" && (
                        <div className="flex items-center gap-3 text-xs text-muted-foreground">
                          <button onClick={() => handleAction("reject", "book")} className="hover:text-foreground hover:underline">
                            本书忽略此词
                          </button>
                          <button onClick={() => handleAction("reject", "global")} className="hover:text-foreground hover:underline">
                            全局放行
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                </>
              ) : (
                <div className="h-full flex items-center justify-center text-sm text-muted-foreground">
                  {statusTab === "pending"
                    ? "当前待审列表已清空！可点击顶部“导出留痕稿”或切换“全文成稿”查看"
                    : "在左侧选择一条记录查看详情"}
                </div>
              )}
            </div>

            <div
              onMouseDown={startVerticalDrag}
              onDoubleClick={() => setTopHeightPct(64)}
              title="上下拖拽调整预览区高度（双击复位）"
              className="flex items-center justify-between px-5 py-1 border-y border-red-200 bg-red-50/70 cursor-row-resize select-none shrink-0 hover:bg-red-100/70 transition-colors"
            >
              <span className="text-xs font-semibold text-red-600">实时预览 →</span>
              <span className="text-xs text-muted-foreground">拖拽此条可调上下高度</span>
            </div>

            <div className="flex-1 p-5 overflow-y-auto bg-muted/15">
              {activePara ? (
                <p style={{ fontSize: `${fontSize}px`, lineHeight: 1.85 }} className="text-foreground">
                  {renderParaWithDiff(activePara)}
                </p>
              ) : (
                <p className="text-sm text-muted-foreground">暂无正文内容</p>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
