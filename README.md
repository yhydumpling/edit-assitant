# Editorial AI — 出版编校、权威联网核验与自动填表工作台

面向出版社人文社科、经管专著与科普读物的本机轻量化 AI 编校系统（免 Docker，纯 CPU 办公电脑流畅运行）。

## 核心能力
- **四维三阶段流水线（L1 → L2 → L3）**：
  - `L1` 本机零成本规则机检（《现汉》首选词、禁用旧称/俗称/网络词、外文译名与间隔号、数字/刑期/学制/部队番号、法律法规首次出现全称、历史机构“原”字与年份冲突、全书术语与序号一致性）
  - `L2` `deepseek-flash` 原子声明抽取、去语境化与全书去重
  - `L3` 分类路由官方权威库核验（`jhsjk.people.cn`、`gov.cn/zhengce`、`flk.npc.gov.cn`、`12371.cn`、`dswxyjy.org.cn`、`stats.gov.cn`）+ `deepseek-flash` 缓存精校与字符级 Diff 裁决
- **上下分屏实时改稿工作台**（`React + Tailwind CSS + shadcn/ui`）：逐处 `是 / 否 / 手动`，下方实时高亮预览，双级“点否免打扰”记忆（上下文指纹 + 本书/全局放行词白名单）。
- **直接修改 + 保留审核痕迹导出**：
  - Word：原生 Track Changes 红线修订 + 批注依据
  - PDF：原位直改留痕与批注（支持 `BabelDOC` 盒内自适应重排适配器 + `PyMuPDF` 留痕兜底）
  - 归档台账：一键导出《校对工作记录表》（含 `页 | 顺/倒数行号 | 误 | 正`）与《涉政与权威表述核查溯源清单》
- **一书一档与自动填表**：录入/提取一次书目档案，自动核算印张、单印张定价与编校费，回填 5 套社级 Word/Excel 出版表格。

## 模块结构（低耦合设计）
```text
editorial-ai/
├── knowledge/          # 纯 JSON 规则、机构沿革表、导向红线与审读案例（改规则免改代码）
├── templates/          # 放置出版社空白 Word/Excel 表单模板
├── backend/
│   ├── app/
│   │   ├── config.py           # 单一配置（默认 deepseek-flash，可一键切换 deepseek-v4-pro）
│   │   ├── db.py               # 标准库 sqlite3（零 ORM）
│   │   ├── parsers/document.py # PDF(含页码与正负行号) & Word 统一解析
│   │   ├── rules/l1_engine.py  # L1 零成本规则与一致性引擎
│   │   ├── verify/authority.py # L2/L3 权威声明路由核验与证据快照
│   │   ├── llm/deepseek.py     # DeepSeek V4 Flash 客户端（含无 Key 演示模式）
│   │   ├── pipeline/runner.py  # L1→L2→L3 异步分章串联调度
│   │   ├── exporters/          # Word/PDF 留痕导出 + 校对记录表 + 核查溯源清单
│   │   ├── forms/book_forms.py # 一书一档与 Word/Excel 自动填表
│   │   └── main.py             # FastAPI 薄路由入口
│   └── tests/test_pipeline.py  # 核心模块可运行测试
└── frontend/           # Vite + React + TypeScript + Tailwind CSS + shadcn/ui
```

## 直接使用（推荐：下载 Release 绿色免安装版）
无需安装 Python、Node.js 或任何依赖：
1. 打开右侧 **Releases**，下载最新的 `Editorial-AI-vX.X.X-win64.zip` 并解压；
2. 双击 **`Editorial-AI.exe`**，系统会自动在浏览器打开工作台；
3. 在左侧 **“白名单与配置”** 中填入你的 DeepSeek API Key（保存后自动持久生效），即可上传 PDF / Word 开始改稿、权威核验与任意模板填表。

> 开发者如需在本机手动打包 Release，运行 `.\scripts\build_release.ps1`；推送 `v*` 标签（如 `git tag v0.2.0 && git push origin v0.2.0`）会自动触发 GitHub Actions 构建并发布 Release。

## 开发者源码启动（Windows 本机）
1. 复制 `.env.example` 为 `.env`，填入 `DEEPSEEK_API_KEY`（未填也可直接以演示模式体验完整界面与 L1 规则引擎）。
2. 初始化后端虚拟环境（需 Python 3.11+）：
   ```powershell
   cd backend
   py -3.12 -m venv .venv
   .\.venv\Scripts\pip install -r requirements.txt
   ```
3. 初始化前端依赖（需 Node.js 20+）：
   ```powershell
   cd frontend
   npm install
   ```
4. 双击根目录 `start.bat`，浏览器打开 `http://localhost:5173`。
