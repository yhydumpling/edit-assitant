<div align="center">

# Editorial AI · 出版编校、权威核验与智能填表工作台

**面向出版社人文社科、经管专著与科普读物的轻量化 AI 编校桌面应用**
<br/>
原版 PDF 高亮审校 · 领导人讲话与政策在线权威核验 · 对话式进化 Skills · 任意 Word/Excel 模板自动填表 · Windows 解压即用

[![Release](https://img.shields.io/github/v/release/yhydumpling/edit-assitant?style=flat-square&color=18181b)](https://github.com/yhydumpling/edit-assitant/releases)
[![Platform](https://img.shields.io/badge/Platform-Windows%20x64%20(免安装绿色版)-2563eb?style=flat-square)](https://github.com/yhydumpling/edit-assitant/releases)
[![Backend](https://img.shields.io/badge/Backend-FastAPI%20%2B%20SQLite%20%2B%20PyMuPDF-059669?style=flat-square)](#架构与目录结构)
[![Frontend](https://img.shields.io/badge/Frontend-React%20%2B%20Tailwind%20%2B%20shadcn%2Fui-0f172a?style=flat-square)](#架构与目录结构)
[![Model](https://img.shields.io/badge/LLM-DeepSeek%20V4%20Flash-6366f1?style=flat-square)](#成本参考)

[✨ 核心功能](#-核心功能) · [📸 界面展示](#-界面展示) · [🚀 快速开始](#-快速开始免安装双击即用) · [📖 使用指南](#-使用指南) · [🧠 工作流架构](#-工作流与架构) · [🛠️ 开发者部署](#️-开发者源码运行与打包)

</div>

---

## ✨ 核心功能

| 模块 | 解决的真实编校痛点 | 核心能力 |
| :--- | :--- | :--- |
| **📄 原版 PDF 视图与人工自由批注** | 纯文本抽取会丢版面、断行割裂；AI 难免有漏查处 | 右侧直接以 **100% 原版书页**渲染展示 PDF（完整保留竖排标题、公式、插图与版式），问题原地高亮；点击高亮在左侧独立批注区查看详情，**绝不遮挡正文**；支持 **PDF 框选 / Word 划词**直接打开大文本框编辑任意非 AI 检出区域（甚至插图内错字）。 |
| **🏛️ 权威表述在线核验** | 领导人讲话、政策文件、法规条文、机构名称与年份极易出错 | 优先从**用户可自主维护的权威网站库**（预置人民网《习近平系列重要讲话数据库》`jhsjk.people.cn`、中国政府网政策库、国家法律法规库、共产党员网、党史文献研究院、国家统计局）定向查找用词，再叠加模型检索复核与《历次机构改革年份沿革表》精准校验。 |
| **🧠 社级编校规范与全书体检** | 通用模型不懂出版细则（如《现汉》首选词、汉阿混用、全书前后统一） | 内置从真实资深审读意见沉淀的 4 份标准 `SKILL.md` 规范（与 `dsh` 兼容），覆盖《现汉》《辞海》首选词、禁用旧称俗称、法律首次出现全称、数字与部队番号、社级十条导向红线、全书用词前后统一（如 `做出/作出`）及跨百页整句/大段重复检测。 |
| **💬 对话式 AI 进化 Skills** | 编辑不懂代码，不愿手改配置文件 | 无需手改 Markdown——直接用自然语言跟 AI 说“把某条删掉/新增某某规范”，或**上传新审阅意见文档**、**基于人工修改与拒改记录**自动提炼增删清单，一键确认生效。 |
| **✏️ 极简留痕导出 & 双级免打扰** | 多轮校次反复报错烦人；留痕稿批注杂乱 | 左侧拆为 **`待审 / 已通过 / 已拒绝`** 三态分组；点“否”自动记入上下文指纹（换页重传不再报）并可升为本书/全局白名单；导出留痕稿在原稿上做精准高亮 + 极简 `原：… / 改：…` 注释（完整包含人工新增修改），同时支持一键导出改后净稿。 |
| **📊 任意空白模板自动填表** | 出版社审批单、送检单、编审记录种类繁多、重复抄写耗时 | 支持随时上传**任意空白 Word / Excel 模板**（可选附填好样表模仿口径），自动扫描待填槽位并结合当前书稿与改稿记录智能填充，在线微调后按原样板格式 100% 保真导出；内置“一书一档”主卡自动核算印张、单印张定价与编校费。 |
| **⚡ 免依赖发行 & 内置一键升级** | 办公电脑无 Python/Node 环境，手动下新版麻烦 | 打包为免安装绿色版 `Editorial-AI-win64.zip`，**无需 Docker、无需 Python/Node**，普通 16GB 纯 CPU 办公电脑流畅运行；左下角内置**实时进度条一键检查更新与自动重启升级**，升级过程 100% 保留本地书稿、API Key 与白名单。 |

---

## 📸 界面展示

### 1. 原版 PDF 高亮审校与独立批注工作台
> 左侧按 **待审 / 已通过 / 已拒绝** 分组，下方为不遮挡正文的独立注释与人工直接编辑区；右侧原样呈现书稿版面与红/黄/绿三态高亮叠层，各分区均可自由拖拽拉宽与缩放。

![原版 PDF 高亮审校工作台](docs/screenshots/01-proofread.png)

### 2. 任意空白 Word / Excel 模板自动填表与“一书一档”
> 支持随传随填任意新表格（可附填好样表作风格参考），同时自动复用书目主档案并核算印张、单印张定价与每页字数。

![通用模板自动填表与一书一档](docs/screenshots/02-forms.png)

### 3. 对话式 AI 维护 Skills 与自定义权威网站库
> 用自然语言直接让 AI 增删改审校规则、上传新审阅意见提炼规范，或手动/批量导入单位常用的政策与讲话权威网站。

![对话式 AI 维护 Skill 与权威网站库](docs/screenshots/03-skills.png)

---

## 🚀 快速开始（免安装，双击即用）

普通编辑部使用者**无需安装 Python、Node.js 或任何依赖**：

1. 前往 [**Releases 页面**](https://github.com/yhydumpling/edit-assitant/releases) 下载最新的 `Editorial-AI-vX.X.X-win64.zip` 并解压到本地任意文件夹；
2. 双击文件夹里的 **`Editorial-AI.exe`**，程序会自动启动本地服务并弹出默认浏览器打开工作台；
   *(首次运行如遇 Windows SmartScreen 提示，点击“更多信息 → 仍要运行”即可)*
3. 点击左侧 **`白名单与配置`** → 填入你的 **DeepSeek API Key** → 点击 **`测试 API 连接`** 显示绿框成功并保存（自动持久化，下次启动免重填）；
4. 以后发新版本时，只需点击左下角 **`检查更新 → 一键升级`**，进度条走完自动重启即完成更新（书稿数据、API Key、白名单与自定义模板均保存在 `data\` 目录，升级不丢失）。

---

## 📖 使用指南

### 第一步：新建独立书稿工作区
- 点击左上角 **`新建书稿工作区`** 上传 `.pdf` / `.docx` / `.txt` 稿件。
- 每本书稿都是**完全独立的工作区**（互不覆盖，可在侧栏随时切换或单独删除），上传后自动按 9,000 字大切片 4 路并发启动审校，顶部实时显示进度与估算费用。

### 第二步：原版页面审校与人工补充修改
- **确认 AI 建议**：点击左侧 `待审` 条目或直接点击右侧原版 PDF 的高亮框，在左侧下方查看理由与官方出处链接，点击 **`是 / 否 / 手动`**；处理完自动移入 `已通过` 或 `已拒绝`。
- **防重复误报**：点 **`否`** 后本处自动记录上下文指纹（二校/三校重传不重复报），也可一键点 **`本书忽略此词`** 或 **`全局放行`**。
- **手动修改 AI 未查出的地方**：
  - **PDF 原版视图**：点顶部 **`框选新增修改`**（或按住 **`Shift`** 直接在书页上拖拽拉框），框住任意正文甚至插图错字，左侧下方立刻给出大号多行文本框供直接修改并保存；
  - **Word / 文本视图**：鼠标直接划选任意文字即可在左侧直接编辑保存。

### 第三步：导出成果
- **`导出留痕稿`**：在原 PDF / Word 基础上精准高亮并添加极简 `原：… / 改：…` 注释（完整包含 AI 已通过项与全部人工修改，100% 保留原版面）；
- **`导出净稿`**：直接应用全部已通过修改输出干净成稿；
- 点击顶部文件夹图标可直接打开本地备份目录 `data\exports\`。

### 第四步：任意模板智能填表 & 持续进化 Skills
- 切到 **`模板填表`**：上传任意空白 `.docx` / `.xlsx` 模板（可选附一份历史填好样表），系统自动扫描槽位并生成填写内容，核对微调后按原模板格式导出。
- 切到 **`Skills 与权威源`**：用自然语言让 AI 增删规则、上传最新审阅意见、按人工修改/拒改记录优化 Skill，或批量导入常用权威政策网站。

---

## 🧠 工作流与架构

```mermaid
flowchart LR
    A["上传 PDF / Word"] --> B["PyMuPDF / python-docx 解析<br/>(保留原页渲染 + 正负行号 + 跨行拼段)"]
    B --> C["本地极速预检线索<br/>(跨页重复 / 前后词频统一 / 机构年份表)"]
    C --> D["DeepSeek V4 Flash<br/>(Tool Calling + SKILL.md 交叉过滤误报<br/>9000字大切片 · 4路并发)"]
    D --> E["权威网站库优先路由核验<br/>(jhsjk / gov.cn / flk / 自维护官网)"]
    E --> F["原版 PDF 视图 + 独立批注工作台<br/>(待审/已通过/已拒绝 + 框选人工修改)"]
    F --> G["导出极简留痕稿 / 改后净稿"]
    F --> H["任意 Word/Excel 模板自动填表"]
    F -.->|"人工修改与拒改反馈"| I["对话式自进化 Skills"]
```

### 目录结构（低耦合模块化设计）
```text
edit-assitant/
├── skills/                     # 标准 SKILL.md 社级规范（与 dsh 兼容，对话式维护）
│   ├── house-style/SKILL.md        # 语言文字、数字标点、法律全称、译名
│   ├── ideology-redlines/SKILL.md  # 社级十条导向红线与政策措辞
│   ├── authority-verify/SKILL.md   # 权威表述严选抽取与核验口径
│   └── form-filling/SKILL.md       # 出版表单填写口径
├── knowledge/                  # 声明式 JSON 种子库（机构改革沿革表、权威网站库、词表）
├── templates/                  # 可选内置空白出版表单模板
├── backend/                    # Python 3.12 + FastAPI + 标准库 sqlite3（零 ORM）
│   ├── launcher.py                 # 绿色免安装版单端口启动器（自动弹浏览器）
│   ├── app/
│   │   ├── parsers/                # document.py (跨行拼段) + pdf_view.py (原页渲染/框选抓字)
│   │   ├── rules/l1_engine.py      # 跨页整句/大段重复、前后词频统一与本地线索
│   │   ├── verify/authority.py     # 自维护权威网站库优先路由 + Diff 核验
│   │   ├── llm/deepseek.py         # DeepSeek V4 Tool Calling + 高速省钱开关 + 成本核算
│   │   ├── pipeline/runner.py      # 9000字大切片 4 路并发流水线
│   │   ├── exporters/              # PDF/Word 原稿高亮+极简注释留痕导出、净稿导出
│   │   ├── forms/                  # 一书一档核算 + universal_filler.py 任意模板回填
│   │   ├── skills_manager.py       # 对话式维护 & 审阅意见/反馈自进化引擎
│   │   └── updater.py              # GitHub Release 流式进度条一键自动升级
│   └── tests/test_pipeline.py      # 核心解析、规则、导出与模板回填单测
├── frontend/                   # Vite + React + TypeScript + Tailwind CSS + shadcn/ui
├── scripts/build_release.ps1   # Windows 本地一键 PyInstaller 打包脚本
└── .github/workflows/release.yml # 推送 v* 标签自动构建并发布 GitHub Release
```

---

## 💰 成本参考

系统默认采用 **`deepseek-flash`（DeepSeek-V4.1-Flash）**，固定 Skills 前缀自动命中上下文缓存（约 1/50 价），并默认开启**高速省钱模式**（常规审校关闭冗余思考）：

| 书稿规模 | 工作日高峰期预估 | 午休 (12:00–14:00) / 晚间 (18:00后) / 周末（自动 5 折） |
| :--- | :--- | :--- |
| 1 万字文章 / 单章 | 约 ¥0.06 ～ ¥0.10 | 约 ¥0.03 ～ ¥0.05 |
| 15～17 万字学术专著 | 约 ¥0.8 ～ ¥1.5 | **约 ¥0.4 ～ ¥0.8** |

> 顶部工具条会实时显示当前书稿的 AI 调用次数与估算人民币花费；可在设置中随时切换为 `deepseek-v4-pro` 或第三方 OpenAI 兼容接口。

---

## 🛠️ 开发者源码运行与打包

> 环境要求：Python 3.11+、Node.js 20+（无需 Docker、无需独立显卡，普通办公电脑 CPU 即可流畅开发）。

```powershell
# 1. 克隆仓库并配置环境变量（可选，也可启动后在网页配置 Key）
git clone https://github.com/yhydumpling/edit-assitant.git
cd edit-assitant
copy .env.example .env

# 2. 初始化后端并运行核心单测
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python tests\test_pipeline.py -v

# 3. 初始化前端
cd ..\frontend
npm install

# 4. 启动开发服务（或直接双击根目录 start.bat）
# 后端: http://127.0.0.1:8000 | 前端: http://127.0.0.1:5173
```

### 发布新版绿色 Release
- **自动云端构建（推荐）**：推送带 `v` 前缀的版本标签（如 `git tag v0.7.1 && git push origin v0.7.1`），GitHub Actions 将自动编译打包并发布至 Releases；
- **本机手动打包**：在仓库根目录运行 `.\scripts\build_release.ps1 -Version v0.7.0`，产物位于 `dist-release\`。

开发与代码风格遵循 [CONTRIBUTING.md](CONTRIBUTING.md)（Ponytail 低耦合、零冗余抽象、易维护原则）。
