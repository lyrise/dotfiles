---
name: git-change-workflow
description: Rules for submitting changes through commits, pushes, PRs, and reviews. Use when deciding how to structure commits or write their messages, verifying a change before pushing it, pushing changes, handling a PR's structure, description, or lifecycle, or drafting, posting, or editing review findings and replies.
---

# Submitting and Reviewing Changes with Git

Read only the references the request needs, and combine the relevant references when doing several tasks.
The artifact's own structure, evidence, and constraints, and the repository's conventions, take precedence over style preferences.
Build the Japanese parts of PR descriptions, review comments, titles, and commit messages in natural technical Japanese from the first draft.
Remove redundancy, unnatural phrasing, and leftovers of the production process without changing the meaning. For review comments, finish all editing before asking for approval.

## Choosing a Reference

| Request | Reference to read |
| --- | --- |
| Decide how to structure commits or write their messages; commit without pushing | "Structuring Commits" in [PR and Commit Structure](references/pull-request-structure.md) |
| Push commits, or create or update a PR | The references for the task plus [Change Verification](references/change-verification.md) |
| Write or post review findings, reply to a thread, or edit a review comment | [GitHub Review Comments](references/github-review-comments.md) |
| Decide PR granularity, commit order, or dependencies | [PR and Commit Structure](references/pull-request-structure.md) |
| Write or check a PR description | [PR Description](references/pull-request-description.md) |
| Create, monitor, or mark a PR ready | [PR and Commit Structure](references/pull-request-structure.md), [PR Description](references/pull-request-description.md), [PR Lifecycle](references/pull-request-lifecycle.md), [Change Verification](references/change-verification.md) |
| Claim numbers such as performance or resource usage | The above plus [Measured Claims](references/measured-claims.md) |

If the self-review after creating the draft calls for line comments, also read [GitHub Review Comments](references/github-review-comments.md).

## Committing and Pushing

Create a PR only when the request includes it.
Before committing, check the diff and what is staged, and include only the changes the request needs.
Before pushing, check the destination remote and branch and the commits to be sent.

## Verifying the Change

Before pushing, including creating or updating a PR, verify all the commits to be sent by actually running them, following [Change Verification](references/change-verification.md).
Local commits that are not pushed need only the text verification below.

- Always run the repository's standard checks, such as lint, type checks, tests, and build.
- When the change alters behavior a user can observe, such as UI, CLI, API, or the effect of a setting, also exercise the changed behavior through that real entry point. When unsure, treat the change as altering behavior.
- For a bug fix, reproduce the bug on the commit before the fix, then confirm with the same steps that the fix resolves it.
- Keep the raw evidence, such as command output, screenshots, and console or network logs, as files in a temporary directory outside the repository.
- If something cannot be run, write it as not verified with the reason, and do not claim it.

## Verifying

Before returning an artifact as final, committing it, pushing it, or posting it, have the named strict read-only `verifier` independently verify everything handled in the same operation in one run.
Intermediate drafts and options are out of scope. For [review comments](references/github-review-comments.md), obtain `STATUS: pass` before presenting the wording for approval, even when calling it a draft. That pass covers posting the unchanged text at the verified location.
The scope depends on the operation.

- Local commits only: the commit messages.
- Review comments, replies, and edits: the exact wording and placement. Give the verifier the relevant diff and existing threads. Check factual support, whether the label and strength of each finding fit the evidence, natural phrasing, clarity for the author, placement, and duplication.
- Pushing, including creating or updating a PR: the diff of all the commits to be sent, the raw evidence of the change verification, and the PR description, title, commit messages, and line comments.

Give the `verifier` the final drafts, the diff and facts they rest on, the repository's conventions, the relevant references, and, when numbers are claimed, the measurement results and reproduction steps.
When pushing, also give the request and the authoritative specification or design the change implements, the commands that were run with their results, and the paths of the raw evidence files.
The `verifier` does not rerun anything; it reads the evidence the main agent kept.

It checks the artifact's structure, logic, placement of evidence, duplication, consistency of facts and numbers, and leftovers of the production process.
When pushing, it also audits the diff against the request and the specification for unmet requirements, defects, regressions, and missing tests, and checks every claim in the artifacts against the raw evidence and the code.
Judge English against the repository's conventions and natural technical English. For Japanese, check natural technical phrasing and any headings required by the applicable reference. Review comments have no required headings.
Style findings in English and findings about leftovers of the production process are blocking. Japanese style findings are advisory.
Code findings and missing or contradicting evidence are blocking as listed in [Change Verification](references/change-verification.md).

The verifier ends every turn with `STATUS: needs-input`, `STATUS: pass`, or `STATUS: changes-required` as the last line.
On `STATUS: needs-input`, answer facts from the repository, diff, and verification results; ask the user for intent, acceptance, or authorization decisions; send the answers back to the same verifier. This exchange is limited to two rounds.
On `STATUS: changes-required`, the response may also contain confirmation items; answer them together with the fix.
After two `needs-input` rounds, ask for a final verdict with the information available. If it still returns `needs-input`, report the unresolved items and do not finalize, commit, push, or post the artifacts.
The final verdict is `STATUS: pass` or `STATUS: changes-required`. `pass` requires no blocking finding and no unresolved blocking question.
Include the questions and answers, approved and denied permissions with reasons, and the unverified areas in the final report.
With `STATUS: changes-required`, it points to the location in the artifact or code, the evidence, and the required fix.

On `STATUS: changes-required`, fix and verify again.
When the fix changes code, rerun the change verification it affects and update the evidence before verifying again.
The `needs-input` exchange and the fix/re-verify rounds are counted separately.
Fixing and re-verifying is limited to two rounds; if it still does not pass, report the unresolved findings and do not finalize, commit, push, or post the artifacts.
If the `verifier` is unavailable, also do not finalize, commit, push, or post the artifacts.
After `STATUS: pass`, the main agent rechecks the artifacts that will actually be used.

## Common Checks

Read the recent commits and match the language of commit messages to the repository's conventions.

```bash
git log --oneline -20
```

When handling PRs or reviews, also read merged PRs.

```bash
gh pr list --state merged --limit 10
```

Match the language of PR descriptions and line comments to the merged PRs as well.
If the convention cannot be determined, write titles, commit messages, PR descriptions, and line comments in English.
Do not mix languages within one PR description.
Use the Japanese headings specified by the relevant reference only for artifacts that require headings.
