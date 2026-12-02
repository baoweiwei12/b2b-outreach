# b2b-outreach

用 Claude 控制你自己的 Chrome，每天少量地找 B2B 客户、写个性化私信或邮件。每一批你确认后再发，并把每次联系记录下来。

## 用法

在这个文件夹里打开 Claude Code，然后说：

```
/b2b-outreach 跑今天的 beauty-equipment
```

新建一个产品线（比如 `salon-chairs`）：

```
/b2b-outreach 新建 salon-chairs
```

Claude 会建好文件夹，问你地区、主推产品、话术、发送渠道，再一次性问齐卖点和发件人信息，然后填进 `campaign.md` 和 `playbook.md`。

想自己动手也可以：

```bash
python3 .claude/skills/b2b-outreach/scripts/leads.py init campaigns/salon-chairs
```

填完以后，用下面这条看还有哪些「待补充」，以及它们会卡住哪一步：

```bash
python3 .claude/skills/b2b-outreach/scripts/leads.py check campaigns/salon-chairs
```

## 结构

- `.claude/skills/b2b-outreach/`：skill 本体，包括流程说明、各平台操作笔记、线索记录脚本和新 campaign 的模板（`templates/`）
- `campaigns/<名字>/`：一个产品线一个文件夹
  - `campaign.md`：卖什么、卖点和价格、去哪找、搜索词、找谁、用哪些渠道、每天发几条、发件人
  - `playbook.md`：你的话术
  - `leads.csv`：所有线索和状态
  - `outreach_log.csv`：每一条发出的消息和收到的回复
  - `searches.csv`：已经搜过的关键词和地区，下次接着往下搜
  - `drafts/<日期>.md`：每天那一批待你确认的消息
