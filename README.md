<div align="center">

# b2b-outreach

**给 AI 编程助手用的 B2B 客户开发与 1688 找货 skill**

在你已登录的浏览器里找客户、写个性化开发信，每一条都由你在本地工作台批准后才发出；<br>
也能在 1688 按品类和价格找货，直接生成内部采购表和英文客户报价单。

[![Version](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fbaoweiwei12%2Fb2b-outreach%2Fmain%2Fplugin.json&query=%24.version&label=version&color=5e6ad2)](plugin.json)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Claude Code](https://img.shields.io/badge/Claude%20Code-plugin-d97757)](#claude-code)
[![Codex](https://img.shields.io/badge/Codex-plugin-black)](#codex)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-compatible-0a7ea4)](https://agentskills.io)

[功能](#功能) · [安装](#安装) · [快速开始](#快速开始) · [工作台](#工作台) · [1688 找货](#1688-找货与报价单) · [国际站询盘](#阿里国际站询盘) · [数据与隐私](#数据与隐私) · [开发](#开发)

</div>

---

## 功能

一个插件里有两个 skill，装一次两个都能用：

| Skill | 做什么 | 产出 |
|---|---|---|
| **b2b-outreach** | 从 Google Maps 和商家网站找客户，按产品线筛选、查重，为每家写一条以对方真实情况开头的私信或邮件，放到工作台等你批准；批准后由助手在你的浏览器里逐条发送并记录。也能接管阿里国际站后台的询盘回复和跟进 | 本地客户库、完整往来记录、到期跟进提醒、CSV 备份 |
| **1688-sourcing** | 在 1688 按品类和价格区间搜货，按真实批发价和店铺评分挑出 20–30 款，逐个核对价格阶梯、材质、尺寸、颜色 | `采购价-内部.xlsx`（内部用）和 `Quotation-<日期>.xlsx`（英文报价单，可直接发给客户） |

### 设计原则

这不是群发工具。它是按「每天十几条、每条都像手写」设计的：

- **每一条都由你批准。** 批准时会记下收件人、标题和正文的指纹，只有当天批准且之后没改过的消息才能发出去。命令行里故意没有批准命令，助手也不能替你点批准。
- **少量。** 每个渠道每天有上限，默认合计 15 条，写在产品线的 `campaign.md` 里，可以自己改。
- **不重复打扰。** 新客户按网站域名、Instagram、Facebook、LinkedIn、邮箱、电话、店名加城市查重；标成「勿再联系」后，这家不会再收到任何消息。
- **你的账号，你来登录。** 所有操作都在你已登录的浏览器里进行（你自己的 Chrome，或助手的内置浏览器）。助手不输入密码，不处理验证码，遇到平台警告就停下。
- **数据只在你电脑上。** 客户、草稿和发送记录存在本地 SQLite 里，工作台只监听 `127.0.0.1`。

### 工作流程

```mermaid
flowchart LR
    A["找客户<br/>Google Maps · 商家网站"] --> B["筛选、查重<br/>写入客户库"]
    B --> C["逐家写草稿<br/>按话术和开场素材"]
    C --> D{"工作台<br/>你来批准"}
    D -- 修改或跳过 --> C
    D -- 批准 --> E["在你的浏览器里<br/>逐条发送"]
    E --> F["记录往来<br/>到期提醒跟进"]
```

### 渠道支持

| 渠道 | 找客户 | 发送 | 说明 |
|---|---|---|---|
| Google Maps | 已验证 | — | 主要客户来源，不需要登录 |
| 商家网站 | 已验证 | — | 提取邮箱、社媒账号和开场素材 |
| Instagram | 未验证 | 已验证 | 私信，适合单店 |
| Facebook | 未验证 | 已验证 | 主页私信 |
| Gmail | — | 已验证 | 适合连锁和总部，发件人信息填齐后才能批准 |
| LinkedIn | 未验证 | 已验证 | 带附言的好友请求，只用于经销商和连锁总部 |
| YouTube | 只作线索来源 | — | 没有私信功能 |
| 阿里国际站询盘 | 买家主动来询 | 未验证 | 读列表、读对话、读商品页、填回复框已实测，还没真正点过发送，见[国际站询盘](#阿里国际站询盘) |

「已验证」指已经用 Claude Code + Claude in Chrome 实际跑通过。

## 安装

### 前置条件

| 需要 | 用途 | 安装 |
|---|---|---|
| [uv](https://docs.astral.sh/uv/) | 运行后端和报价单脚本，会自带 Python，依赖第一次运行时自动安装 | `brew install uv` |
| 一个浏览器工具 | 找客户、发消息、搜 1688 | 控制你的 Chrome，或用助手的内置浏览器，见下面的[浏览器](#浏览器) |
| Node.js 22 以上 | 只有用 `npx skills` 安装时才需要 | `brew install node` |

工作台页面已经构建好并随插件发布，使用时不需要 Node。

### Claude Code

在会话里输入：

```text
/plugin marketplace add baoweiwei12/b2b-outreach
/plugin install b2b-outreach@baoweiwei12
```

或者在终端运行：

```bash
claude plugin marketplace add baoweiwei12/b2b-outreach
```

```bash
claude plugin install b2b-outreach@baoweiwei12
```

### Codex

```bash
codex plugin marketplace add baoweiwei12/b2b-outreach
```

```bash
codex plugin add b2b-outreach@baoweiwei12
```

### 其他助手

Cursor、Gemini CLI 等支持 [Agent Skills](https://agentskills.io) 的助手，用 `npx skills` 安装（Claude Code 和 Codex 也可以这样装）：

```bash
npx skills add baoweiwei12/b2b-outreach -g
```

也可以手动安装：把 `skills/b2b-outreach` 和 `skills/1688-sourcing` 两个文件夹整个复制到 `~/.claude/skills/`（Claude Code）或 `~/.agents/skills/`（Codex 等）。

装好后重启助手，或开一个新会话。

### 更新

| 安装方式 | 更新命令 |
|---|---|
| Claude Code 插件 | `claude plugin marketplace update baoweiwei12`，再运行 `claude plugin update b2b-outreach@baoweiwei12` |
| Codex 插件 | `codex plugin marketplace upgrade baoweiwei12` |
| `npx skills` | `npx skills update` |

也可以直接跟助手说「b2b-outreach 更新到最新版」，它会按你的安装方式运行对应的命令。更新后要完全退出助手（⌘Q）再打开、开一个新对话，再让它启动工作台：旧版工作台还开着的话，它会先问你能不能关掉，再用新版启动。工作台左下角显示当前运行的版本号，点旁边的「更新」能看到上面这些命令，点一下就能复制。

更新或卸载都不会动你的数据（见[数据与隐私](#数据与隐私)）。

### 浏览器

找客户和发消息要在一个登录了你账号的浏览器里进行，密码始终由你自己输入。两种都可以：

**你自己的 Chrome**：已经登录好的账号直接能用。

- **Claude Code**：安装 [Claude in Chrome](https://chromewebstore.google.com/detail/fcoeoabgfenejglbffodgkkbkcdhcgfn) 扩展，用和 Claude 相同的账号登录。这是目前实测过的方式。
- **Codex 等其他助手**：给助手加一个能控制你正在用的 Chrome 的浏览器工具，比如 [Chrome DevTools MCP](https://developer.chrome.com/docs/devtools/agents/use-cases/auto-connect)（需要 Node.js 和 Chrome 144 以上）。Codex 里这样装：

  ```bash
  codex mcp add chrome-devtools -- npx -y chrome-devtools-mcp@latest --autoConnect --no-usage-statistics
  ```

  再在 Chrome 里打开 `chrome://inspect/#remote-debugging` 开启远程调试，然后在 Codex 里新开一个对话。第一次连接时 Chrome 会弹窗问是否允许，点"允许"。不用自己记这些步骤，第一次让 Codex 跑 1688 时，它会一步步带你装好。

**助手的内置浏览器**：Claude 桌面应用（Code 标签页）和 Codex 都自带一个浏览器，不占用你的 Chrome。

- 它和你的 Chrome 是分开的，Instagram、Gmail、Facebook、LinkedIn、1688 要在里面各登录一次。如果 Claude 桌面应用浏览器面板的设置菜单里有导入选项，也可以从你的浏览器导入登录状态，只勾要用的网站。
- 在新浏览器里第一次登录，平台可能会要你确认是不是本人或输验证码，这一步由你来完成。
- 命令行里的 `claude` 没有内置浏览器，只能用 Claude in Chrome。
- Codex 的内置浏览器做不了 1688 找货：助手一读页面内容，就被 Codex 自己的站点安全策略拦下（2026-12-04 实测），开权限也没用。Codex 里找 1688 要用上面的 Chrome DevTools MCP 连你自己的 Chrome，这也是 OpenAI 给的建议，2026-12-04 已在 Codex 里完整跑通。

没说用哪个时，助手会用已经登录了所需账号的那个；Google Maps 和商家网站不用登录，哪个都行。除 Claude in Chrome 外，其他方式都还没在真实发送中验证过，第一次用时助手会逐步截图确认。

没有浏览器工具时，命令行、工作台和写草稿照常能用，只是不能自动找客户和发送。

## 快速开始

第一次使用，对助手说：

```text
b2b-outreach 初始化
```

助手会检查 uv、建好数据目录 `~/b2b-outreach`、启动工作台，帮你选一个产品线（可以从自带的 `beauty-equipment` 模板复制），再请你在要用的浏览器里登录各个账号。

之后用自然语言就行：

| 你说 | 助手会做什么 |
|---|---|
| `跑今天的 beauty-equipment` | 先处理到期的跟进，再找新客户、写草稿，放到工作台等你批准 |
| `发送今天批准的消息` | 只发今天批准且没改过的消息，逐条核对收件人后发送，发一条记一条 |
| `b2b-outreach 新建 salon-chairs` | 新建产品线：地区、主推产品、话术、渠道、卖点和发件人 |
| `导出 beauty-equipment` | 把客户和往来记录导出成 CSV |
| `帮我在 1688 找 20-30 元的女士手提包，整理成报价单` | 在 1688 找货，生成内部采购表和客户报价单 |
| `b2b-outreach 处理国际站询盘` | 读国际站后台的询盘，写回复、补答和跟进，放到工作台等你批准 |

也可以用命令直接调用：Claude Code 插件是 `/b2b-outreach:b2b-outreach`，`npx skills` 安装的是 `/b2b-outreach`，Codex 里是 `$b2b-outreach`。

## 工作台

只在你电脑上运行的网页，地址是 http://localhost:8765/ 。助手会帮你启动，也可以在 skill 文件夹里运行 `scripts/outreach serve --open`。

| 页面 | 用途 |
|---|---|
| **今日** | 各渠道今天发了几条、上限多少；待批准、该跟进、新回复、还缺的信息；最近往来 |
| **待批准** | 左边是消息列表，右边是选中的那条，可以直接改字、批准或跳过。批准只在当天有效，批准后再改就要重新批准 |
| **客户** | 按状态分组的客户列表，可以筛选、搜索；点开能看联系方式和全部往来、改状态、写备注 |
| **设置** | 直接编辑 `campaign.md` 和 `playbook.md`，旁边列出还有哪些「待补充」、会卡住哪一步 |
| **报价单** | 1688 找货做出的报价单，不属于某个产品线，详见[下一节](#1688-找货与报价单) |
| **常用语句** | 常用的指令，已填好当前产品线，点一下复制，粘贴给 Claude Code 或 Codex。工作台本身不会去叫助手，要做什么还是在助手里说 |

邮件草稿里还有没填的 `{名字}` 之类占位符时，会被标出来，批准按钮也是灰的，填好之前发不出去。

| 快捷键 | 作用 |
|---|---|
| <kbd>⌘</kbd> <kbd>K</kbd> | 跳转到页面、客户、草稿或报价单；搜常用语句，回车复制 |
| <kbd>J</kbd> / <kbd>K</kbd> 或 <kbd>↑</kbd> / <kbd>↓</kbd> | 在待批准或客户列表里上下移动 |
| <kbd>⌘</kbd> <kbd>Enter</kbd> | 批准选中的消息（改过字就是保存并批准） |
| <kbd>Esc</kbd> | 退出编辑、关闭侧栏 |
| <kbd>/</kbd> | 在客户页搜索 |
| <kbd>⌘</kbd> <kbd>S</kbd> | 在设置页保存文档 |

## 1688 找货与报价单

```text
帮我在 1688 找 20-30 元的女士手提包，整理成报价单
```

1. **一次问齐。** 助手先问：搜什么、要多少款、加价多少、汇率多少、要不要放商品图、客户名称。加价和汇率每次都会问，不沿用上次的数。
2. **搜索和筛选。** 在你登录了 1688 的浏览器里搜索（翻 2–3 页），去掉品类不对、带别家品牌、价格不在区间的商品；同一家店最多 3 款，不放几乎一样的款，优先选评分高、有真实销量的店。
3. **逐个核对。** 打开每个商品的详情页，核对价格阶梯、起批量、材质、尺寸、颜色和重量。
4. **生成文件。** 在 `~/b2b-outreach/quotes/<日期>-<名称>/` 里生成两份 Excel：

| 文件 | 给谁看 | 内容 |
|---|---|---|
| `采购价-内部.xlsx` | 只给你自己 | 1688 标题、人民币价格阶梯、起批量、报价、运费、销量、店铺和评分、规格、1688 链接、备注 |
| `Quotation-<日期>.xlsx` | 发给客户 | 英文品名、材质、尺寸、颜色、起批量、美元单价和量大价；不含供应商、链接、成本和中文 |

报价按 **采购价 × (1 + 加价%) ÷ 汇率** 计算，四舍五入到分。

做好的报价单会出现在工作台的「报价单」页（http://localhost:8765/quotes ）：可以看每款的图、采购价和报价，去掉不想要的款，换个加价、汇率、币种或客户名后点「重新生成」，再一键打开客户版、内部版或所在文件夹。不开工作台也行，跟助手说一声，它会用同样的商品重新生成，不用再搜一遍。

注意事项：

- 1688 的商品图常带店铺水印，发给客户前先把报价单里的图看一遍。
- 1688 弹出滑块验证时，助手会停下来请你自己拖。它只看页面，不下单、不加采购车、不联系商家。
- 报价单也可以不经助手、直接用命令生成，见 skill 文件夹里的 `scripts/quote --help`。

## 阿里国际站询盘

```text
b2b-outreach 处理国际站询盘
```

在国际站后台（My Alibaba → 商机沟通 → 询价单管理）接管询盘回复。它是一个单独的项目 `alibaba-inquiries`：第一次用时助手从自带模板建好，问你店铺主营和署名。它不找新客户，也不占每天的发信上限。

1. **看列表。** 先读「待回复」，再读「全部」里上次之后有更新的询盘，只打开新的和有新消息的。
2. **读对话。** 逐个打开，把买家信息和全部往来记进本地客户库。同一个买家的几个询价单算一个对话，重复读不会重复记。
3. **决定回什么。** 买家最后发言的，写回复；之前只回了通用模板、没答到买家问题的，补一条真正的回答（补答）；我们回复后 4 天、再过 7 天没动静的，写跟进。补答和跟进每次合计最多 10 条，回复不限。账号已注销、没法再回复的买家会自动标为跳过。
4. **写回复。** 用买家的语言。报价前打开买家问的那个商品页面，用买家看到的美元价格阶梯、起订量、颜色和规格。运费、交期、样品、定制这些页面上没有的，按 `campaign.md` 的「报价规则」和 `playbook.md` 回复手册来；没写的留成 `{占位符}`，你在工作台填好才能批准。页面上没有的颜色或改动，不会先答应，只说跟工厂确认后回复。
5. **你在工作台批准。** 每张卡片上方有最近几条对话和商品页面链接，看得到这条回复回的是什么。
6. **发送。** 发之前再读一遍对话：如果买家在你批准后又发了消息，这条就不发，工作台会提示按新消息重写。回复是写进回复框、读回核对一字不差后再点「发送」，不按回车。

注意事项：

- 打开对话会把它标为已读，但不会从「待回复」里移走，回复了才会。
- 助手只点询盘行、查看详情、回复框和批准过的「发送」；不点立即报价、起草意向合同、删除、垃圾询价、移动、加为客户、分配，不改接待设置。
- 浏览器：Codex 里优先用内置浏览器或浏览器扩展，Chrome DevTools MCP 也行；Claude Code 里用 Claude in Chrome。三种都已实测能打开后台（2026-12-04）。
- 2026-12-04 已在真实后台实测读列表、读对话、读商品页和填回复框；真正点「发送」还没验证过，第一次发送时助手会一步步截图确认。

## 数据与隐私

所有数据都在 `~/b2b-outreach`，只存在你的电脑上，更新或卸载 skill 都不会动它：

```text
~/b2b-outreach/
├── campaigns/<产品线>/
│   ├── campaign.md      产品、卖点、地区、搜索词、合格标准、渠道、每日上限、发件人
│   └── playbook.md      你的话术：开场、介绍、跟进、常见问题
├── data/
│   ├── outreach.db      客户、草稿、批准记录、发送记录（SQLite）
│   └── exports/         CSV 备份
└── quotes/              1688 报价单，每次一个文件夹
```

- 想放到别处，设置环境变量 `OUTREACH_HOME`；报价单目录可以单独用 `OUTREACH_QUOTES_DIR` 指定。
- 备份：对助手说「导出 beauty-equipment」，或在 skill 文件夹里运行 `scripts/outreach export beauty-equipment`，文件会写到 `~/b2b-outreach/data/exports/beauty-equipment/`。
- 每个人的数据库是分开的。两个人跑同一个产品线时，系统查不出对方联系过谁，所以要先分好各自负责的地区。初始化时选「从现有产品线复制」，会复制产品和话术，并清空发件人信息。

## 合规与使用边界

- **邮件**按 CAN-SPAM 的要求写：真实的发件人和公司、如实的标题、公司邮寄地址，以及一句退订说明。发件人信息没填齐时，邮件草稿不能批准。
- **私信**第一条不带链接和报价，对方回复后再发资料。所有关于产品的说法只来自你在 `campaign.md` 和 `playbook.md` 里写的内容。
- **频率**由每日上限控制。请同时遵守各平台的使用条款和你所在地区的法规；收到平台警告、频率限制或验证码时，助手会停下来交给你处理。
- **对方说不需要**就标记为不感兴趣或勿再联系，之后不会再联系。

## 项目结构

```text
.
├── skills/
│   ├── b2b-outreach/            找客户、发消息的 skill（安装时整个复制）
│   │   ├── SKILL.md             给助手的流程说明
│   │   ├── references/          各平台的操作笔记（国际站后台见 alibaba.md）
│   │   ├── scripts/outreach     命令行入口
│   │   ├── backend/             FastAPI + SQLAlchemy + SQLite，Alembic 迁移，pytest
│   │   ├── web/                 构建好的工作台页面（由 frontend/ 生成）
│   │   └── presets/             自带的产品线模板
│   └── 1688-sourcing/           1688 找货报价的 skill
│       ├── SKILL.md
│       ├── references/1688.md   1688 页面读取代码和实测笔记
│       ├── scripts/quote        生成报价单（单文件 Python，openpyxl）
│       └── tests/
├── frontend/                    工作台源码：React 19 + TypeScript + Vite + TanStack Query
├── .claude-plugin/              Claude Code 插件和 marketplace 清单
├── .agents/plugins/             Codex marketplace 清单
└── plugin.json                  Codex 插件清单
```

## 开发

```bash
# 后端测试
cd skills/b2b-outreach/backend && uv run pytest

# 报价单脚本测试（在仓库根目录运行）
uv run --with pytest --with 'openpyxl>=3.1,<4' --with pillow pytest skills/1688-sourcing/tests -q

# 前端：开发服务器在 5173 端口，/api 代理到正在运行的 outreach serve
pnpm --dir frontend install
pnpm --dir frontend dev
pnpm --dir frontend typecheck
pnpm --dir frontend build        # 输出到 skills/b2b-outreach/web/，需要一起提交
```

- 改了 API 之后，重新生成接口定义：在 `skills/b2b-outreach/` 里运行 `scripts/outreach openapi --out ../../frontend/src/api/openapi.json`，再运行 `pnpm --dir frontend gen:api`。两者没同步时会有测试失败。
- 改了 `models.py` 之后，运行 `uv run alembic revision --autogenerate -m "<说明>"`，检查生成的迁移文件后一起提交。
- 发布新版本时，同时修改 `plugin.json`、`.claude-plugin/plugin.json` 和 `.claude-plugin/marketplace.json` 里的版本号；后端有改动时，还要改 `backend/pyproject.toml` 和 `outreach/__init__.py`。

完整的开发说明见 [`skills/b2b-outreach/SKILL.md`](skills/b2b-outreach/SKILL.md) 最后一节「Changing the tool itself」。

## 许可

[MIT](LICENSE) © baoweiwei12
