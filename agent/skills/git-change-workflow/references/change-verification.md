# Change Verification

Before pushing, verify the commits to be sent by actually running them, and keep the evidence so that every claim in the artifacts can be checked against it.

## Choosing What to Run

Always run the repository's standard checks, such as lint, type checks, tests, and build, using the commands the repository defines.

When the change alters behavior a user can observe, also exercise the changed behavior through its real entry point.
When unsure whether behavior changes, treat it as changing.

| Change | Real entry point |
| --- | --- |
| UI | Operate the page in a browser, for example with `playwright-cli`, at the screen sizes the change affects, and record the console |
| CLI | Run the built command with the arguments and inputs the change affects |
| API | Send real requests to the running server and record the responses |
| Setting or configuration | Apply the setting and observe the behavior it controls |

Cover the conditions the change promises, not only the happy path: boundaries, failures, slow or empty responses, and the states the specification names.
Changes to documents only, or refactors that keep behavior, need only the standard checks.

## Bug Fixes

1. On the commit before the fix, reproduce the bug through its real entry point, and keep the evidence.
2. After the fix, run the same steps and keep the evidence that it is resolved.
3. Add a test that fails before the fix and passes after it, when the repository's tests can express it.

If the bug cannot be reproduced, do not claim that the fix resolves it; write it as not verified with the reason.

## Keeping Evidence

Put the evidence in a temporary directory outside the repository, one directory per change.
Keep it as files the `verifier` can read, not as summaries.

- Command output with its exit status, saved per command
- Screenshots and page snapshots of the states checked
- Console and network logs from browser checks
- Responses from API checks

Keep only the final run of each check, or label earlier runs as superseded, so that a stale failure is not mistaken for the result.
When a fix changes code, rerun the checks it affects and replace the evidence.

## Writing Claims

Claim in the artifacts only what the evidence shows.
Make each `- [x]` in `Verification` correspond to evidence: the command and its result, or reproducible steps and what was observed.
Write a claim of absence, such as "no console errors", only when the evidence covers the whole run, and state the expected entries if any appear.
Write what could not be run as `- [ ]` with the target and the reason.

## Verifying

Give the `verifier` the request and the authoritative specification or design, the diff of all the commits to be sent, the commands that were run with their results, the paths of the evidence files, and the final drafts of the artifacts.
The `verifier` stays read-only and does not rerun anything; it reads the code and the evidence.

The `verifier` checks the following.

- Whether the diff meets the request and the specification, including the conditions the specification names
- Defects and regressions found by reading the code, including timing, failure, and empty-state paths
- Whether the tests cover the changed behavior
- Whether every claim in the PR description and commit messages matches the evidence and the code

The following findings are blocking.

- An unmet requirement, a defect, or a regression in the diff
- Changed behavior without a test, when the repository's tests can express it; a recorded manual check does not replace the missing test
- A claim that the evidence does not support or that contradicts it
- Changed behavior that could be run through its real entry point but was not
- A bug fix without reproduction before the fix and confirmation after it, unless recorded as not verified with the reason
- Evidence that is missing for a check marked `- [x]`
