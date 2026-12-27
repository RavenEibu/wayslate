// Wayslate hooks for pi (https://github.com/earendil-works/pi).
//
// Checked inside pi 1.7.0 and 1.11.0 on Linux. README.md next to this file says what was tried and what was not.
// pi changes often, so try it with `pi -e ./wayslate.js` before you rely on it.
//
// pi has no hook file for `wayslate hooks install` to edit. It loads extensions, so this one asks the same commands:
// `wayslate hooks run tool-guard | prompt-cards | reload-start | reload-compact | draft-review`. All decisions stay in
// Wayslate.
import { spawn } from "node:child_process";
import { homedir } from "node:os";
import { join } from "node:path";

const TIMEOUT_MS = 10_000;
const env = process.env;
// The same variables as the scripts in modules/product-guard/hooks.
const launcher = (env.WAYSLATE?.trim() || "wayslate").split(/\s+/); // or "python3 /path/to/wayslate.pyz"
const root = env.WAYSLATE_PRODUCT_ROOT;
const state = env.WAYSLATE_GATE_STATE;
const agentDir = env.PI_CODING_AGENT_DIR || join(homedir(), ".pi", "agent");

/** Run one hook. `code` is null when it could not start or took too long. */
function hook(args, event, cwd) {
  return new Promise((resolve) => {
    let stdout = "";
    let stderr = "";
    const child = spawn(launcher[0], [...launcher.slice(1), "hooks", "run", ...args], { cwd, timeout: TIMEOUT_MS });
    child.stdout.setEncoding("utf8").on("data", (text) => (stdout += text));
    child.stderr.setEncoding("utf8").on("data", (text) => (stderr += text));
    child.on("error", () => resolve({ code: null, stdout: "", stderr: "" }));
    child.on("close", (code) => resolve({ code, stdout, stderr }));
    child.stdin.on("error", () => {}); // the hook may end without reading its input
    child.stdin.end(JSON.stringify(event));
  });
}

/** What other clients send with every event. The work journal needs the session to match a start with its end. */
const about = (ctx) => ({ session_id: ctx.sessionManager?.getSessionId(), cwd: ctx.cwd });

/** The finished replies, the oldest first, without their thinking. A message that asks for a tool is a step and no reply. */
function replies(ctx) {
  const messages = ctx.sessionManager?.getBranch().filter((entry) => entry.type === "message") ?? [];
  return messages.filter((entry) => entry.message.role === "assistant").flatMap(({ id, message: { content = "" } }) => {
    if (typeof content === "string") return [{ id, text: content }];
    if (content.some((part) => part.type === "toolCall")) return [];
    return [{ id, text: content.filter((part) => part.type === "text").map((part) => part.text).join("\n") }];
  });
}

export default function (pi) {
  let reload = "reload-start";
  let warned = false;
  let held = false;
  let reviewed = new Set(); // the replies from before this request, and the ones that a review has seen

  /** Advice: when a hook fails, say so once and let the request go on. */
  async function advice(args, event, ctx, lost = "its rules were not added") {
    const result = await hook(args, event, ctx.cwd);
    if (result.code === 0) return result.stdout.trim();
    if (!warned && ctx.hasUI) ctx.ui.notify(`Wayslate did not answer, so ${lost}`, "warning");
    warned = true;
    return "";
  }

  // The guard needs both folders, like `wayslate hooks install`. With only one it would look installed and check
  // nothing, so every call is refused until the setup is complete.
  if (root || state) {
    // The model reads the reason and may leave it out of its answer, so the person is told too.
    const refuse = (ctx, reason) => {
      if (ctx.hasUI) ctx.ui.notify(`Wayslate refused a tool call. ${reason.split(/\r?\n/)[0]}`, "warning");
      // The guard ends its reasons with this line. A refusal without an answer from the guard needs it as well: a small
      // model once read one and reported the file as created.
      if (!reason.includes("The call did not run.")) reason += "\nThe call did not run. Say so in your reply.";
      return { block: true, reason };
    };
    pi.on("tool_call", async (event, ctx) => {
      if (!root || !state) {
        return refuse(ctx, "Set both WAYSLATE_PRODUCT_ROOT and WAYSLATE_GATE_STATE, or neither");
      }
      const own = [join(agentDir, "extensions"), join(agentDir, "settings.json")];
      const result = await hook(
        ["tool-guard", "--root", root, "--state", state, ...own.flatMap((path) => ["--protect", path])],
        { tool_name: event.toolName, tool_input: event.input, cwd: ctx.cwd },
        ctx.cwd,
      );
      if (result.code === 0) return undefined;
      return refuse(ctx, result.stderr.trim() || "Wayslate could not check this call, so it was refused");
    });
  }

  pi.on("session_start", () => {
    reload = "reload-start";
  });
  pi.on("session_compact", () => {
    reload = "reload-compact";
  });

  // Rules come back with the next prompt. After a compaction in the middle of a run, that is when the run ends.
  pi.on("before_agent_start", async (event, ctx) => {
    held = false; // a new request
    reviewed = new Set(replies(ctx).map((reply) => reply.id));
    const parts = [];
    if (reload) {
      parts.push(await advice([reload], {}, ctx));
      reload = "";
    }
    if (event.prompt) parts.push(await advice(["prompt-cards"], { ...about(ctx), prompt: event.prompt }, ctx));
    const content = parts.filter(Boolean).join("\n\n");
    return content ? { message: { customType: "wayslate", content, display: true } } : undefined;
  });

  // The last moment at which pi takes one more message and asks the model again. A run that a person stopped, or that
  // failed, has no finished reply to review.
  pi.on("agent_before_settle", async (event, ctx) => {
    if (event.outcome !== "completed") return undefined;
    // A message that the person queued is answered in the same run, so there can be more than one reply.
    // One review reads them together, because the journal takes a review that holds nothing as the end of the turn.
    const fresh = replies(ctx).filter((reply) => !reviewed.has(reply.id));
    fresh.forEach((reply) => reviewed.add(reply.id));
    // Any client's format will do: each one is a line of JSON with the reason, and nothing when the replies may go.
    const answer = await advice(
      ["draft-review", "--format", "claude"],
      { ...about(ctx), stop_hook_active: held, last_assistant_message: fresh.map((reply) => reply.text).join("\n") },
      ctx,
      "this reply was not reviewed",
    );
    if (!answer) return undefined;
    held = true; // once per request, so that a reply never goes in circles
    const message = { type: "custom_message", customType: "wayslate", content: JSON.parse(answer).reason, display: true };
    return { entries: [...event.entries, message], continue: true };
  });
}
