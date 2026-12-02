# b2b-outreach

用 Claude 控制你自己的 Chrome，每天少量地找 B2B 客户、写个性化私信或邮件。每一条都要你在工作台上批准后才发，每次联系都会记录下来，同一家店不会被联系两次。

## 第一次使用

在这个文件夹里打开 Claude Code，说：

```
/b2b-outreach 初始化
```

Claude 会检查并安装需要的东西，建好数据库、构建工作台页面，然后帮你选好或新建一个产品线，再请你在 Chrome 里登录要用的账号。密码由你自己输入。

想自己动手也可以。先装好 [uv](https://docs.astral.sh/uv/)、Node.js 20 以上和 pnpm：

```bash
brew install uv node
```

```bash
corepack enable pnpm
```

然后在项目根目录运行：

```bash
bin/outreach setup
```

```bash
bin/outreach doctor
```

`doctor` 每一行都是 `ok` 就装好了。以后每次 `git pull` 之后再跑一次 `bin/outreach setup`，它会升级数据库、重新构建页面。

## 每天用

```
/b2b-outreach 跑今天的 beauty-equipment
```

Claude 找好客户、写好消息后，会把它们放到工作台上等你批准。你批准完回来说一句「发送今天批准的消息」，Claude 就会在你登录的浏览器里一条条发出去。

## 工作台

一个只在你电脑上运行的网页，数据存在你电脑的 `data/outreach.db` 里，不会传到别处。打开方式：

```bash
bin/outreach serve --open
```

然后在浏览器里打开 http://localhost:8765/ 。关掉终端窗口，工作台也就停了。

- **今日**：今天每个渠道发了几条、上限多少，需要你处理的事（待批准、该跟进、回复、还缺的信息），最近往来
- **待批准**：左边是消息列表，右边是选中的那条，可以直接改字、批准或跳过。批准的那一刻会记下原文，之后再改就要重新批准；批准只在当天有效
- **客户**：按状态分组的客户列表，可以筛选、搜索，点开在右侧看联系方式和全部往来记录，改状态、写备注。标成「勿再联系」后，这家店不会再收到任何消息
- **设置**：直接编辑 `campaign.md` 和 `playbook.md`，旁边列出还有哪些「待补充」、会影响哪一步，点一下跳到那一段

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

## 新建一个产品线

```
/b2b-outreach 新建 salon-chairs
```

Claude 会建好文件夹，问你地区、主推产品、话术、发送渠道，再一次性问齐卖点和发件人信息，然后填进 `campaign.md` 和 `playbook.md`。

同事卖的是同一批产品时，用已有的产品线复制一份（产品、地区、话术都带过去，发件人清空），再商量好每人负责哪些地区，避免联系到同一家店：

```bash
bin/outreach init beauty-equipment-sam --from beauty-equipment
```

## 数据和备份

- `campaigns/<名字>/campaign.md`、`playbook.md`：产品线的设置和话术，放在 git 里，团队共用
- `data/outreach.db`：你自己的客户、草稿、批准记录和发送记录，只在你的电脑上，不进 git

每个人的数据库是分开的，所以两个人跑同一个产品线时，系统查不出对方已经联系过的店，要靠分地区避开。

备份成 CSV（可以用表格软件打开）：

```bash
bin/outreach export beauty-equipment
```

文件会写到 `data/exports/beauty-equipment/`。

## 结构

- `bin/outreach`：命令行入口，`bin/outreach --help` 看全部命令
- `app/backend/`：后端，Python（FastAPI + SQLAlchemy + SQLite，Alembic 管理数据库版本），带测试
- `app/frontend/`：工作台页面，React + TypeScript（Vite 构建），界面按 Linear 的设计规范（深色）
- `.claude/skills/b2b-outreach/`：skill 本体，包括流程说明（`SKILL.md`）和各平台的操作笔记（`references/`）
- `campaigns/<名字>/`：一个产品线一个文件夹

改代码的说明在 `SKILL.md` 最后一节「Changing the tool itself」。
