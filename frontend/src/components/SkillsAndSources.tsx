import React, { useEffect, useRef, useState } from "react";
import { Check, ChevronDown, ChevronRight, Globe, Plus, Send, Sparkles, Trash2, Upload } from "lucide-react";
import { api } from "@/lib/api";
import { Badge, Button, Card, Input } from "./ui/primitives";

const CATEGORY_OPTIONS = [
  ["all", "通用权威站"],
  ["leader_speech", "领导人讲话"],
  ["policy_doc", "政策文件"],
  ["law_statute", "法律法规"],
  ["party_history", "党史文献"],
  ["macro_stats", "统计数据"],
];

interface ChatMsg {
  role: "user" | "ai";
  text: string;
  changes?: string[];
  updated_content?: string;
}

export function SkillsAndSources({ activeBookId }: { activeBookId: number | null }) {
  const [skills, setSkills] = useState<{ name: string; description: string; content: string }[]>([]);
  const [activeSkillName, setActiveSkillName] = useState<string>("house-style");
  const [showCurrentRule, setShowCurrentRule] = useState(false);

  // 对话式修改 Skill 状态
  const [chatInput, setChatInput] = useState("");
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [pendingDraft, setPendingDraft] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const reviewInputRef = useRef<HTMLInputElement>(null);

  // 自定义权威检索网站库
  const [sources, setSources] = useState<any[]>([]);
  const [newName, setNewName] = useState("");
  const [newUrl, setNewUrl] = useState("");
  const [newCat, setNewCat] = useState("policy_doc");
  const [batchText, setBatchText] = useState("");
  const [showBatch, setShowBatch] = useState(false);
  const batchFileRef = useRef<HTMLInputElement>(null);

  const loadAll = async () => {
    const [sk, sr] = await Promise.all([api.listSkills(), api.listAuthoritySources()]);
    setSkills(sk);
    setSources(sr);
    if (!sk.some((s) => s.name === activeSkillName) && sk[0]) {
      setActiveSkillName(sk[0].name);
    }
  };

  useEffect(() => { loadAll(); }, []);

  const activeSkill = skills.find((s) => s.name === activeSkillName) || skills[0];

  const switchSkill = (name: string) => {
    setActiveSkillName(name);
    setMessages([]);
    setPendingDraft("");
  };

  const applyProposal = async (content: string) => {
    await api.saveSkill(activeSkillName, content);
    setPendingDraft("");
    const sk = await api.listSkills();
    setSkills(sk);
    setMessages((prev) => [...prev, { role: "ai", text: `已生效！\`${activeSkillName}\` 规范已更新，下一次审校自动按新规则执行。` }]);
  };

  const handleSendChat = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const text = chatInput.trim();
    if (!text || busy) return;
    setChatInput("");
    setMessages((prev) => [...prev, { role: "user", text }]);
    setBusy(true);
    try {
      const res = await api.chatEditSkill(activeSkillName, text, pendingDraft);
      if (res.ok && res.updated_content) {
        setPendingDraft(res.updated_content);
        setMessages((prev) => [
          ...prev,
          {
            role: "ai",
            text: res.summary || "已按你的要求整理好规则改动：",
            changes: res.changes || [],
            updated_content: res.updated_content,
          },
        ]);
      } else {
        setMessages((prev) => [...prev, { role: "ai", text: res.error || "未能生成修改方案，请重试。" }]);
      }
    } finally {
      setBusy(false);
    }
  };

  const handleUploadReviewDoc = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setMessages((prev) => [...prev, { role: "user", text: `上传审阅意见《${file.name}》，请提炼新增或优化规则` }]);
    setBusy(true);
    try {
      const res = await api.learnSkillFromReview(activeSkillName, file);
      if (res.ok && res.updated_content) {
        setPendingDraft(res.updated_content);
        setMessages((prev) => [
          ...prev,
          {
            role: "ai",
            text: res.summary || "已从审阅意见提炼出以下改动：",
            changes: res.changes || [],
            updated_content: res.updated_content,
          },
        ]);
      } else {
        setMessages((prev) => [...prev, { role: "ai", text: res.error || "提炼失败" }]);
      }
    } finally {
      setBusy(false);
      e.target.value = "";
    }
  };

  const handleLearnFromFeedback = async () => {
    setMessages((prev) => [...prev, { role: "user", text: "请结合我的人工修改与拒改记录，帮我补漏并删减误报规则" }]);
    setBusy(true);
    try {
      const res = await api.learnSkillFromFeedback(activeSkillName, activeBookId || 0);
      if (res.ok && res.updated_content) {
        setPendingDraft(res.updated_content);
        setMessages((prev) => [
          ...prev,
          {
            role: "ai",
            text: res.summary || "已结合你的实际编校反馈整理好优化建议：",
            changes: res.changes || [],
            updated_content: res.updated_content,
          },
        ]);
      } else {
        setMessages((prev) => [...prev, { role: "ai", text: res.error || "分析失败" }]);
      }
    } finally {
      setBusy(false);
    }
  };

  const handleAddSource = async () => {
    if (!newUrl.trim()) return;
    const updated = await api.addAuthoritySource({
      name: newName.trim(),
      search_url: newUrl.trim(),
      category: newCat,
      priority: sources.length + 1,
    });
    setSources(updated);
    setNewName("");
    setNewUrl("");
  };

  const handleBatchImport = async (file?: File | null) => {
    if (!batchText.trim() && !file) return;
    const updated = await api.importAuthoritySources(batchText, file);
    setSources(updated);
    setBatchText("");
    setShowBatch(false);
  };

  return (
    <div className="space-y-5 max-w-5xl">
      {/* 1. 对话式 AI 维护 Skill（无需手改 Markdown） */}
      <Card className="p-5 space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold">与 AI 对话维护社级编校 Skill</h3>
            <p className="text-xs text-muted-foreground">
              直接用自然语言告诉 AI 要新增、修改或删减什么规则，或上传审阅意见 / 按人工修改记录自动优化
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <input ref={reviewInputRef} type="file" accept=".pdf,.docx,.txt" className="hidden" onChange={handleUploadReviewDoc} />
            <Button size="sm" variant="outline" onClick={() => reviewInputRef.current?.click()} disabled={busy}>
              <Upload className="w-3.5 h-3.5" /> 上传审阅意见提炼
            </Button>
            <Button size="sm" variant="outline" onClick={handleLearnFromFeedback} disabled={busy}>
              <Sparkles className="w-3.5 h-3.5" /> 按人工修改自动优化
            </Button>
          </div>
        </div>

        {/* 选择要维护的 Skill */}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-1.5">
            {skills.map((s) => (
              <button
                key={s.name}
                onClick={() => switchSkill(s.name)}
                className={`px-3 py-1 rounded-md text-xs font-medium border transition-colors ${
                  activeSkillName === s.name
                    ? "bg-primary text-primary-foreground border-primary"
                    : "bg-background border-border text-muted-foreground hover:text-foreground"
                }`}
              >
                {s.name}
              </button>
            ))}
          </div>

          <button
            onClick={() => setShowCurrentRule((v) => !v)}
            className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
          >
            {showCurrentRule ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
            {showCurrentRule ? "收起当前规则全文" : "查看当前规则内容（只读）"}
          </button>
        </div>

        {showCurrentRule && activeSkill && (
          <pre className="max-h-60 overflow-y-auto rounded-md border border-border bg-muted/25 p-3 text-xs whitespace-pre-wrap leading-relaxed text-foreground">
            {activeSkill.content}
          </pre>
        )}

        {/* 对话记录区 */}
        <div className="rounded-md border border-border bg-muted/15 p-3.5 space-y-3 min-h-[180px] max-h-[380px] overflow-y-auto">
          {messages.length === 0 ? (
            <div className="text-xs text-muted-foreground space-y-1.5 py-6 text-center">
              <p>直接告诉 AI 怎么改 <b className="text-foreground">{activeSkillName}</b>，例如：</p>
              <p>“把‘电脑→计算机’这条删掉，科普书允许用电脑”</p>
              <p>“新增一条：遇到‘一带一路’必须加双引号，不能简称”</p>
            </div>
          ) : (
            messages.map((m, idx) => (
              <div key={idx} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
                <div
                  className={`max-w-[85%] rounded-lg px-3.5 py-2.5 text-xs space-y-2 ${
                    m.role === "user"
                      ? "bg-primary text-primary-foreground"
                      : "bg-background border border-border text-foreground"
                  }`}
                >
                  <p className="leading-relaxed">{m.text}</p>
                  {m.changes && m.changes.length > 0 && (
                    <ul className="list-disc pl-4 space-y-0.5 text-muted-foreground">
                      {m.changes.map((c, i) => <li key={i}>{c}</li>)}
                    </ul>
                  )}
                  {m.updated_content && (
                    <div className="flex items-center gap-2 pt-1">
                      <Button size="sm" onClick={() => applyProposal(m.updated_content!)}>
                        <Check className="w-3.5 h-3.5" /> 确认应用到 {activeSkillName}
                      </Button>
                      <span className="text-[11px] text-muted-foreground">（不满意可继续发消息让 AI 调整）</span>
                    </div>
                  )}
                </div>
              </div>
            ))
          )}
          {busy && <div className="text-xs text-muted-foreground">AI 正在整理规则改动...</div>}
        </div>

        {/* 对话输入框 */}
        <form onSubmit={handleSendChat} className="flex items-center gap-2">
          <Input
            value={chatInput}
            onChange={(e) => setChatInput(e.target.value)}
            placeholder={`对 AI 说出要增删改的 ${activeSkillName} 规则，回车发送...`}
            disabled={busy}
          />
          <Button type="submit" size="sm" className="shrink-0 whitespace-nowrap" disabled={busy || !chatInput.trim()}>
            <Send className="w-3.5 h-3.5" /> 发送
          </Button>
        </form>
      </Card>

      {/* 2. 领导人讲话与政策权威网站库维护 */}
      <Card className="p-5 space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold flex items-center gap-1.5">
              <Globe className="w-4 h-4" /> 领导人讲话与政策权威网站库（核验优先查询）
            </h3>
            <p className="text-xs text-muted-foreground">
              核验权威用词时，系统优先从下方启用的网站检索，再叠加模型自身检索补充；支持手动添加或上传清单批量导入
            </p>
          </div>
          <div className="flex items-center gap-2">
            <input
              ref={batchFileRef}
              type="file"
              accept=".txt,.csv"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) handleBatchImport(f);
                e.target.value = "";
              }}
            />
            <Button size="sm" variant="outline" onClick={() => batchFileRef.current?.click()}>
              <Upload className="w-3.5 h-3.5" /> 上传网站清单 (.txt/.csv)
            </Button>
            <Button size="sm" variant="outline" onClick={() => setShowBatch((v) => !v)}>
              {showBatch ? "收起批量粘贴" : "批量粘贴导入"}
            </Button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-12 gap-2">
          <Input className="md:col-span-3 h-8 text-xs" placeholder="网站名称（如：教育部政策库）" value={newName} onChange={(e) => setNewName(e.target.value)} />
          <Input className="md:col-span-5 h-8 text-xs" placeholder="网址（如：https://www.moe.gov.cn/）" value={newUrl} onChange={(e) => setNewUrl(e.target.value)} />
          <select
            value={newCat}
            onChange={(e) => setNewCat(e.target.value)}
            className="md:col-span-2 h-8 rounded-md border border-border bg-background px-2 text-xs"
          >
            {CATEGORY_OPTIONS.map(([val, label]) => (
              <option key={val} value={val}>{label}</option>
            ))}
          </select>
          <Button size="sm" className="md:col-span-2" onClick={handleAddSource}>
            <Plus className="w-3.5 h-3.5" /> 添加网站
          </Button>
        </div>

        {showBatch && (
          <div className="space-y-2 p-3 rounded-md bg-muted/30 border border-border">
            <textarea
              rows={4}
              value={batchText}
              onChange={(e) => setBatchText(e.target.value)}
              placeholder={"每行一个网站，支持“名称,网址”或直接写网址：\n求是网,https://www.qstheory.cn/\nhttps://www.ndrc.gov.cn/"}
              className="w-full rounded-md border border-border bg-background p-2 text-xs"
            />
            <Button size="sm" onClick={() => handleBatchImport(null)}>确认批量导入</Button>
          </div>
        )}

        <div className="divide-y divide-border border border-border rounded-md">
          {sources.map((s) => (
            <div key={s.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-xs">
              <div className="flex items-center gap-2.5 min-w-0">
                <input
                  type="checkbox"
                  checked={s.enabled ?? true}
                  onChange={() => api.toggleAuthoritySource(s.id).then(setSources)}
                />
                <span className={`font-medium ${s.enabled === false ? "line-through text-muted-foreground" : ""}`}>
                  {s.name}
                </span>
                <Badge variant="outline">{s.domain}</Badge>
                <a href={s.search_url.replace("{q}", "")} target="_blank" rel="noreferrer" className="text-blue-600 hover:underline truncate max-w-xs">
                  {s.search_url}
                </a>
              </div>
              <button
                onClick={() => api.deleteAuthoritySource(s.id).then(setSources)}
                className="text-muted-foreground hover:text-red-600"
                title="删除此网站"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
