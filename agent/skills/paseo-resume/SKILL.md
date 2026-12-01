---
name: paseo-resume
description: Procedure for automatically resuming a Paseo agent five minutes after the reset time when it has stopped on a rate limit or usage limit (usage limit / rate limit / limit reset). Covers checking the target agent's state and pending approvals, preventing duplicate sends, and creating and verifying a one-shot heartbeat on the calling agent that sends the resume prompt to the target. Always use when asked to resume or defer-resume a Paseo agent after its limit is lifted, e.g., "it stopped on a rate limit", "resume it once the limit resets", "limit reset at 23:10", "the usage limit hit, continue later", 「レート制限で止まった」「リセットされたら再開して」「23:10 に制限リセット」「使用制限がかかったから後で続けて」.
---

# Deferred Resume of a Paseo Agent After a Rate Limit Reset

When a Paseo agent stops on a rate limit, having a human keep re-prompting it until the reset time is unproductive. This procedure creates a one-shot heartbeat on the agent that runs it, five minutes after the reset time. When the heartbeat fires, that same agent checks the target's state and sends the resume prompt to the target's existing conversation. No new agent is created. See the paseo skill for the detailed specifications of the Paseo tools.

A confirmation is the fallback, not the default. The normal run goes from the user's message to a verified heartbeat without interrupting the user. The interruption budget is one question per run, and most runs need none.

## Default Path

Carry the whole flow through — identify, check state, read the reset time, ask at most once, create, verify, report — without stopping for the user, unless one of the cases in "The Only Cases That Justify a Question" applies. The target is the one inference that is never made silently; every other open item either resolves from the record or joins the single question.

The question, when it is needed, is asked **once, after the read-only work of steps 1–3 and before the first side effect**. It carries every open item at that point: the target (only when it had to be inferred), the time zone, the reset time, and a limit notice that could not be corroborated. After that answer, do not ask again in the same run; interpret, execute, and put the interpretation and the verification results in the single final report.

### The Only Cases That Justify a Question

- The target cannot be taken from the user's message, so it has to be inferred.
- The time zone of the reset time can be read from neither the limit notice nor the user's message.
- The latest activity does not corroborate the limit notice, so the run cannot tell on its own whether continuing is wanted.
- No reset time is available.

If the target ID is explicit, the time zone and reset time are readable, and the limit notice is corroborated, create the heartbeat with no question at all.

### Stops, Not Questions

Check these internally and end the run with the single report. They are not reasons to ask, and the question must not be used to get around them.

- The target is `running` or has `requiresAttention`.
- The target has pending approvals.
- A question would be required but no user can answer (unattended run). Stop and report instead of guessing.

A creation or verification failure is not a question either. If a heartbeat was created, delete it; include the reason and the unverified items in the final report. If the scheduled resume time has already passed and the heartbeat is confirmed deleted, still do the single immediate send from step 5. If the heartbeat cannot be confirmed deleted, do not send; report its ID and its actual state from the response. Only an active heartbeat with `lastRunAt` null may still fire; a `completed` heartbeat, or an active one whose `lastRunAt` is set under `maxRuns: 1`, will not fire again.

## Key Premises (Why This Procedure)

- `create_heartbeat` requires an agent-scoped session and targets the caller itself. No new agent is created, so there is no provider, model, mode, or feature configuration to inspect, and there is no placeholder, pause, or enable step.
- A heartbeat is stored as an agent-targeted schedule, but the schedule MCP tools (`list_schedules`, `inspect_schedule`, `update_schedule`, `pause_schedule`, `resume_schedule`, `delete_schedule`) hide or reject agent-targeted records. The only heartbeat tools are `create_heartbeat` and `delete_heartbeat`. The create response is a full summary (id, name, prompt, cadence, target, status, nextRunAt, lastRunAt, expiresAt, maxRuns) and is the only verification available; there is no way to inspect the heartbeat after creation.
- Repeating `create_heartbeat` with the same `name` and the same target updates the existing non-completed heartbeat in place instead of creating a duplicate. The name convention is therefore load-bearing.
- The update keeps the previous run history. With `maxRuns: 1`, an active heartbeat that already has a completed run cannot fire again even though `status` is `active` and `nextRunAt` is set, because the scheduler skips a schedule whose completed-run count has reached `maxRuns`. The create response must therefore show `lastRunAt` null.
- A heartbeat fires as a system-injected turn on the calling agent. If that agent has an in-flight run at the fire moment, the run is recorded as failed and the turn does not start; failed runs count toward `maxRuns`, so a one-shot heartbeat is not retried. Archiving the caller completes and cancels its heartbeats.
- The fire-time turn runs under the calling agent's current mode and permissions. If the send needs approval, is denied, or the agent is waiting for input, the resume does not happen unattended. The prompt must tell the agent to report and finish rather than retry.
- The heartbeat prompt is delivered as system-injected context (`<paseo-system>`), not as a user turn. Write it as a self-contained instruction; do not rely on the user reading it.
- Because the heartbeat cannot be inspected later, the run cannot confirm that it fired or that the send succeeded. Do not assert a successful resume.

At run time, the connected Paseo tool specifications and behavior take precedence over this description.

## Procedure

### 0. Check the Paseo MCP and Agent Scope

- First confirm that the Paseo MCP tools are visible. If they are not, report this to the user and stop.
- Confirm that `create_heartbeat` and `delete_heartbeat` are available. If they are not, report and stop.
- Confirm that the session is agent-scoped: `create_heartbeat` needs the caller's agent ID. If the tool is missing, or it fails with an agent-scope error, report and stop. Do not fall back to a new-agent schedule, the CLI, a background sleep, or any other mechanism.
- Confirm that you can use `get_agent_status`, `get_agent_activity`, `list_pending_permissions`, and `send_agent_prompt`. If a required tool cannot be used, do not create.

### 1. Identify the Target (Read-Only)

- If an agent ID (or short ID) is in the user's message, use it and do not ask.
- If not, infer the agent that stopped on a limit from `paseo_list_agents` → `paseo_get_agent_status` / `paseo_get_agent_activity`.
- A send to the wrong agent cannot be undone. An inferred target is therefore carried into the single question in step 4; do not ask here, and do not create anything yet.
- If no user can answer, stop and report instead of guessing.

### 2. Check the State Beforehand (Read-Only)

To prevent duplicate sends and destroying work in progress, check three things before creating.

- `paseo_get_agent_status`: if the status is running, or `requiresAttention` is set, do not create or send (a running turn would be replaced by `send_agent_prompt`).
- `paseo_get_agent_activity`: confirm that the latest activity ends with a limit notice (to corroborate the reason for stopping). Record the absolute date, time, and time zone at which the activity was read; step 6 needs it. If the notice cannot be corroborated, that becomes an item for the single question in step 4.
- `paseo_list_pending_permissions`: if the target has pending approvals, do not create a heartbeat; report this to the user.

If any of these cannot be retrieved, do not create or send while the state is unknown. If approval is denied, do not retry the same operation or work around it by another route; report the items that could not be retrieved and stop. These outcomes are not resolved by asking the user for permission to continue; the one item from this step that the question may cover is an uncorroborated limit notice.

### 3. Read the Reset Time and Time Zone (Read-Only)

- Read the reset time from the user's message and from the limit notice. Example: "resets at 23:10", "resets 6:30am (UTC)".
- Read the time zone from the limit notice when it states one, otherwise from the user's message. When the two disagree, prefer the notice, which is the provider's own clock, and carry the conflict into the final report. Do not silently assume the execution environment's time zone.
- Note whether the reset time is missing and whether the time zone is unreadable. Each of those becomes an item for the question in step 4. The scheduled resume time and the cron are computed in step 5, not here.

### 4. Ask the Single Question, If Any

- Ask only when steps 1–3 left an item open: an inferred target, an unreadable time zone, a missing reset time, or an uncorroborated limit notice.
- Ask once, after the read-only work and before anything is created or sent. Put every open item in that one question.
- Say what an uncorroborated notice means for the heartbeat turn: it will rely on the recorded observation time instead of on matching the notice text.
- When the question was asked, repeat the three checks of step 2 against the confirmed target immediately before the first side effect. The answer may name a different agent, and time passes while it is awaited. These are re-checks, not a second question.
- A re-check that finds the target no longer waiting on a limit is not a question and not a reason to continue: if a corroborated limit notice is no longer the latest activity, or activity after the `Observed at` time shows the target was already resumed, stop and report that it appears already resumed or that the situation changed. When the notice was never corroborated and the user chose to continue, only the second condition applies. In an immediate-send run there is no heartbeat to catch this later, so this check is the only safeguard.
- After the answer, do not ask again in this run. If nothing was open, ask nothing and go straight to step 5.
- If a re-check hits a stop condition, report and stop. If no user can answer, stop and report.

### 5. Decide the Scheduled Resume Time

- The scheduled resume time is the reset date and time confirmed in steps 3–4 plus five minutes. Example: reset at 2026-09-23 23:10 JST → resume at 23:15 JST the same day. When the addition crosses a day, month, or year boundary, use the resulting date and time.
- Even if the reset time is already in the past, create the heartbeat at the scheduled resume time as long as that is in the future. Do not restart the five-minute count from the time the request was received.
- If the scheduled resume time has already been reached, send `paseo_send_agent_prompt` directly and exactly once, after repeating the status, activity, and pending-approval checks immediately before the send as described in step 4, and report the result. Do not also create a heartbeat in that run. No question is needed for the immediate send itself; the question in step 4, if any, already covered the target.
- The heartbeat fires once. If the calling agent is mid-turn or blocked by a permission request at that moment, the run fails and is not retried. State this in the final report; do not promise a resume.

### 6. Create the Heartbeat

There is no pause step. Create the heartbeat with the final prompt so it is active immediately.

1. Call `paseo_create_heartbeat` with the settings below. Do not create it with a placeholder prompt.
2. The tool returns the stored summary. If the call fails, report the reason and stop; do not fall back.
3. If the call succeeds, verify it in step 7. Do not create a second heartbeat in the same run.

Settings:

- `prompt`: the heartbeat prompt template below, filled in with the target ID, the limit notice, the absolute time you read the activity, and the scheduled resume date and time.
- `cron`: build a one-shot date cron from the scheduled resume time in step 5. Example: reset at 2026-09-23 23:10 JST → resume at 23:15 JST the same day → `15 23 23 9 *`. If the reset is at 2026-09-30 23:58 JST, the resume is at 2026-10-01 00:03 JST in the next month → `3 0 1 10 *`. Do not use a cron without the date fields; it would fire on the next matching day, not at the intended date.
- `timezone`: the one determined in steps 3–4 (e.g., `Asia/Tokyo`).
- `name`: `resume-<target short-id>-agent`. Keep this form; repeating it with the same target updates the heartbeat instead of duplicating it.
- `maxRuns`: 1.
- `expiresIn`: a relative duration that lasts until the scheduled resume time with at least one hour of margin after firing. A one-shot date cron fires once a year, so without an expiry a meaningless heartbeat would remain.

Prompt template (fill in the target ID, the limit notice, the absolute time you read the activity, and the scheduled resume date and time):

```
This is the scheduled resume heartbeat for target agent (<agent-id>) at or after <scheduled resume date, time, and time zone>.
Confirmed limit notice: <the limit notice and information identifying when it occurred>
Observed at: <absolute date, time, and time zone at which the latest activity was read>
Do not edit files, and do not approve permissions for the target or any other agent. Do not do other work.
Use only the following four Paseo MCP tools. If a permission prompt, a denial, a retrieval error, or an unknown state arises, do not send; report the reason and finish.
Do not retry a denied operation or work around it by another route such as the CLI.

1. Check the target's state with get_agent_status. If it is running or requiresAttention,
   do nothing; report the reason and finish.
2. Check the latest activity with get_agent_activity. If the confirmed limit notice cannot be
   corroborated, or any activity newer than the "Observed at" time shows the target has already
   been resumed, do nothing; report and finish.
3. If list_pending_permissions shows pending approvals for the target, do not send; report and finish.
4. Only if 1–3 all pass, send the following sentence exactly once with send_agent_prompt:
   "The rate limit has been reset. Please continue the work that was interrupted."
5. Do not resend even if the send result is unknown. Report in one paragraph whether you sent,
   did not send, or the result is unknown, and why, then finish.
```

When the limit notice could not be corroborated and the user chose to continue anyway, make two substitutions. Label the notice `Reported limit notice (not corroborated):` instead of `Confirmed limit notice:`, so the heartbeat turn does not treat it as verified. Then replace item 2 with: check the latest activity; if any activity newer than the `Observed at` time exists, or there are signs the target has been resumed since the `Observed at` time, do nothing and finish; otherwise continue to item 3.

The heartbeat turn is forbidden to edit files or to approve the target's permissions. This keeps the run to a single send and avoids side effects in the calling agent's workspace. Distinguish the prohibition in the prompt from constraints on execution permissions, and do not assert that the environment cannot be edited. The prohibition in the prompt is the only safeguard when the calling agent's mode allows writes.

### 7. Verify the Create Response

Because heartbeats cannot be inspected after creation, the create response is the only evidence. Read the returned summary directly; do not conclude that a setting took effect only because the call returned success.

- `id` is present.
- `name` is `resume-<target short-id>-agent`.
- `prompt` is the real template, filled in with the target ID, the limit notice, the observed time, and the scheduled resume date and time.
- When the notice could not be corroborated, the prompt carries `Reported limit notice (not corroborated):` and the substituted item 2.
- `cadence.type` is `cron`, `cadence.expression` is the intended one-shot cron, and `cadence.timezone` is the intended time zone.
- `target.type` is `agent`; the tool sets it to the calling agent.
- `status` is `active`, `maxRuns` is 1, and `expiresAt` leaves at least one hour of margin after the scheduled resume time.
- `nextRunAt` matches the scheduled resume time (mind the UTC notation: 2026-09-23 23:15 JST = 14:15Z).
- `lastRunAt` is null. With `maxRuns: 1`, a heartbeat whose response already carries a run history will not fire again.

If any item cannot be confirmed, delete the heartbeat with `paseo_delete_heartbeat` and include the reason and the unverified items in the final report. If the response shows `lastRunAt` is set or `status` is `completed`, report that fact and do not resend. Otherwise, if the deletion succeeded and the scheduled resume time has already passed, do the single immediate send in step 5. If the deletion succeeded, say that no heartbeat remains. If the deletion failed, do not send; report the heartbeat ID and the actual state from the response. Only an active heartbeat with `lastRunAt` null may still fire; a `completed` heartbeat, or an active one whose `lastRunAt` is set under `maxRuns: 1`, will not fire again.

### 8. Report

The run ends with a single report; a run that stops early uses that same report. Include: the heartbeat ID, the target ID, the scheduled resume date and time with the time zone used and where it came from, the observed-at time, and the verification results. For a run that sent immediately, say that the resume was sent immediately and no heartbeat was created. Say so when anything was inferred rather than stated by the user, and when the notice and the user disagreed on the time zone.

State the limits of what was verified: the heartbeat is a one-shot that runs on this agent; archiving this agent cancels it; if this agent is mid-turn or blocked by a permission request at the scheduled time, the run fails and is not retried; the heartbeat cannot be inspected after creation, so the fire and its outcome cannot be confirmed. When the notice could not be corroborated, say so. If a heartbeat for the same target may have been created outside this procedure (by another agent or under a different name), say that this run cannot detect it. Do not assert "it will definitely resume" or "it has resumed".

Confirming the resume after firing is outside the scope of this procedure. Only when the user explicitly asks, check the target's status/activity and report whether it succeeded.

## Prohibitions

- Ask at most once per run, and only for the cases listed in "The Only Cases That Justify a Question". Do not ask about a target the user named, about a time zone or reset time that is readable, or about a limit notice that is corroborated.
- Do not create a second heartbeat for the same target from this agent; use the same name so the create updates the existing one.
- Do not send a prompt while the target is running, requires attention, or has pending approvals.
- Do not leave an active heartbeat in place while also sending immediately. Creating, deleting, and then sending after a failed setup is the only allowed combination, and the heartbeat must be confirmed deleted before the send.
- Do not assert "resumed" before verifying the run.
- Do not let the heartbeat turn edit files or approve permissions.
- Do not resolve a denial by retrying, using another route such as the CLI, or bypassing approval.
- Do not leave a heartbeat whose create response is unverified. Delete it; if deletion fails, report its ID.
- Do not fall back to a new-agent schedule, the CLI, background sleep, or any other mechanism when the heartbeat cannot be created. Report and stop.
- Do not rely on the schedule tools to inspect, pause, resume, update, or delete a heartbeat; only `create_heartbeat` and `delete_heartbeat` operate on it.
- Do not change the permissions of the target agent or the caller to make the heartbeat work.
