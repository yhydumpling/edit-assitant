import React, { useEffect, useRef, useState } from "react";
import {
  ArrowUpCircle,
  BookOpen,
  FileSpreadsheet,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { api, Book, IssueRow, ParagraphRow } from "@/lib/api";
import { BookProfileForm } from "@/components/BookProfileForm";
import { ProofreadPane } from "@/components/ProofreadPane";
import { SkillsAndSources } from "@/components/SkillsAndSources";
import { WhitelistSettings } from "@/components/WhitelistSettings";
import { Button } from "@/components/ui/primitives";

export default function App() {
  const [books, setBooks] = useState<Book[]>([]);
  const [activeBookId, setActiveBookId] = useState<number | null>(null);
  const [detail, setDetail] = useState<{ book: Book; paragraphs: ParagraphRow[]; issues: IssueRow[] } | null>(null);
  const [tab, setTab] = useState<"proofread" | "forms" | "skills" | "settings">("proofread");
  const [uploading, setUploading] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [sidebarWidth, setSidebarWidth] = useState(236);
  const [updateInfo, setUpdateInfo] = useState<any>(null);
  const [updating, setUpdating] = useState(false);
  const [updateProgress, setUpdateProgress] = useState<{ percent: number; message: string; phase: string } | null>(null);
  const [updateMsg, setUpdateMsg] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  const loadBooks = async (selectId?: number | null) => {
    const list = await api.listBooks();
    setBooks(list);
    if (selectId !== undefined) {
      setActiveBookId(selectId);
    } else if (!activeBookId && list.length > 0) {
      setActiveBookId(list[0].id);
    } else if (activeBookId && !list.some((b) => b.id === activeBookId)) {
      setActiveBookId(list[0]?.id ?? null);
    }
  };

  const loadDetail = async (id: number) => {
    const d = await api.getBook(id);
    setDetail(d);
  };

  const handleCheckUpdate = async () => {
    setUpdateMsg("检查中...");
    const res = await api.checkUpdate();
    setUpdateInfo(res);
    if (!res.ok) setUpdateMsg(res.error || "检查失败");
    else if (res.has_update) setUpdateMsg(`发现新版 ${res.latest_version}`);
    else setUpdateMsg(`已是最新 (${res.current_version})`);
  };

  const handleApplyUpdate = async () => {
    if (!updateInfo?.download_url || !updateInfo?.latest_version) return;
    setUpdating(true);
    setUpdateMsg("");
    setUpdateProgress({ percent: 1, message: "准备下载...", phase: "downloading" });
    try {
      const res = await api.applyUpdate(updateInfo.download_url, updateInfo.latest_version);
      if (!res.ok) {
        setUpdateMsg(res.error || "更新失败");
        setUpdateProgress(null);
        setUpdating(false);
        return;
      }

      // 每 500ms 轮询下载/解压进度，进入 restarting 后探测新版服务上线即自动刷新页面
      const timer = setInterval(async () => {
        try {
          const p = await api.getUpdateProgress();
          setUpdateProgress({ percent: p.percent, message: p.message, phase: p.phase });
          if (p.phase === "error") {
            clearInterval(timer);
            setUpdateMsg(p.error || "更新失败");
            setUpdating(false);
          } else if (p.phase === "restarting") {
            clearInterval(timer);
            const waitNew = setInterval(async () => {
              try {
                const h = await fetch("/api/health").then((r) => r.json());
                if (h?.ok && h.version === updateInfo.latest_version) {
                  clearInterval(waitNew);
                  window.location.reload();
                }
              } catch {
                // 新版启动中，继续等待重连
              }
            }, 1000);
          }
        } catch {
          // 替换瞬间旧进程已退出，等待新版重连刷新
          setUpdateProgress({ percent: 100, message: "新版重启中，即将自动刷新...", phase: "restarting" });
        }
      }, 500);
    } catch (e: any) {
      setUpdateMsg(e?.message || "更新请求失败");
      setUpdateProgress(null);
      setUpdating(false);
    }
  };

  useEffect(() => {
    loadBooks();
    api.checkUpdate().then(setUpdateInfo).catch(() => {});
  }, []);

  useEffect(() => {
    if (activeBookId) {
      loadDetail(activeBookId);
    } else {
      setDetail(null);
    }
  }, [activeBookId]);

  useEffect(() => {
    if (!detail || detail.book.status !== "running") return;
    const timer = setInterval(() => loadDetail(detail.book.id), 2500);
    return () => clearInterval(timer);
  }, [detail?.book.id, detail?.book.status]);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      const created = await api.uploadBook(file);
      await loadBooks(created.id);
      setTab("proofread");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const handleDeleteBook = async (e: React.MouseEvent, id: number, title: string) => {
    e.stopPropagation();
    if (!window.confirm(`确定删除书稿工作区《${title}》吗？（不会影响其他书稿）`)) return;
    await api.deleteBook(id);
    await loadBooks();
  };

  const startSidebarResize = (e: React.MouseEvent) => {
    e.preventDefault();
    const startX = e.clientX;
    const startW = sidebarWidth;
    const onMove = (ev: MouseEvent) => {
      setSidebarWidth(Math.max(180, Math.min(360, startW + (ev.clientX - startX))));
    };
    const onUp = () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  };

  return (
    <div className="h-screen flex bg-background text-foreground overflow-hidden">
      <input ref={fileRef} type="file" accept=".pdf,.docx,.txt" className="hidden" onChange={handleUpload} />

      {sidebarOpen ? (
        <>
          <aside style={{ width: `${sidebarWidth}px` }} className="p-3.5 flex flex-col gap-3 shrink-0 bg-muted/20">
            <div className="flex items-center justify-between">
              <span className="text-sm font-bold tracking-tight">Editorial AI</span>
              <button
                onClick={() => setSidebarOpen(false)}
                className="p-1 rounded hover:bg-muted text-muted-foreground"
                title="收起侧栏以扩大视野"
              >
                <PanelLeftClose className="w-4 h-4" />
              </button>
            </div>

            <Button size="sm" onClick={() => fileRef.current?.click()} disabled={uploading} className="w-full">
              <Upload className="w-3.5 h-3.5" /> {uploading ? "解析中..." : "新建书稿工作区"}
            </Button>

            <nav className="space-y-0.5">
              {[
                ["proofread", "在线改稿", BookOpen],
                ["forms", "模板填表", FileSpreadsheet],
                ["skills", "Skills 与权威源", Sparkles],
                ["settings", "白名单与配置", Settings],
              ].map(([key, label, Icon]: any) => (
                <button
                  key={key}
                  onClick={() => setTab(key)}
                  className={`w-full flex items-center gap-2 px-2.5 py-1.5 rounded-md text-xs font-medium transition-colors ${
                    tab === key ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:bg-muted hover:text-foreground"
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" /> {label}
                </button>
              ))}
            </nav>

            <div className="border-t border-border pt-2.5 flex-1 overflow-y-auto space-y-1">
              <div className="text-xs text-muted-foreground px-1">独立书稿工作区（互不覆盖）</div>
              {books.map((b) => (
                <div
                  key={b.id}
                  onClick={() => {
                    setActiveBookId(b.id);
                    if (tab === "settings" || tab === "skills") setTab("proofread");
                  }}
                  className={`group flex items-start justify-between gap-1 px-2.5 py-2 rounded-md text-xs cursor-pointer transition-colors ${
                    activeBookId === b.id ? "bg-muted font-medium border border-border" : "text-muted-foreground hover:bg-muted/50"
                  }`}
                >
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-foreground">{b.title}</div>
                    <div className="flex justify-between mt-0.5 text-[11px]">
                      <span>{b.file_type.toUpperCase()} · {b.page_count}页</span>
                      <span>{b.status === "running" ? `${b.done_chunks}/${b.total_chunks}` : b.status === "completed" ? "完成" : "就绪"}</span>
                    </div>
                  </div>
                  <button
                    onClick={(e) => handleDeleteBook(e, b.id, b.title)}
                    title="删除该书稿工作区"
                    className="opacity-0 group-hover:opacity-100 p-0.5 text-muted-foreground hover:text-red-600 transition-opacity shrink-0"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>

            <div className="border-t border-border pt-2.5 space-y-1.5 text-xs">
              <div className="flex items-center justify-between text-muted-foreground">
                <span>{updateInfo?.current_version || "v0.7.0"}</span>
                <button onClick={handleCheckUpdate} disabled={updating} className="hover:text-foreground hover:underline">
                  检查更新
                </button>
              </div>
              {updateInfo?.has_update && !updating && (
                <Button size="sm" className="w-full" onClick={handleApplyUpdate}>
                  <ArrowUpCircle className="w-3.5 h-3.5" /> 一键升级到 {updateInfo.latest_version}
                </Button>
              )}
              {updateProgress && (
                <div className="space-y-1">
                  <div className="flex justify-between text-[11px] text-muted-foreground">
                    <span className="truncate">{updateProgress.message}</span>
                    <span className="tabular-nums shrink-0 ml-1">{updateProgress.percent}%</span>
                  </div>
                  <div className="w-full h-1.5 bg-muted rounded-full overflow-hidden">
                    <div
                      style={{ width: `${updateProgress.percent}%` }}
                      className="h-full bg-primary transition-all duration-300"
                    />
                  </div>
                </div>
              )}
              {updateMsg && <div className="text-[11px] text-muted-foreground leading-snug">{updateMsg}</div>}
            </div>
          </aside>
          <div
            onMouseDown={startSidebarResize}
            title="拖拽调整侧栏宽度"
            className="w-1 bg-border/60 hover:bg-primary/40 cursor-col-resize shrink-0 transition-colors"
          />
        </>
      ) : (
        <div className="w-10 border-r border-border flex flex-col items-center py-3 gap-3 bg-muted/20 shrink-0">
          <button onClick={() => setSidebarOpen(true)} className="p-1.5 rounded hover:bg-muted" title="展开侧栏">
            <PanelLeftOpen className="w-4 h-4" />
          </button>
          <button onClick={() => setTab("proofread")} className={`p-1.5 rounded ${tab === "proofread" ? "bg-primary text-primary-foreground" : "hover:bg-muted"}`} title="在线改稿">
            <BookOpen className="w-4 h-4" />
          </button>
          <button onClick={() => setTab("forms")} className={`p-1.5 rounded ${tab === "forms" ? "bg-primary text-primary-foreground" : "hover:bg-muted"}`} title="模板填表">
            <FileSpreadsheet className="w-4 h-4" />
          </button>
          <button onClick={() => setTab("skills")} className={`p-1.5 rounded ${tab === "skills" ? "bg-primary text-primary-foreground" : "hover:bg-muted"}`} title="Skills 与权威源">
            <Sparkles className="w-4 h-4" />
          </button>
          <button onClick={() => setTab("settings")} className={`p-1.5 rounded ${tab === "settings" ? "bg-primary text-primary-foreground" : "hover:bg-muted"}`} title="配置">
            <Settings className="w-4 h-4" />
          </button>
        </div>
      )}

      <main className="flex-1 p-5 overflow-y-auto min-w-0">
        {tab === "settings" ? (
          <WhitelistSettings />
        ) : tab === "skills" ? (
          <SkillsAndSources activeBookId={activeBookId} />
        ) : !detail ? (
          <div className="h-full flex items-center justify-center text-sm text-muted-foreground">
            点击左侧“新建书稿工作区”上传 PDF / Word 开始审校（每本书稿相互独立）
          </div>
        ) : tab === "proofread" ? (
          <ProofreadPane
            key={detail.book.id}
            book={detail.book}
            paragraphs={detail.paragraphs}
            issues={detail.issues}
            onRefresh={() => loadDetail(detail.book.id)}
          />
        ) : (
          <BookProfileForm key={detail.book.id} book={detail.book} onSaved={() => loadDetail(detail.book.id)} />
        )}
      </main>
    </div>
  );
}
