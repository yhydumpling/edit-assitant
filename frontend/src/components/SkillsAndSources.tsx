import React, { useEffect, useRef, useState } from "react";
import { Check, Globe, Plus, Save, Sparkles, Trash2, Upload } from "lucide-react";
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

export function SkillsAndSources({ activeBookId }: { activeBookId: number | null }) {
  // 1. Skills 维护与自进化
  const [skills, setSkills] = useState<{ name: string; description: string; content: string }[]>([]);
  const [activeSkillName, setActiveSkillName] = useState<string>("house-style");
  const [editorText, setEditorText] = useState("");
  const [skillMsg, setSkillMsg] = useState("");
  const [evolving, setEvolving] = useState(false);
  const [proposal, setProposal] = useState<{ summary: string; changes: string[]; updated_content: string } | null>(null);
  const reviewInputRef = useRef<HTMLInputElement>(null);

  // 2. 自定义权威检索网站库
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
    const cur = sk.find((s) => s.name === activeSkillName) || sk[0];
    if (cur) {
      setActiveSkillName(cur.name);
      setEditorText(cur.content);
    }
  };

  useEffect(() => { loadAll(); }, []);

  const switchSkill = (name: string) => {
    setActiveSkillName(name);
    setProposal(null);
    const found = skills.find((s) => s.name === name);
    setEditorText(found?.content || "");
  };

  const handleSaveSkill = async (contentOverride?: string) => {
    const txt = contentOverride ?? editorText;
    await api.saveSkill(activeSkillName, txt);
    setEditorText(txt);
    setProposal(null);
    setSkillMsg("Skill 已保存，下一次审校立即生效");
    setTimeout(() => setSkillMsg(""), 3000);
    const sk = await api.listSkills();
    setSkills(sk);
  };

  const handleUploadReviewDoc = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setEvolving(true);
    setProposal(null);
    setSkillMsg("正在解析审阅意见并提炼新规则...");
    try {
      const res = await api.learnSkillFromReview(activeSkillName, file);
      if (res.ok && res.updated_content) {
        setProposal({
          summary: res.summary || "已提炼审阅意见增量规则",
          changes: res.changes || [],
          updated_content: res.updated_content,
        });
        setSkillMsg("已生成更新预览，请核对后点击“确认应用”");
      } else {
        setSkillMsg(res.error || "提炼失败");
      }
    } finally {
      setEvolving(false);
      e.target.value = "";
    }
  };

  const handleLearnFromFeedback = async () => {
    setEvolving(true);
    setProposal(null);
    setSkillMsg("正在分析历史人工修改与拒绝记录，优化删减 Skill...");
    try {
      const res = await api.learnSkillFromFeedback(activeSkillName, activeBookId || 0);
      if (res.ok && res.updated_content) {
        setProposal({
          summary: res.summary || "已基于人工反馈优化 Skill",
          changes: res.changes || [],
          updated_content: res.updated_content,
        });
        setSkillMsg("已生成优化建议，请核对后点击“确认应用”");
      } else {
        setSkillMsg(res.error || "分析失败");
      }
    } finally {
      setEvolving(false);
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
    <div className="space-y-5 max-w-6xl">
      {/* 1. Skills 在线维护与持续进化 */}
      <Card className="p-5 space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold">社级编校 Skills 持续维护与进化</h3>
            <p className="text-xs text-muted-foreground">
              可直接手工删改规则，也可上传新审阅意见或从你的人工修改/拒改记录中自动提炼优化（先预览再确认保存）
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <input ref={reviewInputRef} type="file" accept=".pdf,.docx,.txt" className="hidden" onChange={handleUploadReviewDoc} />
            <Button size="sm" variant="outline" onClick={() => reviewInputRef.current?.click()} disabled={evolving}>
              <Upload className="w-3.5 h-3.5" /> 上传审阅意见更新 Skill
            </Button>
            <Button size="sm" variant="outline" onClick={handleLearnFromFeedback} disabled={evolving}>
              <Sparkles className="w-3.5 h-3.5" /> 从人工修改/拒改中优化
            </Button>
            <Button size="sm" onClick={() => handleSaveSkill()} disabled={evolving}>
              <Save className="w-3.5 h-3.5" /> 保存当前 Skill
            </Button>
          </div>
        </div>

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

        {skillMsg && <div className="text-xs px-3 py-1.5 rounded bg-muted border border-border">{skillMsg}</div>}

        {proposal && (
          <div className="rounded-md border border-emerald-300 bg-emerald-50/60 p-3.5 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-xs font-semibold text-emerald-900">优化建议预览：{proposal.summary}</div>
              <div className="flex items-center gap-2">
                <Button size="sm" onClick={() => handleSaveSkill(proposal.updated_content)}>
                  <Check className="w-3.5 h-3.5" /> 确认应用更新
                </Button>
                <Button size="sm" variant="outline" onClick={() => setProposal(null)}>放弃</Button>
              </div>
            </div>
            {proposal.changes.length > 0 && (
              <ul className="list-disc pl-4 text-xs text-emerald-900 space-y-0.5">
                {proposal.changes.map((c, idx) => <li key={idx}>{c}</li>)}
              </ul>
            )}
            <textarea
              rows={8}
              value={proposal.updated_content}
              onChange={(e) => setProposal({ ...proposal, updated_content: e.target.value })}
              className="w-full rounded-md border border-emerald-200 bg-background p-2.5 font-mono text-xs leading-relaxed"
            />
          </div>
        )}

        <textarea
          rows={12}
          value={editorText}
          onChange={(e) => setEditorText(e.target.value)}
          className="w-full rounded-md border border-border bg-background p-3 font-mono text-xs leading-relaxed resize-y focus:outline-none focus:ring-1 focus:ring-primary"
        />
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

        {/* 单条添加 */}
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
