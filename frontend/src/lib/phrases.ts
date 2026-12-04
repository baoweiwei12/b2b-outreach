/**
 * 常用语句: what people most often say to Claude Code or Codex, ready to copy. The workbench cannot
 * start the assistant itself, so these are the bridge: copy one, paste it in the chat. Each one
 * names the campaign shown in the sidebar, so the assistant never has to guess which one.
 */

import { UPDATE_PHRASE } from "./update";

export type Phrase = {
  id: string;
  /** The exact text that is copied. */
  text: string;
  /** What the assistant does with it. */
  what: string;
  /** Extra words for the ⌘K search. */
  keys: string;
};

export type PhraseGroup = { title: string; items: Phrase[] };

export function phraseGroups(campaign: string): PhraseGroup[] {
  const c = campaign || "<项目名>";
  return [
    {
      title: "每天",
      items: [
        {
          id: "run",
          text: `跑今天的 ${c}`,
          what: "先处理到期的跟进，再找新客户、写草稿，放到「待批准」等你批准",
          keys: "run daily paojintian 找客户 开发 草稿",
        },
        {
          id: "send",
          text: `发送 ${c} 今天批准的消息`,
          what: "只发今天批准且没改过的消息，逐条核对收件人后发送，发一条记一条",
          keys: "send fasong pizhun 发送 已批准",
        },
        {
          id: "replies",
          text: `检查 ${c} 的回复`,
          what: "看各渠道的收件箱，把回复记到对应客户下，并更新客户状态",
          keys: "reply replies huifu inbox 收件箱",
        },
        {
          id: "inquiries",
          text: "b2b-outreach 处理国际站询盘",
          what: "读国际站后台的询盘：回复新询盘和新消息、跟进没回音的、给只收到模板的补答，草稿放到「待批准」",
          keys: "alibaba inquiry xunpan guojizhan 询盘 国际站 阿里",
        },
        {
          id: "budget",
          text: `${c} 今天还能发多少？哪些客户该跟进了？`,
          what: "只查今天的额度和到期的跟进，不找客户、不发消息",
          keys: "budget caps due followup edu genjin 额度 跟进",
        },
      ],
    },
    {
      title: "项目",
      items: [
        {
          id: "check",
          text: `检查 ${c} 还缺哪些信息`,
          what: "列出 campaign.md 和 playbook.md 里还待补充的内容，以及会卡住哪一步",
          keys: "check todo daibuchong 待补充 缺",
        },
        {
          id: "export",
          text: `导出 ${c}`,
          what: "把客户和往来记录导出成 CSV，放在 ~/b2b-outreach/data/exports/",
          keys: "export csv daochu backup 备份",
        },
        {
          id: "new",
          text: "b2b-outreach 新建一个产品线",
          what: "一步步问你地区、主推产品、话术、渠道、卖点和发件人，再建好项目",
          keys: "new campaign xinjian 新建 产品线 项目",
        },
      ],
    },
    {
      title: "工具",
      items: [
        {
          id: "serve",
          text: "b2b-outreach 启动工作台",
          what: "工作台连不上时用：重新启动这个页面背后的服务",
          keys: "serve start workbench qidong 启动 连不上",
        },
        {
          id: "update",
          text: UPDATE_PHRASE,
          what: "按你的安装方式更新插件。更新后要完全退出助手再打开、开新对话，再启动工作台",
          keys: "update upgrade gengxin shengji 更新 升级 版本 version",
        },
        {
          id: "setup",
          text: "b2b-outreach 初始化",
          what: "新电脑或新同事第一次用：检查环境、建数据目录、启动工作台",
          keys: "setup init install chushihua 初始化 安装 doctor",
        },
      ],
    },
    {
      title: "1688 找货",
      items: [
        {
          id: "1688",
          text: "帮我在 1688 找 20-30 元的女士手提包，整理成报价单",
          what: "例句：粘贴后把商品和价格换成你要的。助手会先问加价比例和汇率",
          keys: "1688 sourcing zhaohuo baojiadan 找货 报价单 选品",
        },
      ],
    },
  ];
}
