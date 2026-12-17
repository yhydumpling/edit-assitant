import React, { useEffect, useRef, useState } from "react";
import { BookOpen, FileSpreadsheet, Settings, Upload } from "lucide-react";
import { api, Book, IssueRow, ParagraphRow } from "@/lib/api";
import { BookProfileForm } from "@/components/BookProfileForm";
import { ProofreadPane } from "@/components/ProofreadPane";
import { WhitelistSettings } from "@/components/WhitelistSettings";
import { Badge, Button } from "@/components/ui/primitives";

export default function App() {
  const [books, setBooks] = useState<Book[]>([]);
  const [activeBookId, setActiveBookId] = useState<number | null>(null);
  const [detail, setDetail] = useState<{ book: Book; paragraphs: ParagraphRow[]; issues: IssueRow[] } | null>(null);
  const [tab, setTab] = useState<"proofread" | "forms" | "settings">("proofread");
  const [uploading, setUploading] = useState(false);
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

  useEffect(() => { loadBooks(); }, []);
  useEffect(() => { if (activeBookId) loadDetail(activeBookId); }, [activeBookId]);

  // 边跑边审：运行中每 2.5 秒增量刷新结果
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

  return (
    <div className="min-h-screen flex bg-background text-foreground">
      {/* 左侧书目与导航边栏 */}
      <aside className="w-64 border-r border-border p-4 flex flex-col gap-4 shrink-0 bg-muted/20">
        <div>
          <h1 className="text-base font-bold tracking-tight">Editorial AI</h1>
          <p className="text-xs text-muted-foreground">出版编校 · 权威核验 · 自动填表</p>
        </div>

        <input ref={fileRef} type="file" accept=".pdf,.docx,.txt" className="hidden" onChange={handleUpload} />
        <Button onClick={() => fileRef.current?.click()} disabled={uploading} className="w-full">
          <Upload className="w-4 h-4" /> {uploading ? "解析中..." : "上传书稿 (PDF/Word)"}
        </Button>

        <nav className="space-y-1">
          {[
            ["proofread", "在线改稿与核验", BookOpen],
            ["forms", "一书一档与填表", FileSpreadsheet],
            ["settings", "白名单与系统配置", Settings],
          ].map(([key, label, Icon]: any) => (
            <button
              key={key}
              onClick={() => setTab(key)}
              className={`w-full flex items-center gap-2 px-3 py-2 rounded-md text-sm font-medium transition-colors ${
                tab === key ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:bg-muted hover:text-foreground"
              }`}
            >
              <Icon className="w-4 h-4" /> {label}
            </button>
          ))}
        </nav>

        <div className="border-t border-border pt-3 flex-1 overflow-y-auto space-y-1.5">
          <div className="text-xs font-medium text-muted-foreground px-1">书稿列表</div>
          {books.map((b) => (
            <button
              key={b.id}
              onClick={() => setActiveBookId(b.id)}
              className={`w-full text-left p-2 rounded-md border text-xs transition-colors ${
                activeBookId === b.id ? "border-primary bg-background" : "border-transparent hover:bg-muted"
              }`}
            >
              <div className="font-medium truncate">{b.title}</div>
              <div className="flex items-center justify-between mt-1 text-muted-foreground">
                <span>{b.file_type.toUpperCase()} · {b.page_count}页</span>
                <Badge variant={b.status === "completed" ? "success" : "warning"}>
                  {b.status === "running" ? `${b.done_chunks}/${b.total_chunks}` : b.status === "completed" ? "完成" : "就绪"}
                </Badge>
              </div>
            </button>
          ))}
        </div>
      </aside>

      {/* 主工作区 */}
      <main className="flex-1 p-5 overflow-y-auto">
        {tab === "settings" ? (
          <WhitelistSettings />
        ) : !detail ? (
          <div className="h-full flex flex-col items-center justify-center text-center space-y-3 py-24">
            <p className="text-sm text-muted-foreground">请点击左侧“上传书稿 (PDF/Word)”开始智能审校与权威核验</p>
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
