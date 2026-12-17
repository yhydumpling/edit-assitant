import React, { useEffect, useRef, useState } from "react";
import { ArrowUpCircle, BookOpen, FileSpreadsheet, PanelLeftClose, PanelLeftOpen, Settings, Upload } from "lucide-react";
import { api, Book, IssueRow, ParagraphRow } from "@/lib/api";
import { BookProfileForm } from "@/components/BookProfileForm";
import { ProofreadPane } from "@/components/ProofreadPane";
import { WhitelistSettings } from "@/components/WhitelistSettings";
import { Button } from "@/components/ui/primitives";

export default function App() {
  const [books, setBooks] = useState<Book[]>([]);
  const [activeBookId, setActiveBookId] = useState<number | null>(null);
  const [detail, setDetail] = useState<{ book: Book; paragraphs: ParagraphRow[]; issues: IssueRow[] } | null>(null);
  const [tab, setTab] = useState<"proofread" | "forms" | "settings">("proofread");
  const [uploading, setUploading] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [sidebarWidth, setSidebarWidth] = useState(236);
  const [updateInfo, setUpdateInfo] = useState<any>(null);
  const [updating, setUpdating] = useState(false);
  const [updateMsg, setUpdateMsg] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  const loadBooks = async () => {
    const list = await api.listBooks();
    setBooks(list);
    if (!activeBookId && list.length > 0) setActiveBookId(list[0].id);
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
    setUpdateMsg("正在下载并升级，请稍候...");
    try {
      const res = await api.applyUpdate(updateInfo.download_url, updateInfo.latest_version);
      if (res.ok) {
        setUpdateMsg(res.message || "更新中，即将自动刷新...");
        setTimeout(() => window.location.reload(), 6500);
      } else {
        setUpdateMsg(res.error || "更新失败");
        setUpdating(false);
      }
    } catch (e: any) {
      setUpdateMsg(e?.message || "更新请求失败");
      setUpdating(false);
    }
  };

  useEffect(() => {
    loadBooks();
    api.checkUpdate().then(setUpdateInfo).catch(() => {});
  }, []);
  useEffect(() => { if (activeBookId) loadDetail(activeBookId); }, [activeBookId]);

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
      await loadBooks();
      setActiveBookId(created.id);
      setTab("proofread");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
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
              <Upload className="w-3.5 h-3.5" /> {uploading ? "解析中..." : "上传书稿 (PDF/Word)"}
            </Button>

            <nav className="space-y-0.5">
              {[
                ["proofread", "在线改稿", BookOpen],
                ["forms", "模板填表", FileSpreadsheet],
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
              <div className="text-xs text-muted-foreground px-1">书稿</div>
              {books.map((b) => (
                <button
                  key={b.id}
                  onClick={() => setActiveBookId(b.id)}
                  className={`w-full text-left px-2.5 py-2 rounded-md text-xs transition-colors ${
                    activeBookId === b.id ? "bg-muted font-medium" : "text-muted-foreground hover:bg-muted/50"
                  }`}
                >
                  <div className="truncate text-foreground">{b.title}</div>
                  <div className="flex justify-between mt-0.5 text-[11px]">
                    <span>{b.file_type.toUpperCase()} · {b.page_count}页</span>
                    <span>{b.status === "running" ? `${b.done_chunks}/${b.total_chunks}` : b.status === "completed" ? "完成" : "就绪"}</span>
                  </div>
                </button>
              ))}
            </div>

            {/* 底部版本号与一键检查/自动更新 */}
            <div className="border-t border-border pt-2.5 space-y-1.5 text-xs">
              <div className="flex items-center justify-between text-muted-foreground">
                <span>{updateInfo?.current_version || "v0.4.0"}</span>
                <button onClick={handleCheckUpdate} disabled={updating} className="hover:text-foreground hover:underline">
                  检查更新
                </button>
              </div>
              {updateInfo?.has_update && (
                <Button size="sm" className="w-full" onClick={handleApplyUpdate} disabled={updating}>
                  <ArrowUpCircle className="w-3.5 h-3.5" />
                  {updating ? "正在升级..." : `一键升级到 ${updateInfo.latest_version}`}
                </Button>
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
          <button onClick={() => setTab("settings")} className={`p-1.5 rounded ${tab === "settings" ? "bg-primary text-primary-foreground" : "hover:bg-muted"}`} title="配置">
            <Settings className="w-4 h-4" />
          </button>
        </div>
      )}

      <main className="flex-1 p-5 overflow-y-auto min-w-0">
        {tab === "settings" ? (
          <WhitelistSettings />
        ) : !detail ? (
          <div className="h-full flex items-center justify-center text-sm text-muted-foreground">
            点击左侧“上传书稿 (PDF/Word)”开始审校
          </div>
        ) : tab === "proofread" ? (
          <ProofreadPane
            book={detail.book}
            paragraphs={detail.paragraphs}
            issues={detail.issues}
            onRefresh={() => loadDetail(detail.book.id)}
          />
        ) : (
          <BookProfileForm book={detail.book} onSaved={() => loadDetail(detail.book.id)} />
        )}
      </main>
    </div>
  );
}
