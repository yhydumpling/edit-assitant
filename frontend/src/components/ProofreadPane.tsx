import React, { useMemo, useRef, useState } from "react";
import {
  Check,
  CheckCheck,
  Copy,
  Download,
  ExternalLink,
  FolderOpen,
  Highlighter,
  Minus,
  Pencil,
  Plus,
  RefreshCw,
  RotateCcw,
  Trash2,
  X,
} from "lucide-react";
import { api, Book, IssueRow, ParagraphRow } from "@/lib/api";
import { PdfOriginalViewer } from "./PdfOriginalViewer";
import { Button, Input } from "./ui/primitives";

interface Props {
  book: Book;
  paragraphs: ParagraphRow[];
  issues: IssueRow[];
  onRefresh: () => void;
}

interface NewManualDraft {
  page: number;
  line_label: string;
  para_idx: number;
  wrong_text: string;
  suggest_text: string;
  reason: string;
  bbox: number[] | null;
}

export function ProofreadPane({ book, paragraphs, issues, onRefresh }: Props) {
  const isPdf = book.file_type === "pdf";
  const [statusTab, setStatusTab] = useState<"pending" | "approved" | "rejected">("pending");
  const [rightMode, setRightMode] = useState<"original" | "text" | "clean">(isPdf ? "original" : "text");
  const [annotateMode, setAnnotateMode] = useState(false);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [categoryFilter, setCategoryFilter] = useState<string>("全部");
  const [manualMode, setManualMode] = useState(false);
  const [manualText, setManualText] = useState("");
  const [newDraft, setNewDraft] = useState<NewManualDraft | null>(null);
  const [rerunning, setRerunning] = useState(false);
  const [notice, setNotice] = useState("");
  const [overlayVersion, setOverlayVersion] = useState(0);
  const [pageJump, setPageJump] = useState("");
  const [targetPageTrigger, setTargetPageTrigger] = useState<{ page: number; seq: number } | null>(null);

  // 可自由拖拽调整左右宽度、左侧上下注释高度与缩放比例
  const [leftWidthPct, setLeftWidthPct] = useState(32);
  const [listHeightPct, setListHeightPct] = useState(50);
  const [zoomPct, setZoomPct] = useState(100);

  const splitContainerRef = useRef<HTMLDivElement>(null);
  const leftColRef = useRef<HTMLDivElement>(null);
  const paraRefs = useRef<Record<number, HTMLParagraphElement | null>>({});

  // 切换书稿时默认恢复对应最优视图
  React.useEffect(() => {
    setRightMode(book.file_type === "pdf" ? "original" : "text");
    setSelectedId(null);
    setNewDraft(null);
    setAnnotateMode(false);
  }, [book.id, book.file_type]);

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

  const activeIssue = useMemo(() => {
    if (selectedId !== null) {
      const exact = issues.find((i) => i.id === selectedId);
      if (exact) return exact;
    }
    return filteredIssues[0] || null;
  }, [issues, filteredIssues, selectedId]);

  const issuesByPara = useMemo(() => {
    const map = new Map<number, IssueRow[]>();
    for (const iss of issues) {
      const arr = map.get(iss.para_idx) || [];
      arr.push(iss);
      map.set(iss.para_idx, arr);
    }
    return map;
  }, [issues]);

  const showNotice = (msg: string) => {
    setNotice(msg);
    setTimeout(() => setNotice(""), 4500);
  };

  const jumpToIssueLocation = (iss: IssueRow) => {
    if (isPdf && rightMode === "original") {
      setTargetPageTrigger({ page: iss.page, seq: Date.now() });
    } else {
      const node = paraRefs.current[iss.para_idx];
      if (node) node.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  };

  const selectIssue = (iss: IssueRow, scroll = true) => {
    setNewDraft(null);
    setSelectedId(iss.id);
    setManualMode(false);
    setManualText(iss.status === "manual" ? iss.manual_text : iss.suggest_text);
    if (scroll) jumpToIssueLocation(iss);
  };

  const selectIssueById = (issueId: number) => {
    const iss = issues.find((i) => i.id === issueId);
    if (!iss) return;
    if (iss.status === "pending") setStatusTab("pending");
    else if (iss.status === "rejected") setStatusTab("rejected");
    else setStatusTab("approved");
    selectIssue(iss, false);
  };

  const startHorizontalDrag = (e: React.MouseEvent) => {
    e.preventDefault();
    const container = splitContainerRef.current;
    if (!container) return;
    const rect = container.getBoundingClientRect();
    const onMove = (ev: MouseEvent) => {
      const pct = ((ev.clientX - rect.left) / rect.width) * 100;
      setLeftWidthPct(Math.max(22, Math.min(52, pct)));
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
    const col = leftColRef.current;
    if (!col) return;
    const rect = col.getBoundingClientRect();
    const onMove = (ev: MouseEvent) => {
      const pct = ((ev.clientY - rect.top) / rect.height) * 100;
      setListHeightPct(Math.max(22, Math.min(76, pct)));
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
    const curIdx = filteredIssues.findIndex((i) => i.id === activeIssue.id);
    const nextItem = filteredIssues[curIdx + 1] || filteredIssues[curIdx - 1] || null;
    await api.actIssue(activeIssue.id, action, action === "manual" ? manualText : "", whitelistScope);
    setManualMode(false);
    setOverlayVersion((v) => v + 1);
    if (nextItem) {
      setSelectedId(nextItem.id);
      jumpToIssueLocation(nextItem);
    } else {
      setSelectedId(null);
    }
    onRefresh();
  };

  const handlePdfBoxDrawn = async (pageNum: number, pdfRect: number[]) => {
    try {
      const extracted = await api.extractPdfRect(book.id, pageNum, pdfRect);
      setNewDraft({
        page: pageNum,
        line_label: extracted.line_label,
        para_idx: 0,
        wrong_text: extracted.text,
        suggest_text: extracted.text,
        reason: "人工编校修改",
        bbox: extracted.bbox,
      });
    } catch {
      setNewDraft({
        page: pageNum,
        line_label: "1",
        para_idx: 0,
        wrong_text: "",
        suggest_text: "",
        reason: "人工编校修改",
        bbox: pdfRect,
      });
    }
  };

  const handleTextSelectionInPara = (para: ParagraphRow) => {
    const sel = window.getSelection()?.toString().trim();
    if (!sel || sel.length < 1 || sel.length > 200) return;
    if (!para.text.includes(sel)) return;
    setNewDraft({
      page: para.page,
      line_label: para.line_label,
      para_idx: para.idx,
      wrong_text: sel,
      suggest_text: sel,
      reason: "人工编校修改",
      bbox: null,
    });
  };

  const handleSaveManualDraft = async () => {
    if (!newDraft || !newDraft.wrong_text.trim()) {
      showNotice("请填写框选处的原文内容（若是图片内错字请手动输入原词）");
      return;
    }
    const created = await api.createManualIssue(book.id, {
      page: newDraft.page,
      line_label: newDraft.line_label,
      para_idx: newDraft.para_idx,
      wrong_text: newDraft.wrong_text.trim(),
      suggest_text: newDraft.suggest_text.trim(),
      reason: newDraft.reason.trim() || "人工编校修改",
      bbox: newDraft.bbox,
    });
    setNewDraft(null);
    setStatusTab("approved");
    setSelectedId(created.id);
    setOverlayVersion((v) => v + 1);
    showNotice(`已添加人工修改（第 ${created.page} 页），导出留痕稿与校对表时将自动包含`);
    onRefresh();
  };

  const handleDeleteManualIssue = async (id: number) => {
    await api.deleteIssue(id);
    setSelectedId(null);
    setOverlayVersion((v) => v + 1);
    onRefresh();
  };

  const handleRerunAI = async () => {
    setRerunning(true);
    try {
      await api.rerunBook(book.id);
      setStatusTab("pending");
      setOverlayVersion((v) => v + 1);
      showNotice("已启动 AI 重新审校（4 路并发 + Skills 交叉核验）");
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
    const list = issuesByPara.get(para.idx) || [];
    for (const iss of list) {
      if (iss.status !== "accepted" && iss.status !== "manual") continue;
      const right = iss.status === "manual" ? iss.manual_text : iss.suggest_text;
      if (iss.wrong_text && iss.wrong_text !== right && txt.includes(iss.wrong_text)) {
        txt = txt.replace(iss.wrong_text, right);
      }
    }
    return txt;
  };

  const handleCopyFullClean = async () => {
    const full = paragraphs.map(applyParaEditsPlain).join("\n\n");
    await navigator.clipboard.writeText(full);
    showNotice("已复制全部改后净稿到剪贴板");
  };

  const renderParagraphInline = (para: ParagraphRow) => {
    if (rightMode === "clean") return applyParaEditsPlain(para);
    const list = issuesByPara.get(para.idx);
    if (!list || list.length === 0) return para.text;

    type Span = { start: number; end: number; issue: IssueRow };
    const spans: Span[] = [];
    for (const iss of list) {
      if (iss.status === "rejected" && activeIssue?.id !== iss.id) continue;
      if (!iss.wrong_text) continue;
      const pos = para.text.indexOf(iss.wrong_text);
      if (pos === -1) continue;
      const end = pos + iss.wrong_text.length;
      if (spans.some((s) => !(end <= s.start || pos >= s.end))) continue;
      spans.push({ start: pos, end, issue: iss });
    }
    if (spans.length === 0) return para.text;
    spans.sort((a, b) => a.start - b.start);

    const nodes: React.ReactNode[] = [];
    let cursor = 0;
    for (const sp of spans) {
      if (sp.start > cursor) nodes.push(para.text.slice(cursor, sp.start));
      const iss = sp.issue;
      const isSelected = activeIssue?.id === iss.id;
      const target = iss.status === "manual" ? iss.manual_text : iss.suggest_text;

      if (iss.status === "accepted" || iss.status === "manual") {
        nodes.push(
          <span
            key={iss.id}
            onClick={(e) => {
              e.stopPropagation();
              setStatusTab("approved");
              selectIssue(iss, false);
            }}
            className={`cursor-pointer rounded px-0.5 transition-all ${
              isSelected ? "ring-2 ring-primary bg-emerald-100" : "bg-emerald-50 border-b border-emerald-400 hover:bg-emerald-100"
            }`}
          >
            {iss.wrong_text !== target ? (
              <>
                <del className="text-red-500/75 text-[0.9em] mr-0.5">{iss.wrong_text}</del>
                <span className="text-emerald-800 font-medium">{target || "（已删）"}</span>
              </>
            ) : (
              <span className="text-emerald-800">{iss.wrong_text}</span>
            )}
          </span>
        );
      } else {
        const hlClass =
          iss.severity === "high"
            ? "bg-red-100/90 border-b-2 border-red-400 hover:bg-red-200/80"
            : "bg-amber-100/90 border-b-2 border-amber-400 hover:bg-amber-200/80";
        nodes.push(
          <mark
            key={iss.id}
            onClick={(e) => {
              e.stopPropagation();
              if (iss.status === "pending") setStatusTab("pending");
              selectIssue(iss, false);
            }}
            className={`cursor-pointer rounded px-0.5 text-foreground transition-all ${hlClass} ${
              isSelected ? "ring-2 ring-primary font-medium" : ""
            }`}
          >
            {para.text.slice(sp.start, sp.end)}
          </mark>
        );
      }
      cursor = sp.end;
    }
    if (cursor < para.text.length) nodes.push(para.text.slice(cursor));
    return nodes;
  };

  const fontSize = Math.round(16 * (zoomPct / 100));

  return (
    <div className="flex flex-col h-[calc(100vh-2.5rem)] gap-2">
      {/* 极简单行顶部栏 */}
      <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-border shrink-0">
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="h-7 rounded-md border border-border bg-background px-2 text-xs focus:outline-none"
          >
            {categories.map((cat) => (
              <option key={cat} value={cat}>{cat}</option>
            ))}
          </select>

          <div className="inline-flex rounded-md border border-border overflow-hidden text-xs">
            {isPdf && (
              <button
                onClick={() => setRightMode("original")}
                className={`px-2.5 py-1 font-medium ${rightMode === "original" ? "bg-primary text-primary-foreground" : "hover:bg-muted"}`}
              >
                原版PDF
              </button>
            )}
            <button
              onClick={() => setRightMode("text")}
              className={`px-2.5 py-1 font-medium ${rightMode === "text" ? "bg-primary text-primary-foreground" : "hover:bg-muted"}`}
            >
              {isPdf ? "文本视图" : "原文标注"}
            </button>
            <button
              onClick={() => setRightMode("clean")}
              className={`px-2.5 py-1 font-medium ${rightMode === "clean" ? "bg-primary text-primary-foreground" : "hover:bg-muted"}`}
            >
              改后净稿
            </button>
          </div>

          {isPdf && rightMode === "original" && (
            <>
              <Button
                size="sm"
                variant={annotateMode ? "default" : "outline"}
                onClick={() => setAnnotateMode((v) => !v)}
                title="开启后可直接在原 PDF 页面上拖框标注任意非 AI 检出区域（也可按住 Shift 直接拖框）"
              >
                <Highlighter className="w-3.5 h-3.5" /> {annotateMode ? "框选中（拖框标注）" : "框选新增修改"}
              </Button>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const n = parseInt(pageJump, 10);
                  if (n >= 1 && n <= book.page_count) setTargetPageTrigger({ page: n, seq: Date.now() });
                }}
                className="inline-flex items-center gap-1 text-xs text-muted-foreground"
              >
                <input
                  value={pageJump}
                  onChange={(e) => setPageJump(e.target.value)}
                  placeholder="页码"
                  className="w-12 h-7 px-1.5 text-xs border border-border rounded bg-background text-center"
                />
                <span>/ {book.page_count}</span>
              </form>
            </>
          )}

          <div className="flex items-center border border-border rounded-md overflow-hidden">
            <button onClick={() => setZoomPct((z) => Math.max(70, z - 10))} className="px-1.5 py-1 hover:bg-muted text-muted-foreground" title="缩小">
              <Minus className="w-3 h-3" />
            </button>
            <span className="px-1.5 text-xs tabular-nums text-muted-foreground">{zoomPct}%</span>
            <button onClick={() => setZoomPct((z) => Math.min(160, z + 10))} className="px-1.5 py-1 hover:bg-muted text-muted-foreground" title="放大">
              <Plus className="w-3 h-3" />
            </button>
          </div>

          <span className="text-xs text-muted-foreground">
            AI <b className="text-foreground">{book.api_calls ?? 0}</b>次
            {(book.est_cost_rmb ?? 0) > 0 ? ` · 约¥${(book.est_cost_rmb ?? 0).toFixed(2)}` : ""}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <Button size="sm" variant="outline" onClick={handleRerunAI} disabled={rerunning || book.status === "running"}>
            <RefreshCw className={`w-3.5 h-3.5 ${book.status === "running" ? "animate-spin" : ""}`} />
            {book.status === "running" ? `审校中 ${book.done_chunks}/${book.total_chunks}` : "重新 AI 审校"}
          </Button>
          {statusTab === "pending" && (
            <Button size="sm" variant="ghost" onClick={() => api.batchAccept(book.id).then(() => { setOverlayVersion((v) => v + 1); onRefresh(); })} disabled={counts.pending === 0}>
              <CheckCheck className="w-3.5 h-3.5" /> 批量采纳
            </Button>
          )}
          <a
            href={api.exportUrl(book.id, "revised")}
            onClick={() => showNotice("正在导出留痕稿（含 AI 已通过项 + 全部人工新增修改，原稿高亮+批注）")}
          >
            <Button size="sm"><Download className="w-3.5 h-3.5" /> 导出留痕稿</Button>
          </a>
          <a href={api.exportUrl(book.id, "revised_clean")}>
            <Button size="sm" variant="outline">导出净稿</Button>
          </a>
          <a href={api.exportUrl(book.id, "proofread_log")}>
            <Button size="sm" variant="outline">校对表</Button>
          </a>
          <a href={api.exportUrl(book.id, "provenance")}>
            <Button size="sm" variant="outline">溯源表</Button>
          </a>
          {rightMode === "clean" && (
            <Button size="sm" variant="ghost" onClick={handleCopyFullClean} title="复制全文净稿">
              <Copy className="w-3.5 h-3.5" />
            </Button>
          )}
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

      {/* 主体：左侧（上三态列表 + 下独立注释与人工新增区） | 右侧（原版 PDF 格式视图 / 原文标注视图） */}
      <div ref={splitContainerRef} className="flex flex-1 min-h-0 border border-border rounded-lg overflow-hidden bg-card">
        <div ref={leftColRef} style={{ width: `${leftWidthPct}%` }} className="flex flex-col min-h-0 shrink-0 bg-muted/10">
          {/* 上半：待审 / 已通过 / 已拒绝 */}
          <div style={{ height: `${listHeightPct}%` }} className="flex flex-col min-h-0">
            <div className="grid grid-cols-3 border-b border-border bg-muted/25 text-xs shrink-0">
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
                  {statusTab === "pending" ? "待审列表已清空" : "该分组暂无条目"}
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
                      onClick={() => selectIssue(iss, true)}
                      className={`w-full text-left px-3 py-2 transition-colors ${
                        activeIssue?.id === iss.id && !newDraft ? "bg-muted" : "hover:bg-muted/40"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground mb-0.5">
                        <span className="flex items-center gap-1.5 truncate">
                          <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${dotColor}`} />
                          {iss.category}
                          {iss.stage === "人工" && <span className="text-[10px] text-emerald-700 font-medium">人工</span>}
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

          <div
            onMouseDown={startVerticalDrag}
            onDoubleClick={() => setListHeightPct(50)}
            title="上下拖拽调整列表与注释区高度"
            className="h-1.5 bg-border/70 hover:bg-primary/40 cursor-row-resize shrink-0 transition-colors"
          />

          {/* 下半：独立批注详情 / 新增人工修改区（永不遮挡右侧正文） */}
          <div className="flex-1 overflow-y-auto p-3.5 bg-background space-y-2.5">
            {newDraft ? (
              <div className="space-y-2.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-emerald-700">
                    + 新增人工修改（第 {newDraft.page} 页 · 第 {newDraft.line_label} 行）
                  </span>
                  <button onClick={() => setNewDraft(null)} className="text-muted-foreground hover:text-foreground">
                    取消
                  </button>
                </div>
                <label className="block space-y-1 text-xs">
                  <span className="text-muted-foreground">原文（自动抓取，图片内错字可手填）</span>
                  <Input
                    className="h-8 text-xs"
                    value={newDraft.wrong_text}
                    onChange={(e) => setNewDraft({ ...newDraft, wrong_text: e.target.value })}
                  />
                </label>
                <label className="block space-y-1 text-xs">
                  <span className="text-muted-foreground">修改为（留空表示删除）</span>
                  <Input
                    className="h-8 text-xs"
                    value={newDraft.suggest_text}
                    onChange={(e) => setNewDraft({ ...newDraft, suggest_text: e.target.value })}
                  />
                </label>
                <label className="block space-y-1 text-xs">
                  <span className="text-muted-foreground">批注说明</span>
                  <Input
                    className="h-8 text-xs"
                    value={newDraft.reason}
                    onChange={(e) => setNewDraft({ ...newDraft, reason: e.target.value })}
                  />
                </label>
                <div className="flex items-center gap-2 pt-1">
                  <Button size="sm" onClick={handleSaveManualDraft}>
                    <Check className="w-3.5 h-3.5" /> 保存并加入留痕
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => setNewDraft(null)}>取消</Button>
                </div>
              </div>
            ) : activeIssue ? (
              <>
                <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
                  <span className="font-medium text-foreground">
                    【{activeIssue.category}】第 {activeIssue.page} 页 · 第 {activeIssue.line_label} 行
                  </span>
                  <button
                    onClick={() => jumpToIssueLocation(activeIssue)}
                    className="text-blue-600 hover:underline shrink-0"
                  >
                    定位页面
                  </button>
                </div>

                <div className="rounded-md bg-muted/40 p-2.5 text-xs space-y-1">
                  <div>
                    <span className="text-muted-foreground">原文：</span>
                    <span className="text-foreground font-medium">{activeIssue.wrong_text}</span>
                  </div>
                  {activeIssue.wrong_text !== activeIssue.suggest_text && (
                    <div>
                      <span className="text-muted-foreground">建议：</span>
                      <span className="text-emerald-700 font-semibold">
                        {activeIssue.status === "manual"
                          ? activeIssue.manual_text
                          : activeIssue.suggest_text || "（建议删除）"}
                      </span>
                    </div>
                  )}
                </div>

                <p className="text-xs text-muted-foreground leading-relaxed">{activeIssue.reason}</p>

                {activeIssue.source_url && (
                  <div className="text-xs border-l-2 border-border pl-2.5 space-y-1">
                    <a
                      href={activeIssue.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-blue-600 hover:underline font-medium"
                    >
                      {activeIssue.source_title || "点击核验官方原文"} <ExternalLink className="w-3 h-3" />
                    </a>
                    {activeIssue.source_excerpt && (
                      <p className="text-muted-foreground leading-relaxed">{activeIssue.source_excerpt}</p>
                    )}
                  </div>
                )}

                {manualMode && (
                  <div className="flex items-center gap-1.5 pt-1">
                    <Input
                      value={manualText}
                      onChange={(e) => setManualText(e.target.value)}
                      placeholder="输入自定义修改内容"
                      className="h-8 text-xs"
                    />
                    <Button size="sm" onClick={() => handleAction("manual")}>确认</Button>
                  </div>
                )}

                <div className="flex flex-wrap items-center gap-1.5 pt-1">
                  {activeIssue.status === "pending" ? (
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
                      {activeIssue.stage !== "人工" && (
                        <Button size="sm" variant="outline" onClick={() => handleAction("pending")}>
                          <RotateCcw className="w-3.5 h-3.5" /> 移回待审
                        </Button>
                      )}
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => {
                          setManualText(activeIssue.status === "manual" ? activeIssue.manual_text : activeIssue.suggest_text);
                          setManualMode(!manualMode);
                        }}
                      >
                        <Pencil className="w-3.5 h-3.5" /> 重改
                      </Button>
                      {activeIssue.stage === "人工" && (
                        <Button size="sm" variant="ghost" onClick={() => handleDeleteManualIssue(activeIssue.id)}>
                          <Trash2 className="w-3.5 h-3.5 text-red-600" /> 删除
                        </Button>
                      )}
                    </>
                  )}
                </div>

                {activeIssue.status === "pending" && (
                  <div className="flex items-center gap-3 text-xs text-muted-foreground pt-0.5">
                    <button onClick={() => handleAction("reject", "book")} className="hover:text-foreground hover:underline">
                      本书忽略此词
                    </button>
                    <button onClick={() => handleAction("reject", "global")} className="hover:text-foreground hover:underline">
                      全局放行
                    </button>
                  </div>
                )}
              </>
            ) : (
              <div className="h-full flex items-center justify-center text-xs text-muted-foreground text-center leading-relaxed">
                {isPdf
                  ? "点击右侧原版 PDF 的高亮框查看注释；或点顶部“框选新增修改”（也可按住 Shift 拖框）标注任意位置"
                  : "点击右侧正文高亮查看注释；或直接鼠标划选任意文字即可新增人工修改"}
              </div>
            )}
          </div>
        </div>

        {/* 左右拖拽拉宽手柄 */}
        <div
          onMouseDown={startHorizontalDrag}
          onDoubleClick={() => setLeftWidthPct(32)}
          title="左右拖拽调整批注区与正文阅读区宽度（双击复位）"
          className="w-1.5 bg-border/60 hover:bg-primary/40 cursor-col-resize shrink-0 transition-colors"
        />

        {/* 右侧主区：PDF 默认展示原版格式页面 + 高亮框；Word / 净稿展示连贯正文（支持划词新增人工修改） */}
        {isPdf && rightMode === "original" ? (
          <PdfOriginalViewer
            bookId={book.id}
            pageCount={book.page_count}
            zoomPct={zoomPct}
            annotateMode={annotateMode}
            activeIssue={activeIssue}
            overlayVersion={overlayVersion}
            targetPageTrigger={targetPageTrigger}
            onSelectIssueId={selectIssueById}
            onBoxDrawn={handlePdfBoxDrawn}
          />
        ) : (
          <div className="flex-1 overflow-y-auto px-8 py-6 bg-background min-w-0">
            <div className="max-w-3xl mx-auto space-y-4">
              {paragraphs.map((p, i) => {
                const showPageHeader = i === 0 || paragraphs[i - 1].page !== p.page;
                const isActivePara = activeIssue?.para_idx === p.idx;
                return (
                  <React.Fragment key={p.idx}>
                    {showPageHeader && (
                      <div className="flex items-center gap-3 pt-4 first:pt-0 text-[11px] text-muted-foreground select-none">
                        <span className="shrink-0">第 {p.page} 页</span>
                        <div className="h-px bg-border/70 flex-1" />
                      </div>
                    )}
                    <p
                      ref={(el) => { paraRefs.current[p.idx] = el; }}
                      onMouseUp={() => rightMode !== "clean" && handleTextSelectionInPara(p)}
                      style={{ fontSize: `${fontSize}px`, lineHeight: 1.9 }}
                      className={`text-foreground transition-colors rounded px-1.5 -mx-1.5 ${
                        isActivePara ? "bg-muted/45" : ""
                      }`}
                    >
                      {renderParagraphInline(p)}
                    </p>
                  </React.Fragment>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
