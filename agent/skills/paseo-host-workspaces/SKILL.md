---
name: paseo-host-workspaces
description: Procedure for creating workspaces and launching agents on a Paseo host other than the current daemon without splitting a repository into a duplicate project. Use whenever you delegate work to another Paseo host or isolated sandbox, create a worktree that must stay under its repository's project, or diagnose a Paseo project that appears twice (for example pxna and pxna-redesign-clients). Covers target-host project lookup, registering the main checkout first, passing projectId to workspace creation, passing the destination workspaceId and serverId to create_agent, verifying that no extra project appeared, and cleaning up an already-split project. Triggers include 「別ホストで」「isolated ホスト」「worktree を同じプロジェクトに」「プロジェクトが分かれた」「別ホストの立ち上げ」, "cross-host", and "remote Paseo host".
---

# Paseo: Work on Another Host Without Splitting the Project

## Why this procedure exists

Paseo's project and workspace records live in the daemon, not in git.

- Two hosts that see the same repository—through a shared mount or through separate clones—still have separate project registries. They can see the same branches and remote, but their workspace records never sync.
- A project is allocated by its `rootPath`. Opening a directory that is not already a project root—most commonly an existing git worktree—creates a new project rooted at that directory.
- The git remote only derives a `projectKey` used to group the same repository across hosts for display. It does not merge project or workspace records.
- A worktree stays under its repository's project only when the workspace is created with the owning project's `projectId`, or when the worktree is a Paseo-owned worktree under the configured worktree root and inherits the source project.

The classic symptom: the main checkout `pxna` and the manually created worktree `pxna-redesign-clients` share the same git remote but appear as two projects. The worktree is not "lost"; it was registered from its path without a `projectId`.

All IDs are host-local. A project ID or workspace ID from the current daemon is meaningless on another host. Always resolve them on the destination.

## Preconditions

- You can reach the target host through Paseo (a `serverId` from `list_hosts`) or through the CLI with `--host <endpoint>`. In the commands below, `$TARGET` is a CLI endpoint such as `host:port`, an SSH URI, or a pairing URL—not a `serverId`.
- The target daemon is running and sees the repository at the same or an equivalent path. Remote paths are interpreted by the target daemon, not by your local shell.
- If the target is not registered with the calling daemon, add it first:

  ```bash
  paseo host add <connection> --label <name>
  paseo host ls --json
  ```

  The desktop app may also connect to hosts that this daemon's `list_hosts` does not know. In that case take the `serverId` and endpoint from the user or the app.

## Procedure

### 1. Resolve the target project (read-only)

Find the project whose `path` is the **main checkout** (the repository root), not the worktree.

```bash
paseo --host "$TARGET" project ls --json
```

If you only have MCP tools, inspect a known workspace on the target, or create an anchor workspace at the main checkout and inspect it for the `projectId`:

```text
create_workspace({ serverId, isolation: "local", path: "/path/to/main-checkout" })
inspect_workspace({ serverId, workspaceId })
```

The anchor workspace is only a way to read the project ID through MCP; keep it if work belongs on the main checkout, otherwise archive it after reading. The important field is the project's root path; the display name may have been manually renamed.

Then choose one:

- **Project exists** — record its `projectId`.
- **No project for the main checkout** — register the main checkout as a project:

  ```bash
  paseo --host "$TARGET" project create /path/to/main-checkout --json
  ```

- **The main checkout is not present on the target** — stop and report. Do not register a worktree as the project root just to make the workspace creation succeed.

### 2. Create or reuse the workspace under that project

Always pass `--project` (CLI) or `projectId` (MCP). This is the step that prevents the split.

**New worktree managed by Paseo**

```bash
paseo --host "$TARGET" workspace create \
  --isolation worktree \
  --project "$PROJECT_ID" \
  --path /path/to/main-checkout \
  --mode branch-off \
  --new-branch my-branch \
  --base origin/main \
  --json
```

Use `--mode checkout-branch --branch <name>` for an existing branch, or `--mode checkout-pr --pr-number <n>` for a change request. In worktree mode, `--path` is the **source checkout**, not the new worktree directory. When `--path` is omitted, Paseo resolves the source from the project's root; supplying it explicitly is safer when the target has several checkouts.

**Existing worktree already on disk**

```bash
paseo --host "$TARGET" workspace create \
  --isolation local \
  --project "$PROJECT_ID" \
  --path /path/to/existing-worktree \
  --title "task title" \
  --json
```

`--isolation local` is correct here because the path is the existing directory. Paseo still records the workspace as a worktree by reading git.

Do not use `--isolation worktree --path /path/to/existing-worktree` for an existing worktree: that asks Paseo to create a new managed worktree from the existing one.

**Existing main checkout**

```bash
paseo --host "$TARGET" workspace create \
  --isolation local \
  --project "$PROJECT_ID" \
  --path /path/to/main-checkout \
  --json
```

**MCP equivalent**

Call `create_workspace` with `serverId`, `projectId`, the same `isolation`, and the same path or branch fields.

If a workspace for that exact directory already exists on the target, reuse it instead of creating a duplicate. Reusing is fine; creating a second workspace on the same directory is allowed but unnecessary for a delegated task.

### 3. Launch the agent in that destination workspace

For MCP, pass both the destination `serverId` and the destination `workspaceId`:

```json
{
  "serverId": "srv_target",
  "workspaceId": "wks_target",
  "title": "verification",
  "provider": "<provider/model>",
  "initialPrompt": "..."
}
```

For the CLI, run against the target and the workspace:

```bash
paseo --host "$TARGET" run \
  --workspace "$WORKSPACE_ID" \
  --provider <provider/model> \
  "<prompt>"
```

Omitting `workspaceId` on a cross-host `create_agent` lets the destination provision a workspace from the cwd, which is exactly how the split reappears. Keep the destination's `serverId`, `workspaceId`, and the returned `agentId` together; later prompts must use the same pair.

### 4. Verify that no extra project appeared

Run these checks immediately after creation:

```bash
paseo --host "$TARGET" project ls --json
paseo --host "$TARGET" workspace ls --json
```

Expected:

- The project list has no new entry rooted at the worktree path.
- The new workspace's `project` is the main project's name.
- The workspace cwd and branch are the intended ones.

For an exact identity check, inspect the workspace with MCP:

```json
{ "serverId": "srv_target", "workspaceId": "wks_target" }
```

The returned `projectId` must equal `PROJECT_ID`. Check `kind`, `mainRepoRoot`, and `branch` as well. The CLI create response may report only the project display name, so use `inspect_workspace` (or the target's project list) when you need the exact ID.

If the project list gained an entry rooted at the worktree, the workspace went into a new project. Archive it and recreate it with `--project`; renaming the duplicate does not merge anything.

### 5. Repair an already-split project

Paseo has no "move workspace to another project" or "merge projects" operation. Do not pretend a rename fixes the split.

1. If the split workspace has work worth keeping, create a new workspace under the correct project pointing at the same existing worktree (step 2). Sessions and terminal history are not transferred.
2. Archive the old workspace if it is no longer needed.
3. Delete the duplicate project:

   ```bash
   paseo --host "$TARGET" project delete "$DUPLICATE_PROJECT_ID" --json
   ```

   This archives the project's active workspaces and removes the project; it does not delete the project directory. If the worktree is Paseo-owned, deletion may remove the worktree after its last active workspace is archived, so check ownership before deleting. For a manually created worktree the directory remains.

4. Do not delete a duplicate project until any needed sessions or branches have been preserved; project deletion archives its workspaces first.

## Pitfalls

- **Same remote does not mean same project.** `projectKey` is a display grouping key; records are per daemon and per root path.
- **Creating from a worktree path without `projectId`.** This is the usual cause of the split, even on a single host.
- **Reusing IDs across hosts.** `projectId`, `workspaceId`, and `agentId` belong to the host that issued them.
- **Worktree mode with an existing worktree path.** In worktree mode, `--path` is the source checkout; Paseo creates a new directory.
- **Assuming Paseo-owned and manual worktrees behave alike.** Paseo-owned worktrees under the configured worktree root can inherit the source project automatically. A worktree created by hand outside that root does not.
- **Checking only the agent list.** A split project can be visible in the project list even when the agent list looks normal.
- **Renaming a project to match another.** Renaming changes the display name only.

## Minimal example

Target host has no project yet; the main checkout and an existing worktree are shared with the source host.

```bash
# 1. Register the main checkout, not the worktree
paseo --host "$TARGET" project create /Volumes/Work1/repos/omnius-labs/pxna --json
# -> { "projectId": "prj_xxx", "path": ".../pxna", ... }

# 2. Attach the existing worktree to that project
paseo --host "$TARGET" workspace create \
  --isolation local \
  --project prj_xxx \
  --path /Volumes/Work1/repos/omnius-labs/pxna-redesign-clients \
  --title "client redesign docs" \
  --json
# -> workspace project = "omnius-labs/pxna", not "pxna-redesign-clients"

# 3. Start the agent on the same host and workspace
# create_agent({ serverId: "srv_target", workspaceId: "wks_yyy", ... })

# 4. Confirm the project list still has one project for pxna
paseo --host "$TARGET" project ls --json
```

## Report

When the work is done, report:

- the target host and `serverId`;
- the project ID and root path used;
- the workspace ID, cwd, branch, and whether it was newly created or reused;
- the verification results (project count unchanged; workspace `projectId` matches);
- any duplicate left behind and why, plus anything that could not be verified.
