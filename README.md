# b2b-outreach

用 Claude 控制你自己的 Chrome，每天少量地找 B2B 客户、写个性化私信或邮件。每一条你在工作台上批准后才发，并把每次联系记录下来。

## 用法

在这个文件夹里打开 Claude Code，然后说：

```
/b2b-outreach 跑今天的 beauty-equipment
```

Claude 找好客户、写好消息后，会把它们放到工作台上等你批准。你批准完回来说一句「发送今天批准的消息」，Claude 就会在你登录的浏览器里一条条发出去。

## 工作台

一个只在你电脑上运行的网页，数据就是 `campaigns/` 里的文件，不会传到别处。打开方式：

```bash
python3 .claude/skills/b2b-outreach/scripts/workbench.py --open
```

然后在浏览器里打开 http://localhost:8765/ 。关掉终端窗口，工作台也就停了。

- **今日**：今天每个渠道发了几条、上限多少，待批准的数量，该跟进的客户，谁回复了，还缺哪些信息
- **待批准**：每条消息一张卡片，可以直接改字、批准或跳过。批准的那一刻会记下原文，之后再改就要重新批准；批准只在当天有效
- **客户**：所有客户按状态筛选、搜索，点开看联系方式和全部往来记录，可以改状态、写备注。标成「勿再联系」后，这家店不会再收到任何消息
- **设置**：直接编辑 `campaign.md` 和 `playbook.md`，上面列出还有哪些「待补充」、会影响哪一步

还缺发件人信息时，邮件草稿里的 `{名字}` 这类占位符会被标出来，批准按钮是灰的，填好之前发不出去。

## 新建一个产品线

```
/b2b-outreach 新建 salon-chairs
```

Claude 会建好文件夹，问你地区、主推产品、话术、发送渠道，再一次性问齐卖点和发件人信息，然后填进 `campaign.md` 和 `playbook.md`。

想自己动手也可以：

```bash
python3 .claude/skills/b2b-outreach/scripts/leads.py init campaigns/salon-chairs
```

填完以后，用下面这条看还有哪些「待补充」，以及它们会卡住哪一步（工作台的「设置」页也能看到）：

```bash
python3 .claude/skills/b2b-outreach/scripts/leads.py check campaigns/salon-chairs
```

## 结构

- `.claude/skills/b2b-outreach/`：skill 本体，包括流程说明、各平台操作笔记、模板（`templates/`）和脚本（`scripts/`）
  - `scripts/leads.py`：客户、草稿和发送记录的命令行工具
  - `scripts/workbench.py` + `workbench.html`：本地工作台
- `campaigns/<名字>/`：一个产品线一个文件夹
  - `campaign.md`：卖什么、卖点和价格、去哪找、搜索词、找谁、用哪些渠道、每天发几条、发件人
  - `playbook.md`：你的话术
  - `leads.csv`：所有客户和状态
  - `drafts.csv`：每一条写好的消息、批准状态和批准时的原文指纹
  - `outreach_log.csv`：每一条发出的消息和收到的回复
  - `searches.csv`：已经搜过的关键词和地区，下次接着往下搜
