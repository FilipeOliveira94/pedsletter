// PDL-117: the Cloudflare Worker that starts the generation schedule. It only dispatches the
// workflow with trigger=schedule; the guard in the run decides whether anything is done.
// Offline: a fake fetch records the request.
import { test } from "node:test";
import assert from "node:assert/strict";
import worker, { dispatch } from "../workers/schedule-trigger/src/index.js";

const TOKEN = "github_pat_FAKE0000000000000000000000000000000000000";
const ENV = {
  GITHUB_TOKEN: TOKEN,
  API_URL: "https://api.github.com",
  REPO: "FilipeOliveira94/pedsletter",
  WORKFLOW: "generate.yml",
  REF: "main",
};

function fakeFetch(status, body = "") {
  const calls = [];
  const fn = async (url, init) => {
    calls.push({ url, init });
    return new Response(status === 204 ? null : body, { status });
  };
  fn.calls = calls;
  return fn;
}

test("dispatches the workflow on main, marked as a scheduled run", async () => {
  const fetch = fakeFetch(204);
  const status = await dispatch(ENV, fetch);
  assert.equal(status, 204);
  assert.equal(fetch.calls.length, 1);
  const { url, init } = fetch.calls[0];
  assert.equal(url, "https://api.github.com/repos/FilipeOliveira94/pedsletter/actions/workflows/generate.yml/dispatches");
  assert.equal(init.method, "POST");
  assert.deepEqual(JSON.parse(init.body), { ref: "main", inputs: { trigger: "schedule" } });
  assert.equal(init.headers.Authorization, `Bearer ${TOKEN}`);
  assert.equal(init.headers.Accept, "application/vnd.github+json");
  assert.equal(init.headers["X-GitHub-Api-Version"], "2022-11-28");
  assert.ok(init.headers["User-Agent"]);
});

test("a 200 answer (run details) also succeeds", async () => {
  assert.equal(await dispatch(ENV, fakeFetch(200, '{"workflow_run_id":1}')), 200);
});

test("an error answer rejects with the status and GitHub's message, never the token", async () => {
  const cases = [
    [401, '{"message":"Bad credentials"}', /HTTP 401.*Bad credentials/],
    [404, '{"message":"Not Found"}', /HTTP 404.*Not Found/],
    [422, '{"message":"Workflow does not have \'workflow_dispatch\' trigger"}', /HTTP 422/],
    [500, "<html>oops</html>", /HTTP 500/],
  ];
  for (const [status, body, pattern] of cases) {
    await assert.rejects(dispatch(ENV, fakeFetch(status, body)), (e) => {
      assert.match(e.message, pattern);
      assert.ok(!e.message.includes(TOKEN));
      assert.ok(!e.message.includes("<html>"));
      return true;
    });
  }
});

test("a token echoed back by GitHub is not repeated", async () => {
  const body = JSON.stringify({ message: `bad ${TOKEN}` });
  await assert.rejects(dispatch(ENV, fakeFetch(401, body)), (e) => !e.message.includes(TOKEN));
});

test("a network error rejects without the token", async () => {
  const down = async () => {
    throw new TypeError(`fetch failed for ${TOKEN}`);
  };
  await assert.rejects(dispatch(ENV, down), (e) => /no answer/.test(e.message) && !e.message.includes(TOKEN));
});

test("a missing setting or secret rejects before any request", async () => {
  for (const key of Object.keys(ENV)) {
    const fetch = fakeFetch(204);
    await assert.rejects(dispatch({ ...ENV, [key]: "" }, fetch), new RegExp(key));
    assert.equal(fetch.calls.length, 0, key);
  }
});

test("the Worker has a scheduled handler and no fetch handler (no HTTP route)", () => {
  assert.equal(typeof worker.scheduled, "function");
  assert.equal(worker.fetch, undefined);
  assert.deepEqual(Object.keys(worker), ["scheduled"]);
});

test("the scheduled handler dispatches through the global fetch and fails the cron event on error", async () => {
  const saved = globalThis.fetch;
  try {
    globalThis.fetch = fakeFetch(204);
    await worker.scheduled({ cron: "17 9 * * MON,WED,FRI" }, ENV, {});
    assert.equal(globalThis.fetch.calls.length, 1);
    globalThis.fetch = fakeFetch(401, '{"message":"Bad credentials"}');
    await assert.rejects(worker.scheduled({ cron: "47 11 * * MON,WED,FRI" }, ENV, {}), /HTTP 401/);
  } finally {
    globalThis.fetch = saved;
  }
});
