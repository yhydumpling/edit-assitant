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
  exportUrl: (bookId: number, kind: string) => `/api/books/${bookId}/export/${kind}`,
};
