---
name: paseo-resume
description: Procedure for automatically resuming a Paseo agent five minutes after the reset time when it has stopped on a rate limit or usage limit (usage limit / rate limit / limit reset). Covers checking the target agent's state and pending approvals, preventing duplicate sends, and creating and verifying a one-shot schedule. Always use when asked to resume or defer-resume a Paseo agent after its limit is lifted, e.g., "it stopped on a rate limit", "resume it once the limit resets", "limit reset at 23:10", "the usage limit hit, continue later", 「レート制限で止まった」「リセットされたら再開して」「23:10 に制限リセット」「使用制限がかかったから後で続けて」.
---

# Deferred Resume of a Paseo Agent After a Rate Limit Reset

When a Paseo agent stops on a rate limit, having a human keep re-prompting it until the reset time is unproductive. This procedure creates a schedule that fires once, five minutes after the reset time, and has a helper agent continue the target's existing conversation. See the paseo skill for the detailed specifications of the Paseo tools.

A confirmation is the fallback, not the default. The normal run goes from the user's message to an enabled, verified schedule without interrupting the user. The interruption budget is one question per run, and most runs need none.

## Default Path

Carry the whole flow through — identify, check state, read the reset time, ask at most once, create, pause, configure, verify, enable, report — without stopping for the user, unless one of the cases in "The Only Cases That Justify a Question" applies. The target is the one inference that is never made silently; every other open item either resolves from the record or joins the single question.

The question, when it is needed, is asked **once, after the read-only work of steps 1–3 and before the first side effect**. It carries every open item at that point: the target (only when it had to be inferred), the time zone, the reset time, and a limit notice that could not be corroborated. After that answer, do not ask again in the same run; interpret, execute, and put the interpretation and the verification results in the single final report.

### The Only Cases That Justify a Question

- The target cannot be taken from the user's message, so it has to be inferred.
- The time zone of the reset time can be read from neither the limit notice nor the user's message.
- The latest activity does not corroborate the limit notice, so the run cannot tell on its own whether continuing is wanted.
- No reset time is available.

If the target ID is explicit, the time zone and reset time are readable, and the limit notice is corroborated, create the schedule with no question at all.

### Stops, Not Questions

Check these internally and end the run with the single report. They are not reasons to ask, and the question must not be used to get around them.

- The target is `running` or has `requiresAttention`.
- The target has pending approvals.
- An active or paused schedule already targets the same agent.
- A question would be required but no user can answer (unattended run). Stop and report instead of guessing.

A configuration failure is not a question either. If a schedule was created, delete it; include the reason and the unverified items in the final report; and if the scheduled resume time has already passed, still do the single immediate send from step 5. The two outcomes are not exclusive.

## Key Premises (Why This Procedure)

- `create_heartbeat` cannot be used. A heartbeat re-prompts the caller itself and has no argument to specify a target agent. It assumes an agent-scoped session.
- `create_schedule` launches a new agent (the helper). Continuing the existing conversation is achieved by the helper sending to the target's agent ID with `paseo_send_agent_prompt`. `send_agent_prompt` can continue the target's existing conversation.
- Creating an agent-scoped schedule may inherit the caller's mode and provider settings and features. Check the approval mode and plan mode separately. Changing only the approval mode does not necessarily disable plan mode.
- Automatic review (blanket approval in OpenCode) applies to the helper's own MCP calls. It is distinct from approving the target agent's pending approvals, and approving the target's permissions is forbidden. Automatic review does not guarantee a successful resume; if it denies a call or asks for further approval, abort the send.
- The read-back verification in step 7 is what allows the run to proceed without user confirmation. Without it, a run could report success while the schedule fires with a default model, in plan mode, or with the placeholder prompt still in place.

## Helper Settings by Provider

Identify the helper's provider/model, and pass that provider, the target's `cwd`, and the model to use (as `settings.model`) to `paseo_inspect_provider`. The target agent and the helper do not necessarily use the same provider. Check the returned modes/features and the current argument specification of the MCP, then follow the section for the relevant provider.

Common to all providers:

- In the schedule MCP as of this writing, `create_schedule` has no mode argument; change it with `mode` in `update_schedule`. There are no arguments to change provider options or features. Do not guess and pass unpublished arguments such as `settings`, `providerOptions`, or `featureValues`. Even if extra arguments are accepted, the update may ignore them.
- `create_schedule` has no model argument either. Set the helper's model explicitly with `model` in `update_schedule` while the schedule is paused. Without it the new agent falls back to the provider's default model, which may be unrelated to the caller (for example, a small on-device VLM such as Reka Edge for OpenCode). Do not assume the model inherits from the caller.
- Set `mode` explicitly to the value in each section. After saving, confirm that the mode ID for the schedule's new-agent launch configuration (e.g., `target.config.modeId`) was saved.
- Rely on a setting that has no update path only when you can confirm, from the inherited settings and defaults, that it meets the conditions in each section. Do not judge the inherited value from a query without a model or from an empty features list alone.
- If the required mode or feature cannot be set and verified through the MCP, or the provider is disabled, abort creation. Do not compensate by changing the CLI, the SDK, global settings, or the settings of the caller or the target agent.

### Codex (`codex`)

- mode: `auto-review`. `auto` is Default Permissions, not the automatic review mode.
- Abort condition: `auto-review` is not offered or unavailable. Do not switch to `full-access`.
- Abort condition: the `plan_mode` feature is enabled. The current MCP cannot disable it, so proceed only when you can confirm that the inherited value is disabled. If the MCP supports feature updates, set it to disabled.
- Verification: mode is `auto-review` and `plan_mode` is disabled.

### Claude Code (`claude`)

- mode: `auto`. The model's classifier automatically reviews permission requests. Change to `auto` even when `plan` is inherited. Do not reuse Codex's `auto-review` or `plan_mode` feature.
- Abort condition: `auto` is not offered or unavailable. Do not switch to `bypassPermissions`.
- Abort condition: approval prompts remain, for example because of explicit ask rules or MCP tools that require user interaction, so the four required tools cannot run unattended.
- Verification: mode is `auto`, not `plan`.

### OpenCode (`opencode`)

- mode: `build` (if it exists in the list). The mode selects which agent to use; it does not specify automatic review.
- Permissions: not restricted. OpenCode has no automatic review mechanism, so unlike Codex and Claude Code, blanket approval through `auto_accept` is allowed as an exception. To keep the helper from stopping on a pending approval, `auto_accept` is always `true`.
- Abort condition: the inherited `auto_accept` cannot be confirmed to be `true` (`false` or unknown). The current MCP cannot set it, so judge by the inherited value. If the MCP supports feature updates, set `true` explicitly.
- Verification: mode is `build`, `auto_accept` is `true`, and `target.config.model` is the explicitly set model.
- The only safeguard is the prohibition in the prompt. State explicitly in the final report that there are no runtime constraints.

Sources for these specifications: [Codex Auto-review](https://learn.chatgpt.com/docs/sandboxing/auto-review), [Claude Code permission modes](https://code.claude.com/docs/en/permission-modes), [OpenCode agents](https://opencode.ai/docs/agents/), [Paseo provider options](https://github.com/getpaseo/paseo/blob/main/public-docs/sdk/provider-options.md). At run time, the tool specifications and provider information of the connected Paseo take precedence.

## Procedure

### 0. Check the Paseo MCP

- First confirm that the Paseo MCP tools are visible. If they are not, report this to the user and stop.
- If the MCP is not visible, do not switch to the CLI or any other means of operation.
- Confirm that you can use the required create, update, pause, verify, enable, and delete tools, and handle the provider-specific settings above. If it turns out that a required setting cannot be specified or verified, do not create the schedule.

### 1. Identify the Target (Read-Only)

- If an agent ID (or short ID) is in the user's message, use it and do not ask.
- If not, infer the agent that stopped on a limit from `paseo_list_agents` → `paseo_get_agent_status` / `paseo_get_agent_activity`.
- A send to the wrong agent cannot be undone. An inferred target is therefore carried into the single question in step 4; do not ask here, and do not create anything yet.
- If no user can answer, stop and report instead of guessing.

### 2. Check the State Beforehand (Read-Only)

To prevent duplicate sends and destroying work in progress, check four things before creating.

- `paseo_get_agent_status`: if the status is running, or `requiresAttention` is set, do not create or send (a running turn would be replaced by `send_agent_prompt`).
- `paseo_get_agent_activity`: confirm that the latest activity ends with a limit notice (to corroborate the reason for stopping). Record the absolute date, time, and time zone at which the activity was read; step 6 needs it. If the notice cannot be corroborated, that becomes an item for the single question in step 4.
- `paseo_list_pending_permissions`: if the target has pending approvals, do not create a schedule; report this to the user.
- `paseo_list_schedules`: if an active or paused schedule already targets the same agent, do not create a second one. Report the existing schedule ID and, when it has one, its next run time, then stop. A schedule record carries no target agent ID, so match on the `name` convention `resume-<target short-id>-agent` or on the target's agent ID appearing in the prompt. Treat a schedule that still holds the placeholder prompt as a duplicate too.

If any of these cannot be retrieved, do not create or send while the state is unknown. If approval is denied, do not retry the same operation or work around it by another route; report the items that could not be retrieved and stop. These outcomes are not resolved by asking the user for permission to continue; the one item from this step that the question may cover is an uncorroborated limit notice.

### 3. Read the Reset Time and Time Zone (Read-Only)

- Read the reset time from the user's message and from the limit notice. Example: "resets at 23:10", "resets 6:30am (UTC)".
- Read the time zone from the limit notice when it states one, otherwise from the user's message. When the two disagree, prefer the notice, which is the provider's own clock, and carry the conflict into the final report. Do not silently assume the execution environment's time zone.
- Note whether the reset time is missing and whether the time zone is unreadable. Each of those becomes an item for the question in step 4. The scheduled resume time and the cron are computed in step 5, not here.

### 4. Ask the Single Question, If Any

- Ask only when steps 1–3 left an item open: an inferred target, an unreadable time zone, a missing reset time, or an uncorroborated limit notice.
- Ask once, after the read-only work and before anything is created or sent. Put every open item in that one question.
- Say what an uncorroborated notice means for the helper: it will rely on the recorded observation time instead of on matching the notice text.
- When the question was asked, repeat the four checks of step 2 against the confirmed target immediately before the first side effect. The answer may name a different agent, and time passes while it is awaited. These are re-checks, not a second question.
- A re-check that finds the target no longer waiting on a limit is not a question and not a reason to continue: if a corroborated limit notice is no longer the latest activity, or activity after the `Observed at` time shows the target was already resumed, stop and report that it appears already resumed or that the situation changed. When the notice was never corroborated and the user chose to continue, only the second condition applies. In an immediate-send run there is no helper to catch this later, so this check is the only safeguard.
- After the answer, do not ask again in this run. If nothing was open, ask nothing and go straight to step 5.
- If a re-check hits a stop condition, report and stop. If no user can answer, stop and report.

### 5. Decide the Scheduled Resume Time

- The scheduled resume time is the reset date and time confirmed in steps 3–4 plus five minutes. Example: reset at 2026-09-23 23:10 JST → resume at 23:15 JST the same day. When the addition crosses a day, month, or year boundary, use the resulting date and time.
- Even if the reset time is already in the past, create the schedule at the scheduled resume time as long as that is in the future. Do not restart the five-minute count from the time the request was received.
- If the scheduled resume time has already been reached, send `paseo_send_agent_prompt` directly and exactly once, after repeating the status, activity, and pending-approval checks immediately before the send as described in step 4, and report the result. Do not also create a schedule in that run. No question is needed for the immediate send itself; the question in step 4, if any, already covered the target.

### 6. Create the Schedule

To keep the resume prompt from being sent with an unverified launch configuration, create the schedule with a placeholder prompt, and finish configuration and verification while it is paused. If the scheduled resume time arrives before the configuration is verified, delete the schedule and use the immediate send in step 5 instead.

1. Create a one-shot new-agent schedule with `paseo_create_schedule`. Use the following placeholder as the initial prompt.

   ```
   This schedule is under configuration verification. Do not call any tools, send to any agent,
   edit the repository, or approve any permissions. Report "under configuration verification" and finish.
   ```

2. Using the returned schedule ID, immediately pause it with `paseo_pause_schedule`. Confirm with `paseo_inspect_schedule` that it is paused and has not fired. If the placeholder prompt has already fired, delete the schedule and stop; do not rerun with the same schedule.
3. While it is paused, set the helper's provider and model explicitly with `paseo_update_schedule` (`provider` and `model`), and set the provider-specific mode. If updating the required permissions or features is supported by the current MCP, set those as well. Finally, replace `prompt` with the helper template below.
4. Enable it with `paseo_resume_schedule` only if it passes the verification in step 7. If an update or verification fails, delete the schedule with `paseo_delete_schedule`, include the reason and the items that could not be verified in the final report, and — when the scheduled resume time has already passed — do the single immediate send in step 5 after the deletion. Do not leave a paused schedule behind. If the pause operation itself fails, do not replace the prompt with the real one; delete the schedule and stop.

If `paseo_delete_schedule` itself fails, do not enable the schedule. Include its ID in the final report for manual deletion; that is the one case where the run leaves a schedule behind. The immediate send in step 5 may still proceed only because the leftover schedule is paused and cannot fire; if its paused state cannot be confirmed, do not send.

Common settings at creation:

- `cron`: build a one-shot cron from the scheduled resume time in step 5. Example: reset at 2026-09-23 23:10 JST → resume at 23:15 JST the same day → `15 23 23 9 *`. If the reset is at 2026-09-30 23:58 JST, the resume is at 2026-10-01 00:03 JST in the next month → `3 0 1 10 *`.
- `timezone`: the one determined in steps 3–4 (e.g., `Asia/Tokyo`)
- `maxRuns: 1`
- `expiresIn`: a relative duration that lasts until the scheduled resume time with at least one hour of margin after firing. A one-shot cron fires once a year, so without an expiry a meaningless schedule would remain.
- Helper settings: provider and model do not reliably inherit from the caller; pass the provider at creation, then set the concrete model explicitly with `update_schedule` and confirm the saved values. `cwd` is the target agent's cwd, with `isolation: local`. Mode and features follow the provider-specific settings above.
- `name`: `resume-<target short-id>-agent`. Keep this form; step 2 matches on it to detect duplicates.

Helper prompt template (fill in the target ID, the limit notice, the absolute time you read the activity, and the scheduled resume date and time):

```
Resume the target agent (<agent-id>) at or after <scheduled resume date, time, and time zone>.
Confirmed limit notice: <the limit notice and information identifying when it occurred>
Observed at: <absolute date, time, and time zone at which the latest activity was read>
Do not edit the repository, and do not approve permissions for the target or any other agent.
Use only the following four Paseo MCP tools. If your own automatic review denies a call, or a tool
approval prompt, a retrieval error, or an unknown state arises, do not send; report the reason and finish.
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

When the limit notice could not be corroborated and the user chose to continue anyway, make two substitutions. Label the notice `Reported limit notice (not corroborated):` instead of `Confirmed limit notice:`, so the helper does not treat it as verified. Then replace item 2 with: check the latest activity; if any activity newer than the `Observed at` time exists, or there are signs the target has been resumed since the `Observed at` time, do nothing and finish; otherwise continue to item 3.

The helper is forbidden to edit or to approve the target's permissions in order to protect the target's dirty worktree (uncommitted changes in progress). Distinguish the prohibition in the prompt from constraints on execution permissions, and do not assert that the environment cannot be edited. In OpenCode there are no constraints on execution permissions, and the prohibition in the prompt is the only safeguard.

### 7. Verify After Creation

Before enabling, check the following with `paseo_inspect_schedule`. Read the returned new-agent launch configuration. Do not conclude that a setting took effect only because the update request returned success.

- cron and timezone are as intended
- `maxRuns=1`, and the expiry leaves at least one hour of margin after firing
- It is paused and has not fired, and the prompt is the real template, filled in with the observed time
- When the notice could not be corroborated, the prompt carries `Reported limit notice (not corroborated):` and the substituted item 2
- provider/model/cwd and the provider-specific mode are as intended, and `target.config.model` contains the explicitly set model rather than being empty or a provider default
- The verification items in the relevant provider section can be confirmed, including inherited settings and defaults

If any item cannot be confirmed, delete the schedule and include the reason and the unverified items in the final report. When the scheduled resume time has already passed, do the single immediate send in step 5 after the deletion. While paused, `nextRunAt` may be empty, so do not treat an empty value as a date mismatch. Confirm the intended next fire time from cron/timezone, and right before enabling, confirm again that the scheduled resume time is in the future.

After enabling, check the state again with `paseo_inspect_schedule`. If it has not fired, confirm that `nextRunAt` matches the scheduled resume time (five minutes after the reset time) (mind the UTC notation: 2026-09-23 23:15 JST = 14:15Z). If they do not match, pause it so it cannot fire at the wrong time, then delete it; if the pause itself fails, leave it alone and report the schedule ID, the mismatch, and that it remains enabled and may fire at the wrong time. If the deletion fails after a successful pause, report the schedule ID, the mismatch, and that it is paused and must be deleted by hand. If it has already fired, report that fact and do not resend.

The run ends with a single report; a run that stops early uses that same report. Include: the schedule ID (or the fact that the resume was sent immediately), the target ID, the scheduled resume date and time with the time zone used and where it came from, the helper's provider/model/mode, and the verification results. Say so when anything was inferred rather than stated by the user, when the limit notice was not corroborated, and when the notice and the user disagreed on the time zone. For OpenCode, also report that there are no runtime constraints and only the prohibition in the prompt. This verifies the launch configuration; it does not confirm the effective permissions after firing or a successful resume. Automatic review may also deny calls, so do not assert "it will definitely resume" or "it has resumed".

Confirming the resume after firing is outside the scope of this procedure. Only when the user explicitly asks, check the target's status/activity and report whether it succeeded.

## Prohibitions

- Ask at most once per run, and only for the cases listed in "The Only Cases That Justify a Question". Do not ask about a target the user named, about a time zone or reset time that is readable, or about a limit notice that is corroborated.
- Do not create a second schedule for an agent that already has an active or paused one.
- Do not send a prompt while the target is running, requires attention, or has pending approvals.
- Do not leave an enabled schedule in place while also sending immediately. Creating, deleting, and then sending after a failed setup is the only allowed combination, and the schedule must be gone or confirmed paused before the send.
- Do not assert "resumed" before verifying the run.
- Do not allow the helper to change the target's worktree or approve permissions.
- Do not resolve a denial by the helper's automatic review or the target's pending approvals by retrying, using another route such as the CLI, or bypassing approval.
- Do not enable a schedule whose settings are unverified. Do not compensate by changing the permissions of the target agent or the caller.
- Do not leave a paused schedule behind after a failed setup. Only a failed `paseo_delete_schedule` may leave one, and then its ID is reported for manual deletion.
