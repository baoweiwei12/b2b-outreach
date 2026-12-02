# b2b-outreach

给 AI 编程助手装的两个 skill，都在你自己已经登录的 Chrome 里干活：

- **b2b-outreach**：每天少量地找 B2B 客户、写个性化私信或邮件。每一条都要你在工作台上批准后才发，每次联系都会记录下来，同一家店不会被联系两次。
- **1688-sourcing**：在 1688 上按品类和价格区间找货（比如「20–30 元的女士手提包」），挑出 20–30 款，整理成两份 Excel：内部采购价明细，和可以直接发给客户的美元报价单。

Claude Code、Codex 都能装，其他支持 [Agent Skills](https://agentskills.io) 的助手（Cursor、Gemini CLI 等）也能用 `npx skills` 装。

## 安装

先装 [uv](https://docs.astral.sh/uv/)（它会自带 Python，其余依赖第一次运行时自动装好）：

```bash
brew install uv
```

然后按你用的助手选一种。

**Claude Code**，在会话里输入：

```
/plugin install b2b-outreach --marketplace baoweiwei12/b2b-outreach
```

或者在终端运行：

```bash
claude plugin marketplace add baoweiwei12/b2b-outreach
```

```bash
claude plugin install b2b-outreach@baoweiwei12
```

**Codex**，在终端运行：

```bash
codex plugin marketplace add baoweiwei12/b2b-outreach
```

```bash
codex plugin add b2b-outreach@baoweiwei12
```

**任意助手**（Claude Code、Codex、Cursor、Gemini CLI……），需要 Node.js 22 以上：

```bash
npx skills add baoweiwei12/b2b-outreach -g
```

也可以手动安装：把 `skills/b2b-outreach` 和 `skills/1688-sourcing` 两个文件夹整个复制到 `~/.claude/skills/`（Claude Code）或 `~/.agents/skills/`（Codex 等）。

装好后重启助手。以后更新：Claude Code 和 Codex 在插件管理里更新，`npx skills` 用 `npx skills update`。

## 浏览器

找客户和发消息都在你自己的 Chrome 里进行，用的是你已经登录的账号，密码始终由你自己输入。

- **Claude Code**：装 [Claude in Chrome](https://chromewebstore.google.com/detail/fcoeoabgfenejglbffodgkkbkcdhcgfn) 扩展，用和 Claude 相同的账号登录。这是目前实测过的方式。
- **Codex 等其他助手**：给助手加一个能控制你正在用的 Chrome 的浏览器工具，比如 [Chrome DevTools MCP](https://developer.chrome.com/docs/devtools/agents/use-cases/auto-connect)（`--autoConnect`，Chrome 144 以上，在 `chrome://inspect/#remote-debugging` 打开远程调试）。这条路还没在真实发送中验证过，第一次用时助手会逐步截图确认。

没有浏览器工具时，命令行、工作台和写草稿照常能用，只是不能自动找客户和发送。

## 第一次使用

对助手说：

```
b2b-outreach 初始化
```

它会检查 uv、建好你的数据目录 `~/b2b-outreach`、启动工作台，帮你选一个产品线（可以从自带的 `beauty-equipment` 复制一份），再请你在 Chrome 里登录要用的账号。

在 Claude Code 里也可以用斜杠命令：插件安装的是 `/b2b-outreach:b2b-outreach`，`npx skills` 装的是 `/b2b-outreach`。Codex 里用 `$b2b-outreach`，或者直接说「跑今天的客户」。

## 每天用

```
跑今天的 beauty-equipment
```

助手找好客户、写好消息后，会把它们放到工作台上等你批准。你批准完回来说一句「发送今天批准的消息」，助手就会在你登录的浏览器里一条条发出去。

## 工作台

一个只在你电脑上运行的网页：http://localhost:8765/ 。助手会帮你启动；也可以自己在终端运行 skill 里的 `scripts/outreach serve --open`。

- **今日**：今天每个渠道发了几条、上限多少，需要你处理的事（待批准、该跟进、回复、还缺的信息），最近往来
- **待批准**：左边是消息列表，右边是选中的那条，可以直接改字、批准或跳过。批准的那一刻会记下原文，之后再改就要重新批准；批准只在当天有效
- **客户**：按状态分组的客户列表，可以筛选、搜索，点开在右侧看联系方式和全部往来记录，改状态、写备注。标成「勿再联系」后，这家店不会再收到任何消息
- **设置**：直接编辑 `campaign.md` 和 `playbook.md`，旁边列出还有哪些「待补充」、会影响哪一步，点一下跳到那一段
- **报价单**：1688 找货做的报价单，不属于哪个产品线。见下面「1688 找货、做报价单」

还缺发件人信息时，邮件草稿里的 `{名字}` 这类占位符会被标出来，批准按钮是灰的，填好之前发不出去。

快捷键：

| 按键 | 作用 |
|---|---|
| ⌘K | 跳转到页面、客户或草稿 |
| J / K 或 ↑ / ↓ | 在待批准或客户列表里上下移动 |
| ⌘Enter | 批准选中的消息（改过字就是保存并批准） |
| Esc | 退出编辑、关闭侧栏 |
| / | 在客户页搜索 |
| ⌘S | 在设置页保存文档 |

## 你的数据

都在 `~/b2b-outreach` 里，只在你的电脑上，更新或卸载 skill 都不会动它：

- `campaigns/<名字>/campaign.md`、`playbook.md`：产品线的设置和话术，包括你的发件人信息
- `data/outreach.db`：你的客户、草稿、批准记录和发送记录

想放到别处，设置环境变量 `OUTREACH_HOME`。

每个人的数据是分开的，所以两个人跑同一个产品线时，系统查不出对方已经联系过的店，要先商量好各自负责的地区。

备份成 CSV（可以用表格软件打开），对助手说「导出 beauty-equipment」，或自己运行 skill 里的：

```bash
scripts/outreach export beauty-equipment
```

文件会写到 `~/b2b-outreach/data/exports/beauty-equipment/`。

## 1688 找货、做报价单

对助手说：

```
帮我在 1688 找 20-30 元的女士手提包，整理成报价单
```

助手会先一次问齐：搜什么、多少款、加价多少、汇率多少、要不要放商品图、客户名称。加价和汇率每次都会问，不会沿用上一次的数。然后它在你的 Chrome 里搜 1688（会翻 2–3 页），按品类、真实批发价、店铺评分筛掉不合适的（旅行包、仿大牌、价格不在区间里、同店同款），再逐个打开商品详情页核对价格阶梯、材质、颜色，最后生成两个文件：

- `采购价-内部.xlsx`：1688 标题、价格阶梯（人民币）、起批量、报价、运费、销量、店铺和评分、材质尺寸颜色重量、1688 链接、备注。只给你自己看。
- `Quotation-<日期>.xlsx`：英文的商品名、材质、尺寸、颜色、起批量、美元单价和量大价。没有供应商、链接、成本，也没有中文。这是发给客户的。

报价 = 采购价 × (1 + 加价%) ÷ 汇率，四舍五入到分。文件在 `~/b2b-outreach/quotes/<日期>-<名称>/`。

做好的报价单也会出现在工作台的「报价单」页（http://localhost:8765/quotes ）：能看每款的图、采购价和报价，去掉不想要的款，换个加价、汇率、币种或客户名后点「重新生成」，再一键打开客户版、内部版或文件夹。不开工作台也行，跟助手说一声，它会用同样的商品重新生成，不用再搜一遍。

几点说明：

- 1688 的商品图常带店铺水印，发给客户前先翻一遍报价单里的图。
- 1688 弹出滑块验证时，助手会停下来请你自己拖，它不会去碰。它只看页面，不下单、不加采购车、不联系商家。
- 也可以自己运行 skill 里的 `scripts/quote --help`。

## 新建一个产品线

```
b2b-outreach 新建 salon-chairs
```

助手会问你地区、主推产品、话术、发送渠道，再一次性问齐卖点和发件人信息，然后填进 `campaign.md` 和 `playbook.md`。

## 仓库结构（改代码看这里）

- `skills/b2b-outreach/`：找客户、发消息的 skill，安装时整个复制过去
  - `SKILL.md`：给助手的流程说明；`references/platforms.md`：各平台的操作笔记
  - `scripts/outreach`：命令行入口（`scripts/outreach --help`）
  - `backend/`：Python 后端（FastAPI + SQLAlchemy + SQLite，Alembic 管理数据库版本），带测试
  - `web/`：构建好的工作台页面（由 `frontend/` 生成，提交进仓库，所以装的人不需要 Node）
  - `presets/`：自带的产品线模板
- `skills/1688-sourcing/`：1688 找货报价的 skill
  - `SKILL.md`：给助手的流程说明；`references/1688.md`：1688 页面的读取代码和实测笔记
  - `scripts/quote`：生成报价单的命令（单文件 Python，依赖由 uv 自动安装）；`tests/`：测试
- `frontend/`：工作台页面源码，React + TypeScript（Vite），界面按 Linear 的设计规范（深色）
- `.claude-plugin/`：Claude Code 插件和 marketplace 清单；`plugin.json`、`.agents/plugins/`：Codex 插件清单

开发说明在 `skills/b2b-outreach/SKILL.md` 最后一节「Changing the tool itself」。

## 许可

MIT，见 [LICENSE](LICENSE)。
