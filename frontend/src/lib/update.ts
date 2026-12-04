/**
 * How to update b2b-outreach. The workbench cannot update itself: it runs from the installed skill
 * folder, so the assistant (or the user, in a terminal) updates the plugin and then restarts it.
 */

/** Said to Claude Code or Codex: the skill's "Updating" section picks the right command. */
export const UPDATE_PHRASE = "b2b-outreach 更新到最新版";

export type UpdateCommand = { id: string; how: string; cmd: string };

/** One per way of installing (README → 更新), run in a terminal. */
export const UPDATE_COMMANDS: UpdateCommand[] = [
  { id: "codex", how: "Codex 插件", cmd: "codex plugin marketplace upgrade baoweiwei12" },
  {
    id: "claude",
    how: "Claude Code 插件",
    cmd: "claude plugin marketplace update baoweiwei12 && claude plugin update b2b-outreach@baoweiwei12",
  },
  { id: "npx", how: "用 npx skills 装的", cmd: "npx skills update" },
];
