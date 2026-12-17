export interface Book {
  id: number;
  title: string;
  filename: string;
  file_type: string;
  status: string;
  total_chunks: number;
  done_chunks: number;
  page_count: number;
  char_count: number;
  api_calls?: number;
  total_tokens?: number;
  est_cost_rmb?: number;
  last_error?: string;
  profile: Record<string, any>;
  metrics?: Record<string, any>;
  created_at: string;
}

export interface ParagraphRow {
  id: number;
  idx: number;
  page: number;
  line_no: number;
  rev_line_no: number;
  line_label: string;
  text: string;
}

export interface IssueRow {
  id: number;
  para_idx: number;
  page: number;
  line_label: string;
  category: string;
  severity: "high" | "review";
  wrong_text: string;
  suggest_text: string;
  reason: string;
  stage: string;
  source_url: string;
  source_title: string;
  source_excerpt: string;
  diff_html: string;
  status: "pending" | "accepted" | "rejected" | "manual";
  manual_text: string;
  bbox_json?: string;
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export const api = {
  listBooks: () => request<Book[]>("/api/books"),
  getBook: (id: number) =>
    request<{ book: Book; paragraphs: ParagraphRow[]; issues: IssueRow[]; provenance_logs: any[] }>(`/api/books/${id}`),
  uploadBook: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<Book>("/api/books/upload?auto_run=true", { method: "POST", body: fd });
  },
  actIssue: (id: number, action: string, manual_text = "", whitelist_scope = "") =>
    request<IssueRow>(`/api/issues/${id}/action`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, manual_text, whitelist_scope }),
    }),
  createManualIssue: (
    bookId: number,
    payload: {
      page: number;
      line_label: string;
      para_idx?: number;
      wrong_text: string;
      suggest_text: string;
      reason?: string;
      bbox?: number[] | null;
    }
  ) =>
    request<IssueRow>(`/api/books/${bookId}/issues/manual`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  deleteIssue: (id: number) => request<{ ok: boolean }>(`/api/issues/${id}`, { method: "DELETE" }),
  deleteBook: (id: number) => request<{ ok: boolean }>(`/api/books/${id}`, { method: "DELETE" }),
  listSkills: () => request<{ name: string; description: string; content: string }[]>("/api/skills"),
  saveSkill: (name: string, content: string) =>
    request<{ name: string; content: string }>(`/api/skills/${name}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content }),
    }),
  learnSkillFromReview: (skillName: string, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<{ ok: boolean; summary?: string; changes?: string[]; updated_content?: string; error?: string }>(
      `/api/skills/${skillName}/learn-review`,
      { method: "POST", body: fd }
    );
  },
  learnSkillFromFeedback: (skillName: string, bookId = 0) =>
    request<{ ok: boolean; summary?: string; changes?: string[]; updated_content?: string; error?: string }>(
      `/api/skills/${skillName}/learn-feedback?book_id=${bookId}`,
      { method: "POST" }
    ),
  chatEditSkill: (skillName: string, instruction: string, draft_content = "") =>
    request<{ ok: boolean; summary?: string; changes?: string[]; updated_content?: string; error?: string }>(
      `/api/skills/${skillName}/chat-edit`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ instruction, draft_content }),
      }
    ),
  getUpdateProgress: () =>
    request<{
      phase: "idle" | "downloading" | "extracting" | "restarting" | "error";
      percent: number;
      downloaded_mb: number;
      total_mb: number;
      message: string;
      error: string;
    }>("/api/update/progress"),
  listAuthoritySources: () => request<any[]>("/api/authority-sources"),
  addAuthoritySource: (body: Record<string, any>) =>
    request<any[]>("/api/authority-sources", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  importAuthoritySources: (text: string, file?: File | null) => {
    const fd = new FormData();
    if (text) fd.append("text", text);
    if (file) fd.append("file", file);
    return request<any[]>("/api/authority-sources/import", { method: "POST", body: fd });
  },
  toggleAuthoritySource: (id: string) => request<any[]>(`/api/authority-sources/${id}/toggle`, { method: "PUT" }),
  deleteAuthoritySource: (id: string) => request<any[]>(`/api/authority-sources/${id}`, { method: "DELETE" }),
  pdfPageImgUrl: (bookId: number, page: number, scale = 1.6) =>
    `/api/books/${bookId}/pdf/page/${page}?scale=${scale}`,
  getPdfOverlay: (bookId: number, page: number) =>
    request<{
      page: number;
      width: number;
      height: number;
      highlights: { issue_id: number; status: string; severity: string; category: string; stage: string; rects: number[][] }[];
    }>(`/api/books/${bookId}/pdf/page/${page}/overlay`),
  extractPdfRect: (bookId: number, page: number, rect: number[]) =>
    request<{ text: string; page: number; line_label: string; bbox: number[] }>(
      `/api/books/${bookId}/pdf/extract-rect`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ page, rect }),
      }
    ),
  batchAccept: (bookId: number) =>
    request<{ updated: number }>(`/api/books/${bookId}/batch-accept`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ severity: "high" }),
    }),
  updateProfile: (bookId: number, profile: Record<string, any>) =>
    request<Book>(`/api/books/${bookId}/profile`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(profile),
    }),
  getWhitelist: () => request<{ whitelist_terms: any[]; ignore_fingerprints: any[]; house_rules_count: number }>("/api/whitelist"),
  addWhitelist: (term: string, scope = "global") =>
    request("/api/whitelist", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ term, scope, book_id: 0 }),
    }),
  deleteWhitelist: (id: number) => request(`/api/whitelist/${id}`, { method: "DELETE" }),
  getSettings: () => request<Record<string, any>>("/api/settings"),
  saveSettings: (body: Record<string, any>) =>
    request<Record<string, any>>("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  testApi: () => request<{ ok: boolean; model?: string; latency_ms?: number; usage?: any; error?: string }>("/api/settings/test", { method: "POST" }),
  checkUpdate: () =>
    request<{
      ok: boolean;
      current_version: string;
      latest_version?: string;
      has_update?: boolean;
      release_url?: string;
      download_url?: string;
      is_frozen?: boolean;
      error?: string;
    }>("/api/update/check"),
  applyUpdate: (download_url: string, target_version: string) =>
    request<{ ok: boolean; message?: string; error?: string }>("/api/update/apply", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ download_url, target_version }),
    }),
  rerunBook: (bookId: number) => request<{ started: boolean }>(`/api/books/${bookId}/run`, { method: "POST" }),
  openExportsFolder: () => request<{ ok: boolean; exports_dir: string }>("/api/exports/open-folder", { method: "POST" }),
  exportUrl: (bookId: number, kind: string) => `/api/books/${bookId}/export/${kind}`,
  listTemplates: () => request<any[]>("/api/templates"),
  uploadTemplate: (template: File, example?: File | null, name = "") => {
    const fd = new FormData();
    fd.append("template", template);
    if (example) fd.append("example", example);
    if (name) fd.append("name", name);
    return request<any>("/api/templates/upload", { method: "POST", body: fd });
  },
  deleteTemplate: (id: number) => request(`/api/templates/${id}`, { method: "DELETE" }),
  fillTemplate: (bookId: number, templateId: number) =>
    request<{ template_id: number; template_name: string; file_type: string; slots: any[]; values: Record<string, string> }>(
      `/api/books/${bookId}/fill-template/${templateId}`,
      { method: "POST" }
    ),
  exportFilledTemplate: async (bookId: number, templateId: number, values: Record<string, string>, filename: string) => {
    const res = await fetch(`/api/books/${bookId}/export-filled/${templateId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ values }),
    });
    if (!res.ok) throw new Error(await res.text());
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  },
};
