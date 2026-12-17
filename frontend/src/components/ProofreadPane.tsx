import React, { useMemo, useState } from "react";
import { Check, CheckCheck, Download, ExternalLink, Pencil, X } from "lucide-react";
import { api, Book, IssueRow, ParagraphRow } from "@/lib/api";
import { Badge, Button, Card, Input } from "./ui/primitives";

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

  const handleAction = async (action: string, whitelistScope = "") => {
    if (!activeIssue) return;
    await api.actIssue(activeIssue.id, action, action === "manual" ? manualText : "", whitelistScope);
    setManualMode(false);
    // 自动跳到下一条 pending 项
    const nextPending = filteredIssues.find((i) => i.id !== activeIssue.id && i.status === "pending");
    if (nextPending) setSelectedId(nextPending.id);
    onRefresh();
  };

  const handleBatchAccept = async () => {
    await api.batchAccept(book.id);
    onRefresh();
  };

  // 构建下方实时预览（应用当前段落所有已采纳/手动修改，并红删绿增高亮）
  const renderLivePreview = () => {
    if (!activePara) return <p className="text-sm text-muted-foreground">上传书稿后将在此实时显示修订效果。</p>;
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

    return <p className="text-base leading-8 text-foreground">{parts}</p>;
  };

  const acceptedCount = issues.filter((i) => i.status === "accepted" || i.status === "manual").length;
  const pendingCount = issues.filter((i) => i.status === "pending").length;

  return (
    <div className="flex flex-col gap-3 h-full">
      {/* 顶部工具栏：分类筛选 + 批量采纳 + 导出 */}
      <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-border">
        <div className="flex flex-wrap items-center gap-1.5">
          {categories.map((cat) => (
            <button
              key={cat}
              onClick={() => setCategoryFilter(cat)}
              className={`px-2.5 py-1 rounded-md text-xs font-medium transition-colors ${
                categoryFilter === cat ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground hover:text-foreground"
              }`}
            >
              {cat}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="outline">待审 {pendingCount} · 已采纳 {acceptedCount}</Badge>
          <Button size="sm" variant="outline" onClick={handleBatchAccept} disabled={pendingCount === 0}>
            <CheckCheck className="w-3.5 h-3.5" /> 一键采纳高置信硬错
          </Button>
          <a href={api.exportUrl(book.id, "revised")}>
            <Button size="sm"><Download className="w-3.5 h-3.5" /> 导出留痕稿</Button>
          </a>
          <a href={api.exportUrl(book.id, "proofread_log")}>
            <Button size="sm" variant="outline">校对记录表</Button>
          </a>
          <a href={api.exportUrl(book.id, "provenance")}>
            <Button size="sm" variant="outline">权威溯源清单</Button>
          </a>
        </div>
      </div>

      {/* 主区域：左问题列表 + 右草图2上下实时工作台 */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 flex-1 min-h-0">
        {/* 左侧问题队列 */}
        <Card className="lg:col-span-4 p-2 overflow-y-auto max-h-[68vh] space-y-1.5">
          {filteredIssues.length === 0 ? (
            <p className="text-xs text-muted-foreground p-4 text-center">当前筛选条件下暂无待处理条目</p>
          ) : (
            filteredIssues.map((iss) => (
              <button
                key={iss.id}
                onClick={() => {
                  setSelectedId(iss.id);
                  setManualMode(false);
                  setManualText(iss.suggest_text);
                }}
                className={`w-full text-left p-2.5 rounded-md border transition-colors ${
                  activeIssue?.id === iss.id ? "border-primary bg-muted/60" : "border-transparent hover:bg-muted/40"
                }`}
              >
                <div className="flex items-center justify-between gap-1 mb-1">
                  <div className="flex items-center gap-1.5">
                    <Badge variant={iss.severity === "high" ? "danger" : "warning"}>{iss.category}</Badge>
                    <span className="text-xs text-muted-foreground">P{iss.page} · {iss.line_label}行</span>
                  </div>
                  <Badge variant={iss.status === "pending" ? "outline" : iss.status === "rejected" ? "secondary" : "success"}>
                    {iss.status === "pending" ? "待审" : iss.status === "rejected" ? "已否" : "已改"}
                  </Badge>
                </div>
                <div className="text-xs truncate">
                  <span className="line-through text-red-600 mr-1">{iss.wrong_text}</span>
                  <span className="text-emerald-700 font-medium">→ {iss.status === "manual" ? iss.manual_text : iss.suggest_text}</span>
                </div>
              </button>
            ))
          )}
        </Card>

        {/* 右侧：严格还原手绘草图 2 的上下实时确认工作台 */}
        <Card className="lg:col-span-8 flex flex-col overflow-hidden">
          {/* 上半区：原文定位 + 建议操作卡 */}
          <div className="p-5 space-y-4 flex-1">
            {activePara && (
              <>
                <div className="flex items-center justify-between">
                  <span className="text-xs text-muted-foreground">
                    原文定位 · 第 {activePara.page} 页 · 第 {activePara.line_label} 行
                  </span>
                  {activeIssue && <Badge variant="outline">{activeIssue.stage} 检出</Badge>}
                </div>

                <p className="text-base leading-8 text-foreground">
                  {activeIssue && activePara.text.includes(activeIssue.wrong_text) ? (
                    <>
                      {activePara.text.slice(0, activePara.text.indexOf(activeIssue.wrong_text))}
                      <mark className="px-1 py-0.5 rounded bg-amber-100 border border-amber-400 font-semibold">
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
              </>
            )}

            {activeIssue && (
              <div className="rounded-lg border border-border bg-muted/30 p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-sm">
                    <span className="font-semibold">建议改为：</span>
                    <span className="text-emerald-700 font-semibold">{activeIssue.suggest_text}</span>
                  </div>
                  {activeIssue.source_url && (
                    <a
                      href={activeIssue.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-xs text-blue-600 hover:underline"
                    >
                      {activeIssue.source_title || "查看官方权威原文"} <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                </div>

                <p className="text-xs text-muted-foreground leading-relaxed">{activeIssue.reason}</p>

                {activeIssue.source_excerpt && (
                  <div className="rounded bg-background border border-border p-2.5 text-xs space-y-1">
                    <div className="font-medium text-muted-foreground">官方原文摘录与逐字对比：</div>
                    <p className="text-foreground">{activeIssue.source_excerpt}</p>
                    <div dangerouslySetInnerHTML={{ __html: activeIssue.diff_html }} />
                  </div>
                )}

                {manualMode && (
                  <div className="flex items-center gap-2">
                    <Input
                      value={manualText}
                      onChange={(e) => setManualText(e.target.value)}
                      placeholder="输入自定义修改内容"
                    />
                    <Button size="sm" onClick={() => handleAction("manual")}>应用手动改</Button>
                  </div>
                )}

                <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                  <div className="flex items-center gap-2">
                    <Button size="sm" onClick={() => handleAction("accept")}>
                      <Check className="w-3.5 h-3.5" /> 是（采纳）
                    </Button>
                    <Button size="sm" variant="outline" onClick={() => handleAction("reject")}>
                      <X className="w-3.5 h-3.5" /> 否（本处不再提示）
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

                  <div className="flex items-center gap-1.5">
                    <Button size="sm" variant="ghost" onClick={() => handleAction("reject", "book")}>
                      本书忽略此词
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => handleAction("reject", "global")}>
                      全局放行
                    </Button>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* 中间红色实时分隔线（还原草图 2） */}
          <div className="flex items-center justify-between px-5 py-1.5 border-y border-red-200 bg-red-50/70">
            <span className="text-xs font-semibold text-red-600">实时预览 →</span>
            <span className="text-xs text-muted-foreground">上方确认后，下方即时同步改后留痕效果</span>
          </div>

          {/* 下半区：实时改后预览 */}
          <div className="p-5 bg-muted/20 min-h-[140px]">{renderLivePreview()}</div>
        </Card>
      </div>
    </div>
  );
}
