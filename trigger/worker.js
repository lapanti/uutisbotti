// Cloudflare Worker that starts the `feed` workflow through GitHub's API three times a day.
//
// GitHub's own `schedule` trigger never fired in this repository (see README, "Ajastus"), while
// manual `workflow_dispatch` runs work. This Worker sends that same dispatch on a Cloudflare cron
// trigger. state.json still prevents duplicates, so it is harmless if GitHub's schedule also runs.
//
// Secret GITHUB_TOKEN: a fine-grained token limited to this repository with
// "Actions: Read and write". Never logged.

const REPO = "lapanti/uutisbotti";
const WORKFLOW = "feed.yml";

export default {
  async scheduled(_controller, env) {
    if (!env.GITHUB_TOKEN) throw new Error("GITHUB_TOKEN secret is not set");
    const res = await fetch(
      `https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${env.GITHUB_TOKEN}`,
          Accept: "application/vnd.github+json",
          "X-GitHub-Api-Version": "2022-11-28",
          "User-Agent": "uutisbotti-trigger",
        },
        body: JSON.stringify({ ref: "main" }),
      },
    );
    // 204 No Content on success. The error body names the problem, never the token.
    if (res.status !== 204) {
      throw new Error(`dispatch failed: HTTP ${res.status} ${(await res.text()).slice(0, 300)}`);
    }
    console.log(`dispatched ${WORKFLOW} on main`);
  },
};
