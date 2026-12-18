# Pretext vendor bundle

`pretext.js` is a browser ESM bundle of [`@chenglou/pretext@1.0.0`](https://github.com/chenglou/pretext), built with esbuild. The site imports it from this checkout; runtime text measurement does not use a CDN or require npm.

The integration follows Pretext's documented split: `prepare()` measures a text/font pair once, while `layout()` reuses those measurements for width changes. Visible Core signatures and expanded source declarations, plus snippets in the guide and manual search palettes, are observed; the full source index and manual corpus are not laid out eagerly. The chat demo documents the same prepare-once and resize-without-DOM-measurement pattern: [Pretext README](https://github.com/chenglou/pretext/blob/main/README.md) and [Markdown chat notes](https://github.com/chenglou/pretext/blob/main/pages/demos/markdown-chat.md).

The exact package version's bundled license and third-party notices are in [`LICENSE`](LICENSE).