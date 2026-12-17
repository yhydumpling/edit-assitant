import React, { useState } from "react";
import { Download, Save } from "lucide-react";
import { api, Book } from "@/lib/api";
import { Badge, Button, Card, Input } from "./ui/primitives";

const FORM_LIST = [
  { key: "record_book_2024", label: "书稿编审过程记录表（2024版 Excel）" },
  { key: "proofread_log", label: "校对工作记录表（含正负行号 Word）" },
  { key: "extra_check_submit", label: "超检次图书送审单（Word）" },
  { key: "print_audit_ticket", label: "图书付印审核传票（Word）" },
  { key: "prepress_approval", label: "图书印前审批单表一+表二（Word）" },
];

export function BookProfileForm({ book, onSaved }: { book: Book; onSaved: () => void }) {
  const [form, setForm] = useState<Record<string, any>>(book.profile || {});
  const [saving, setSaving] = useState(false);

  const set = (k: string, v: any) => setForm((prev) => ({ ...prev, [k]: v }));

  const handleSave = async () => {
    setSaving(true);
    try {
      await api.updateProfile(book.id, form);
      onSaved();
    } finally {
      setSaving(false);
    }
  };

  const m = book.metrics || {};

  return (
    <div className="space-y-4">
      <Card className="p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <Badge variant="secondary">自动核算 · 印张：{m.sheets ?? "-"}</Badge>
          <Badge variant="secondary">单印张定价：{m.price_per_sheet ?? "-"} 元</Badge>
          <Badge variant="secondary">每页字数：{m.chars_per_page ?? "-"} 字</Badge>
          <Badge variant="outline">编辑费 {m.edit_fee ?? 0} / 复终校 {m.proof_fee ?? 0} / 排版 {m.typeset_fee ?? 0} 元</Badge>
        </div>
        <Button size="sm" onClick={handleSave} disabled={saving}>
          <Save className="w-3.5 h-3.5" /> {saving ? "保存中..." : "保存一书一档"}
        </Button>
      </Card>

      <Card className="p-5 grid grid-cols-1 md:grid-cols-3 gap-3 text-sm">
        {[
          ["title", "书名"], ["series_name", "丛书名"], ["topic_no", "选题号"],
          ["isbn", "书号 ISBN"], ["author", "著（译）者"], ["department", "部门"],
          ["editor", "策划/责任编辑"], ["exec_editor", "执行编辑"], ["second_reviewer", "复审"],
          ["final_reviewer", "终审"], ["proofreader", "责任校对"], ["edition", "版次"],
          ["total_pages", "总页数"], ["front_pages", "辅文页数"], ["format_fold", "开本（如32）"],
          ["char_k", "字数（千字）"], ["price", "定价（元）"], ["trim_size", "幅面（如140*209）"],
        ].map(([key, label]) => (
          <label key={key} className="space-y-1">
            <span className="text-xs text-muted-foreground">{label}</span>
            <Input value={form[key] ?? ""} onChange={(e) => set(key, e.target.value)} />
          </label>
        ))}

        {[
          ["author_bio", "作者简介"],
          ["book_intro", "内容简介"],
          ["selling_points", "特色及卖点"],
        ].map(([key, label]) => (
          <label key={key} className="md:col-span-3 space-y-1">
            <span className="text-xs text-muted-foreground">{label}</span>
            <textarea
              rows={2}
              value={form[key] ?? ""}
              onChange={(e) => set(key, e.target.value)}
              className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
            />
          </label>
        ))}
      </Card>

      <Card className="p-4 space-y-3">
        <div className="text-sm font-semibold">一键联动生成出版社标准表格（自动带入本次改稿记录）</div>
        <div className="flex flex-wrap gap-2">
          {FORM_LIST.map((f) => (
            <a key={f.key} href={api.exportUrl(book.id, f.key)}>
              <Button variant="outline" size="sm">
                <Download className="w-3.5 h-3.5" /> {f.label}
              </Button>
            </a>
          ))}
        </div>
      </Card>
    </div>
  );
}
