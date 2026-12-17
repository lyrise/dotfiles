# GitHub Review Comments

## Writing Review Findings

Write one comment per issue, in a natural, conversational tone. A minor point can be a single sentence.
Consider the problem, evidence, impact, and possible fix while reviewing. Include only what the author needs to understand the concern and decide how to respond. Skip titles and section headings.
Respect the author's intent. Distinguish observations from assumptions and ask when the answer could resolve the concern.
For a required change, explain what needs to hold and why. Keep code suggestions brief and leave the implementation open when several approaches work.

Start each finding with one label by default. Choose it based on the response you expect from the author.

| Label | Use when |
| --- | --- |
| `[MUST]` | A fix is needed before merge. Cite a concrete defect or unmet requirement and its consequence. |
| `[IMO]` | You suggest an improvement and leave the decision to the author. Design preferences belong here. |
| `[Q]` | You want to clarify intent or check an assumption. An answer may be enough. |
| `[NITS]` | The point is minor and addressing it is optional. |

### Fictional examples in Japanese

> [Q]
> 同じ点数の人が複数いる場合は、同じ順位を付けるという想定で合っていますか？

> [MUST]
> ここの条件が `score > 60` だと、ちょうど 60 点のときに不合格になります。
>
> 「60 点以上で合格」という仕様なので、60 点でも合格になるように修正をお願いします。

> [IMO]
> この関数は偶数かどうかを判定しているので、`check` よりも `isEven` のほうが呼び出し側が意図を読み取りやすそうです。いかがでしょうか？

> [NITS]
> このコメントにある `lenght` は `length` の打ち間違いかもしれません。

## Placing Comments

Attach the comment to the smallest line or line range among the changed lines that shows the problem.
Use a range comment only when the problem cannot be shown without several lines together.
For a problem that cannot be attached to a changed line, or one that spans several files, do not attach a line comment to an unrelated line; write it in the overall PR review with links that include line numbers.
Collect multiple locations arising from the same cause at a representative location, and do not repeat the same explanation.

## Annotations by the Author

In the self-review of a draft, consider adding line comments as the author at locations that:

- Do not explain their reason on their own
- Look unnecessary at first glance
- Deliberately depart from the existing style

For author annotations, skip the review labels and briefly explain why that implementation was chosen.
An explanation with the same lifetime as an in-code comment belongs in the code, not only on GitHub.
Conversely, library specifications and the results of trying implementations that were not adopted go here, not in the code.

When citing an implementation that was not adopted as evidence, actually apply that implementation, reproduce the failure, and write the observed result.
If it was not reproduced, state explicitly that it is a guess.

## Posting

Apply this process to new comments, replies, and edits to existing comments.

1. Check the facts and placement, read the existing discussion, and polish the wording. Have the independent `verifier` check the full set before showing it for approval. Resolve any blocking findings and obtain `STATUS: pass`.
2. Show the exact final texts together, identifying the target line, thread, or comment for each. Stop here for draft-only requests. Publish only when the user has requested the action and approved the text.
3. Immediately before publishing, check the latest diff, recount the changed lines, and confirm the target thread or comment when applicable. If the PR changed, recheck only affected comments. Remap shifted lines to the same code. Hold back any findings the author has already addressed and tell the user. If the text or intended target needs to change, repeat verification and approval only for those comments.
4. Send the approved text verbatim, including labels, punctuation, spacing, and line breaks. Batch new line comments in a single review API call. Reply in the specified thread and edit existing comments in place.
5. Read the comments back from GitHub and verify the exact text and placement, including the thread for replies and the comment ID for edits. If a request's outcome is unclear, check what landed before retrying to avoid duplicates.
