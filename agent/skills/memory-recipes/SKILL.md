---
name: memory-recipes
description: Use the recipes area of the directory pointed to by the AGENT_MEMORY_DIR environment variable as personal recipe notes, consulting saved recipes by tag or ingredient, following their cooking steps, and adding a recipe from a recipe site (page text plus photos) as a markdown note on explicit request. Follow recipes/README.md for the folder layout, file naming, frontmatter, sections, transcription rules, and tags.
---

# Working with Recipes

`$AGENT_MEMORY_DIR/recipes/` holds one directory per recipe: `index.md` and the photos saved from the source page. `AGENT_MEMORY_DIR` points to a directory inside an Obsidian vault. Read and write notes directly through file operations. The layout, directory naming, frontmatter, sections, transcription rules, and tags are defined in `$AGENT_MEMORY_DIR/recipes/README.md`. If it does not exist yet, show the user a draft based on [examples/README.md](examples/README.md) and create it only after approval.

## Reading

- Read `recipes/README.md` before searching, then open only the recipes you need.
- Narrow down with the frontmatter: `tags` for the five axes (position, cuisine, method, use, main ingredient), `source_tags` for the source site's keywords, plus `servings`, `time_minutes`, and `author`. `grep -rl` over the frontmatter is enough.
- Quantities and steps are the source page as it was at intake. They are not updated afterwards; when the user wants the current version or the author's exact wording, open `source_url`.
- When answering "what can I cook with X" or "what did I save for X", name the recipe you are quoting (directory name or `source_url`).

## Adding a Recipe

- Write only when the user explicitly asks, in practice by giving a recipe URL.
- Check for duplicates first: `grep -r "source_url" "$AGENT_MEMORY_DIR/recipes/"`. If the recipe is already saved, do not overwrite it; ask whether to replace it or to keep the existing copy.
- Fetch the page with `curl -sL -A "Mozilla/5.0" <url>` (or the fetch tool for the text alone). If the body comes back empty or JavaScript-heavy, try the site's print view or read the embedded page data instead.
- Collect title, author, published and updated dates, servings, time, nutrition, the site's keywords, ingredients with quantities, steps, tips, and any other-serving conversion the page shows.
- Download the main photo unprocessed as `images/main.<ext>` from the full-size URL of the photo in the page body, with query parameters such as `?impolicy=` removed. Keep the format and extension of the downloaded file (`main.jpg`, `main.png`, `main.webp`, ...) and do not convert it. Do not use `og:image`: it is usually a cropped or watermarked 1200x630 variant. If the page has no main photo, save none and omit `image` and the image line.
- Step photos go in `images/step-01.<ext>`, `images/step-02.<ext>`, ... only when the page has them. Small images (for example 200x200) scattered around the page are often related recipes or other recipes' steps, not this recipe's steps.
- Nutrition figures are usually per serving and often an AI estimate. Keep the site's numbers and state in the note that they are estimates.
- Write `index.md` by the README rules, then read it back once and check the ingredient numbers against the page.

## Site Notes

- Nadia (`oceans-nadia.com`): the recipe ID is the last number in the URL. The body has the main photo at full size, and `og:image` is the watermarked crop. Nutrition is per serving from Nadia AI. The page may show a conversion for a different number of servings; keep it as 分量メモ.
- Reviews, "作ってみた" posts, related recipes, and site recommendations are not part of the recipe and are not imported.

## Constraints

- When `AGENT_MEMORY_DIR` is unset, or the directory it points to does not exist, report that reading or saving could not be done and stop. Do not guess a path, do not create the directory, and do not switch to the Codex or Claude Memory.
- Read and write only inside `$AGENT_MEMORY_DIR/recipes/`. Do not touch other parts of the vault, such as `.obsidian/`.
- Do not use the Obsidian MCP.
- Photos and text belong to the source site and its author. Always keep `source_url` and the retrieval date, and never republish the content.
