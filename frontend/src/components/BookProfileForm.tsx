import React, { useEffect, useRef, useState } from "react";
import { Download, Save, Sparkles, Trash2, Upload } from "lucide-react";
import { api, Book } from "@/lib/api";
import { Button, Card, Input } from "./ui/primitives";

const PRESET_FORMS = [
  { key: "record_book_2024", label: "编审过程记录表 (Excel)" },
  { key: "proofread_log", label: "校对工作记录表 (Word)" },
  { key: "extra_check_submit", label: "超检次图书送审单 (Word)" },
  { key: "print_audit_ticket", label: "图书付印审核传票 (Word)" },
  { key: "prepress_approval", label: "图书印前审批单 (Word)" },
];

export function BookProfileForm({ book, onSaved }: { book: Book; onSaved: () => void }) {
  const [form, setForm] = useState<Record<string, any>>(book.profile || {});
  const [saving, setSaving] = useState(false);

  // 通用自定义模板状态
  const [templates, setTemplates] = useState<any[]>([]);
  const [tplFile, setTplFile] = useState<File | null>(null);
  const [exFile, setExFile] = useState<File | null>(null);
  const [uploadingTpl, setUploadingTpl] = useState(false);
  const [fillingId, setFillingId] = useState<number | null>(null);
  const [activeFill, setActiveFill] = useState<{
    template_id: number;
    template_name: string;
    file_type: string;
    slots: any[];
    values: Record<string, string>;
  } | null>(null);

  const tplInputRef = useRef<HTMLInputElement>(null);
  const exInputRef = useRef<HTMLInputElement>(null);

  const loadTemplates = () => api.listTemplates().then(setTemplates);
  useEffect(() => { loadTemplates(); }, []);
  useEffect(() => { setForm(book.profile || {}); }, [book.id]);

  const set = (k: string, v: any) => setForm((prev) => ({ ...prev, [k]: v }));

  const handleSaveProfile = async () => {
    setSaving(true);
    try {
      await api.updateProfile(book.id, form);
      onSaved();
    } finally {
      setSaving(false);
    }
  };

  const handleUploadTemplate = async () => {
    if (!tplFile) return;
    setUploadingTpl(true);
    try {
      const created = await api.uploadTemplate(tplFile, exFile);
      setTplFile(null);
      setExFile(null);
      if (tplInputRef.current) tplInputRef.current.value = "";
      if (exInputRef.current) exInputRef.current.value = "";
      await loadTemplates();
      // 上传后直接触发智能填表
      await handleFillTemplate(created.id);
    } finally {
      setUploadingTpl(false);
    }
  };

  const handleFillTemplate = async (tid: number) => {
    setFillingId(tid);
    try {
      const res = await api.fillTemplate(book.id, tid);
      setActiveFill(res);
    } finally {
      setFillingId(null);
    }
  };

  const m = book.metrics || {};

  return (
    <div className="space-y-5 max-w-5xl">
      {/* 1. 通用任意模板上传与智能填表（放最顶部，随发随填） */}
      <Card className="p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold">上传任意空白模板自动填表（Word / Excel）</h3>
            <p className="text-xs text-muted-foreground">
              自动识别空白表槽位，结合当前书稿与改稿台账智能填充，支持在线微调后按原样板格式导出
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input ref={tplInputRef} type="file" accept=".docx,.xlsx" className="hidden" onChange={(e) => setTplFile(e.target.files?.[0] || null)} />
          <input ref={exInputRef} type="file" accept=".docx,.xlsx" className="hidden" onChange={(e) => setExFile(e.target.files?.[0] || null)} />

          <Button size="sm" variant="outline" onClick={() => tplInputRef.current?.click()}>
            <Upload className="w-3.5 h-3.5" /> {tplFile ? `模板：${tplFile.name}` : "选择空白模板 (.docx/.xlsx)"}
          </Button>
          <Button size="sm" variant="ghost" onClick={() => exInputRef.current?.click()}>
            {exFile ? `参考样表：${exFile.name}` : "+ 可选：附一份填好的样表"}
          </Button>
          <Button size="sm" onClick={handleUploadTemplate} disabled={!tplFile || uploadingTpl}>
            <Sparkles className="w-3.5 h-3.5" /> {uploadingTpl ? "识别并填写中..." : "上传并一键填表"}
          </Button>
        </div>

        {/* 已上传的自定义模板快捷列表 */}
        {templates.length > 0 && (
          <div className="flex flex-wrap gap-2 pt-1 border-t border-border">
            {templates.map((t) => (
              <div key={t.id} className="inline-flex items-center gap-1 border border-border rounded-md px-2 py-1 text-xs">
                <button
                  onClick={() => handleFillTemplate(t.id)}
                  disabled={fillingId === t.id}
                  className="hover:underline font-medium"
                >
                  {fillingId === t.id ? "填写中..." : `${t.name}.${t.file_type} (${t.slots.length}项)`}
                </button>
                <button onClick={() => api.deleteTemplate(t.id).then(loadTemplates)} className="text-muted-foreground hover:text-red-600 ml-1">
                  <Trash2 className="w-3 h-3" />
                </button>
              </div>
            ))}
          </div>
        )}

        {/* 在线微调已填槽位 + 原格式导出 */}
        {activeFill && (
          <div className="border-t border-border pt-3 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold">
                待核对导出：{activeFill.template_name}.{activeFill.file_type}（识别出 {activeFill.slots.length} 个填写位）
              </span>
              <Button
                size="sm"
                onClick={() =>
                  api.exportFilledTemplate(
                    book.id,
                    activeFill.template_id,
                    activeFill.values,
                    `${book.title}_${activeFill.template_name}_已填.${activeFill.file_type}`
                  )
                }
              >
                <Download className="w-3.5 h-3.5" /> 按原模板格式导出
              </Button>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 max-h-80 overflow-y-auto pr-1">
              {activeFill.slots.map((s) => (
                <label key={s.slot_id} className="space-y-1 text-xs">
                  <span className="text-muted-foreground block truncate" title={s.label}>{s.label}</span>
                  {(activeFill.values[s.slot_id] || "").length > 36 ? (
                    <textarea
                      rows={3}
                      value={activeFill.values[s.slot_id] || ""}
                      onChange={(e) =>
                        setActiveFill({
                          ...activeFill,
                          values: { ...activeFill.values, [s.slot_id]: e.target.value },
                        })
                      }
                      className="w-full rounded-md border border-border bg-background px-2.5 py-1.5 text-xs focus:outline-none focus:ring-1 focus:ring-primary"
                    />
                  ) : (
                    <Input
                      className="h-8 text-xs"
                      value={activeFill.values[s.slot_id] || ""}
                      onChange={(e) =>
                        setActiveFill({
                          ...activeFill,
                          values: { ...activeFill.values, [s.slot_id]: e.target.value },
                        })
                      }
                    />
                  )}
                </label>
              ))}
            </div>
          </div>
        )}
      </Card>

      {/* 2. 一书一档主信息（填一次，所有模板自动复用） */}
      <Card className="p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="text-xs text-muted-foreground space-x-3">
            <span className="font-semibold text-foreground text-sm">一书一档（复用档案）</span>
            <span>印张 <b>{m.sheets ?? "-"}</b></span>
            <span>单印张 <b>{m.price_per_sheet ?? "-"}</b> 元</span>
            <span>每页 <b>{m.chars_per_page ?? "-"}</b> 字</span>
          </div>
          <Button size="sm" variant="outline" onClick={handleSaveProfile} disabled={saving}>
            <Save className="w-3.5 h-3.5" /> {saving ? "保存中..." : "保存档案"}
          </Button>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5">
          {[
            ["title", "书名"], ["series_name", "丛书名"], ["topic_no", "选题号"], ["isbn", "书号 ISBN"],
            ["author", "著（译）者"], ["department", "部门"], ["editor", "责任编辑"], ["exec_editor", "执行编辑"],
            ["second_reviewer", "复审"], ["final_reviewer", "终审"], ["proofreader", "责任校对"], ["edition", "版次"],
            ["total_pages", "总页数"], ["format_fold", "开本"], ["char_k", "千字数"], ["price", "定价（元）"],
          ].map(([key, label]) => (
            <label key={key} className="space-y-1">
              <span className="text-xs text-muted-foreground">{label}</span>
              <Input className="h-8 text-xs" value={form[key] ?? ""} onChange={(e) => set(key, e.target.value)} />
            </label>
          ))}
        </div>

        <div className="flex flex-wrap gap-1.5 pt-2 border-t border-border">
          <span className="text-xs text-muted-foreground self-center mr-1">社级内置快捷表：</span>
          {PRESET_FORMS.map((f) => (
            <a key={f.key} href={api.exportUrl(book.id, f.key)}>
              <Button variant="ghost" size="sm" className="border border-border/70">
                <Download className="w-3 h-3" /> {f.label}
              </Button>
            </a>
          ))}
        </div>
      </Card>
    </div>
  );
}
