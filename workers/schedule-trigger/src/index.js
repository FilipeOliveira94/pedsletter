// External trigger for the generation schedule (PDL-117, ADR-0005).
//
// GitHub starts this repository's scheduled runs late or not at all (F2-09 trial), so a Cloudflare
// Worker cron dispatches the Generate edition workflow at the schedule's slots (wrangler.toml); the
// workflow has no cron of its own. The dispatch carries trigger=schedule; the run guard
// (pipeline/run_guard.py) then counts the run as a scheduled run, so the backup stops before any
// paid step once the first slot's run started that Brasília day.
// The Worker only starts the workflow: it never sees the Anthropic key or the App key, and decides
// nothing about what runs.
//
// No retry here: the second cron (the 08:47 backup) is the retry. A failed dispatch throws, so the
// cron event is recorded as failed in Workers Logs; when both fail, the owner dispatches by hand.
// The token (GITHUB_TOKEN, a Worker secret) never reaches a log or an error message.
// No fetch handler: the Worker has no HTTP route (and workers_dev = false).

const REQUIRED = ["GITHUB_TOKEN", "API_URL", "REPO", "WORKFLOW", "REF"];

function redact(text, token) {
  return token ? text.split(token).join("[token]") : text;
}

export async function dispatch(env, fetchFn) {
  const missing = REQUIRED.filter((k) => typeof env[k] !== "string" || !env[k].trim());
  if (missing.length) throw new Error(`${missing.join(", ")} not set; nothing dispatched`);
  const url = `${env.API_URL}/repos/${env.REPO}/actions/workflows/${encodeURIComponent(env.WORKFLOW)}/dispatches`;
  let res;
  try {
    res = await fetchFn(url, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GITHUB_TOKEN}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "schedule-trigger-worker",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ ref: env.REF, inputs: { trigger: "schedule" } }),
    });
  } catch (e) {
    throw new Error(redact(`dispatch of ${env.WORKFLOW}: no answer (${e?.name ?? "error"})`, env.GITHUB_TOKEN));
  }
  if (res.status >= 200 && res.status < 300) return res.status;
  let message = "";
  try {
    const data = JSON.parse(await res.text());
    if (typeof data?.message === "string") message = `: ${data.message.slice(0, 200)}`;
  } catch {
    // Not JSON (an HTML error page): the status alone is reported.
  }
  throw new Error(redact(`dispatch of ${env.WORKFLOW} on ${env.REF} failed: HTTP ${res.status}${message}`, env.GITHUB_TOKEN));
}

export default {
  async scheduled(controller, env) {
    const status = await dispatch(env, globalThis.fetch);
    console.log(`dispatched ${env.WORKFLOW} on ${env.REF} for cron "${controller.cron}": HTTP ${status}`);
  },
};
