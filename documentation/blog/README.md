# Local compiler blog

The dedicated **Compiler blog** at `/documentation/blog.html` publishes
Markdown files from `documentation/blog/posts/`. Use **Write a post** to create
a post from the running local site, or create a Markdown file in that folder
with this front matter:

```yaml
---
title: 'A compiler note'
date: 2026-11-03
description: 'A short summary, up to 240 characters.'
published: true
---

Write the post body in Markdown.
```

Use a lowercase, hyphen-separated filename such as `a-compiler-note.md`.
Posts without a title or ISO date are skipped. Set `published: false` to keep
a post in the checkout without showing it in the blog. Markdown posts can be
read and edited in the source desk.

Subscribe through the **RSS feed** button or
`http://127.0.0.1:8000/__api/blog-feed`. The server generates RSS 2.0 from the
currently published posts, including each post’s title, date, summary, and
local reader URL. The feed is loopback-only and uses the active server port.

Votes and comments are local to this checkout. They are stored in
`build/documentation-community.json`, not alongside the Markdown posts, and
are not shared with other readers or copied into Git history.
