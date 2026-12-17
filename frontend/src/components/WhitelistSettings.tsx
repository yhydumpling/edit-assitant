import React, { useEffect, useState } from "react";
import { PlugZap, Plus, Save, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { Badge, Button, Card, Input } from "./ui/primitives";

export function WhitelistSettings() {
  const [wl, setWl] = useState<{ whitelist_terms: any[]; ignore_fingerprints: any[]; house_rules_count: number }>({
    whitelist_terms: [],
    ignore_fingerprints: [],
    house_rules_count: 0,
  });
  const [newTerm, setNewTerm] = useState("");
  const [cfg, setCfg] = useState<Record<string, any>>({});
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [savedMsg, setSavedMsg] = useState("");
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{ ok: boolean; text: string } | null>(null);

  const load = async () => {
    const [w, s] = await Promise.all([api.getWhitelist(), api.getSettings()]);
    setWl(w);
    setCfg(s);
  };

  useEffect(() => { load(); }, []);

  const handleAddTerm = async () => {
    if (!newTerm.trim()) return;
    await api.addWhitelist(newTerm.trim(), "global");
    setNewTerm("");
    load();
  };

  const handleSaveCfg = async () => {
    const payload: Record<string, any> = {
      deepseek_base_url: cfg.deepseek_base_url,
      deepseek_model: cfg.deepseek_model,
      deepseek_pro_model: cfg.deepseek_pro_model,
      fast_no_thinking: cfg.fast_no_thinking,
      prefer_offpeak: cfg.prefer_offpeak,
      search_provider: cfg.search_provider,
      update_mirror: cfg.update_mirror,
    };
    if (apiKeyInput.trim()) payload.deepseek_api_key = apiKeyInput.trim();
    await api.saveSettings(payload);
    setApiKeyInput("");
    setSavedMsg("已保存并持久生效");
    setTimeout(() => setSavedMsg(""), 2500);
    await load();
  };

  const handleTestApi = async () => {
    // 若用户刚在框里输入了新 Key，先自动保存再测试
    if (apiKeyInput.trim()) {
      await handleSaveCfg();
    }
    setTesting(true);
    setTestResult(null);
    try {
      const res = await api.testApi();
      if (res.ok) {
        setTestResult({
          ok: true,
          text: `连接成功！模型 ${res.model} · 耗时 ${res.latency_ms}ms · Token ${res.usage?.total_tokens ?? "-"}`,
        });
      } else {
        setTestResult({ ok: false, text: `调用失败：${res.error}` });
      }
    } catch (e: any) {
      setTestResult({ ok: false, text: `请求异常：${e?.message || e}` });
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 max-w-5xl">
      <Card className="p-5 space-y-3.5">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold">DeepSeek API 与模型配置</h3>
          <Badge variant={cfg.is_offpeak_now ? "success" : "outline"}>
            {cfg.is_offpeak_now ? "当前闲时半价" : "当前高峰时段"}
          </Badge>
        </div>

        <label className="block space-y-1">
          <span className="text-xs text-muted-foreground">
            API Key（{cfg.has_api_key ? "已配置 · 已持久保存" : "未配置 · 仅运行 L1 本机规则"}）
          </span>
          <Input
            type="password"
            placeholder="填入 sk-... 后点“测试连接”即可验证"
            value={apiKeyInput}
            onChange={(e) => setApiKeyInput(e.target.value)}
          />
        </label>

        <label className="block space-y-1">
          <span className="text-xs text-muted-foreground">接口地址 Base URL（官方默认 https://api.deepseek.com）</span>
          <Input
            value={cfg.deepseek_base_url || "https://api.deepseek.com"}
            onChange={(e) => setCfg({ ...cfg, deepseek_base_url: e.target.value })}
          />
        </label>

        <div className="grid grid-cols-2 gap-3">
          <label className="space-y-1">
            <span className="text-xs text-muted-foreground">主力模型（默认 deepseek-flash）</span>
            <Input
              value={cfg.deepseek_model || "deepseek-flash"}
              onChange={(e) => setCfg({ ...cfg, deepseek_model: e.target.value })}
            />
          </label>
          <label className="space-y-1">
            <span className="text-xs text-muted-foreground">核验模型（可换 deepseek-v4-pro）</span>
            <Input
              value={cfg.deepseek_pro_model || "deepseek-flash"}
              onChange={(e) => setCfg({ ...cfg, deepseek_pro_model: e.target.value })}
            />
          </label>
        </div>

        <label className="flex items-center gap-2 text-xs text-foreground cursor-pointer select-none pt-0.5">
          <input
            type="checkbox"
            checked={cfg.fast_no_thinking ?? true}
            onChange={(e) => setCfg({ ...cfg, fast_no_thinking: e.target.checked })}
          />
          高速省钱模式（常规审校关闭冗余思考，提速约 2 倍、费用省约一半）
        </label>

        <label className="block space-y-1">
          <span className="text-xs text-muted-foreground">可选：GitHub 更新加速前缀（如直连慢可填镜像前缀，留空直连）</span>
          <Input
            placeholder="留空直连 GitHub（示例：https://gh-proxy.com/）"
            value={cfg.update_mirror || ""}
            onChange={(e) => setCfg({ ...cfg, update_mirror: e.target.value })}
          />
        </label>

        {testResult && (
          <div
            className={`text-xs px-3 py-2 rounded-md border ${
              testResult.ok
                ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                : "bg-red-50 border-red-200 text-red-700"
            }`}
          >
            {testResult.text}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
          <span className="text-xs text-emerald-700">{savedMsg}</span>
          <div className="flex items-center gap-2">
            <Button size="sm" variant="outline" onClick={handleTestApi} disabled={testing}>
              <PlugZap className="w-3.5 h-3.5" /> {testing ? "测试中..." : "测试 API 连接"}
            </Button>
            <Button size="sm" onClick={handleSaveCfg}>
              <Save className="w-3.5 h-3.5" /> 保存配置
            </Button>
          </div>
        </div>

        {cfg.exports_dir && (
          <div className="text-[11px] text-muted-foreground pt-2 border-t border-border break-all">
            本地导出备份目录：{cfg.exports_dir}
          </div>
        )}
      </Card>

      <Card className="p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold">双级“点否免打扰”放行白名单</h3>
          <Badge variant="outline">内置社级词条 {wl.house_rules_count} 条</Badge>
        </div>

        <div className="flex gap-2">
          <Input
            placeholder="新增全局放行词（如专有名词、作者惯用译名）"
            value={newTerm}
            onChange={(e) => setNewTerm(e.target.value)}
          />
          <Button size="sm" onClick={handleAddTerm}><Plus className="w-3.5 h-3.5" /> 添加</Button>
        </div>

        <div className="flex flex-wrap gap-2">
          {wl.whitelist_terms.map((t) => (
            <Badge key={t.id} variant="secondary" className="gap-1.5 py-1">
              {t.term} ({t.scope === "global" ? "全局" : `书#${t.book_id}`})
              <button onClick={() => api.deleteWhitelist(t.id).then(load)} className="hover:text-red-600">
                <Trash2 className="w-3 h-3" />
              </button>
            </Badge>
          ))}
          {wl.whitelist_terms.length === 0 && (
            <span className="text-xs text-muted-foreground">暂无手动放行词；审稿点击“否”后会自动记录上下文指纹。</span>
          )}
        </div>
      </Card>
    </div>
  );
}
