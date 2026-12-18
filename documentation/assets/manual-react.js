/* Monad reader Cycle 35 · precompiled TypeScript React reader. */
const modules={
"src/features/manual/ManualApp.tsx":function(module,exports,require){
"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.ManualApp = ManualApp;
const jsx_runtime_1 = require("react/jsx-runtime");
const react_1 = require("react");
const NytrixIcon_1 = require("../../components/icons/NytrixIcon");
const ReadingWorkspace_1 = require("../../components/reading/ReadingWorkspace");
const useReadingPreferences_1 = require("../../components/reading/useReadingPreferences");
const manual_api_1 = require("./manual-api");
const manual_document_1 = require("./manual-document");
require("./manual-react.css");
require("./manual-agda.css");
require("./manual-editorial.css");
require("./manual-rich.css");
require("./manual-crossrefs.css");
const ManualThemePicker_1 = require("./ManualThemePicker");
const manual_semantics_1 = require("./manual-semantics");
const ManualRelated_1 = require("./ManualRelated");
const manual_shelf_1 = require("./manual-shelf");
function isEditable(target) {
    return target instanceof Element && !!target.closest('input,textarea,select,[contenteditable],[role="textbox"]');
}
function reduceMotion() { return window.matchMedia('(prefers-reduced-motion: reduce)').matches; }
function grouped(pages) {
    const groups = new Map();
    pages.forEach(page => { const key = page.group || 'Other'; const list = groups.get(key) || []; list.push(page); groups.set(key, list); });
    return Array.from(groups);
}
function HighlightSnippet({ text, query }) {
    const terms = query.trim().split(/\s+/u).filter(Boolean).sort((a, b) => b.length - a.length).slice(0, 8);
    if (!terms.length)
        return (0, jsx_runtime_1.jsx)(jsx_runtime_1.Fragment, { children: text });
    const re = new RegExp('(' + terms.map(term => term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|') + ')', 'giu');
    return (0, jsx_runtime_1.jsx)(jsx_runtime_1.Fragment, { children: text.split(re).map((part, index) => terms.some(term => term.toLocaleLowerCase() === part.toLocaleLowerCase())
            ? (0, jsx_runtime_1.jsx)("mark", { children: part }, index) : (0, jsx_runtime_1.jsx)("span", { children: part }, index)) });
}
function sourceHref(path, kind) {
    const source = kind === 'starter' ? `documentation/manual/${path}` : `mark/docs/${path.replace(/\.html$/, '.mark')}`;
    return `source.html?path=${encodeURIComponent(source)}&line=1`;
}
function BookList({ pages, current, onChoose, query = '', setQuery, compact = false, onShelf, savedCount = 0, bookmarks = [] }) {
    const filter = query.trim().toLocaleLowerCase();
    const groups = grouped(pages.filter(page => page.path !== 'index.html').filter(page => (page.title + ' ' + page.group + ' ' + page.path).toLocaleLowerCase().includes(filter)));
    const [collapsed, setCollapsed] = (0, react_1.useState)(() => new Set());
    return (0, jsx_runtime_1.jsxs)("div", { className: `manual-library ${compact ? 'is-compact' : ''}`, children: [!compact && (0, jsx_runtime_1.jsxs)("div", { className: "manual-library__masthead", children: [(0, jsx_runtime_1.jsx)("span", { className: "manual-library__symbol", children: (0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "book" }) }), (0, jsx_runtime_1.jsxs)("span", { children: [(0, jsx_runtime_1.jsx)("strong", { children: "Monad" }), (0, jsx_runtime_1.jsx)("small", { children: "LANGUAGE REFERENCE" })] })] }), !compact && (0, jsx_runtime_1.jsxs)("button", { className: `manual-library__home ${current === 'index.html' ? 'is-active' : ''}`, type: "button", onClick: () => onChoose('index.html'), children: [(0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "home" }), (0, jsx_runtime_1.jsx)("span", { children: "Documentation home" }), (0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "chevron" })] }), !compact && onShelf && (0, jsx_runtime_1.jsxs)("button", { className: "manual-library__saved", type: "button", onClick: onShelf, children: [(0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "history" }), (0, jsx_runtime_1.jsxs)("span", { children: ["Reading desk", (0, jsx_runtime_1.jsx)("small", { children: savedCount ? `${savedCount} saved chapter${savedCount === 1 ? '' : 's'}` : 'Bookmarks and reading history' })] }), (0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "chevron" })] }), setQuery && (0, jsx_runtime_1.jsx)(ReadingWorkspace_1.ReadingField, { id: compact ? 'manual-book-search-panel' : 'manual-book-search', value: query, onChange: setQuery, placeholder: "Find a chapter\u2026", label: "Find manual chapter" }), (0, jsx_runtime_1.jsxs)("nav", { "aria-label": "Manual chapters", className: "manual-library__groups", children: [groups.map(([group, items]) => (0, jsx_runtime_1.jsxs)("section", { className: "manual-library__group", children: [(0, jsx_runtime_1.jsxs)("button", { className: "manual-library__group-header", type: "button", "aria-expanded": !collapsed.has(group), onClick: () => setCollapsed(prev => { const next = new Set(prev); if (next.has(group))
                                    next.delete(group);
                                else
                                    next.add(group); return next; }), children: [(0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: (0, manual_semantics_1.manualGroupIcon)(group) }), (0, jsx_runtime_1.jsx)("span", { children: group }), (0, jsx_runtime_1.jsx)("small", { children: items.length }), (0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "chevron" })] }), !collapsed.has(group) && (0, jsx_runtime_1.jsx)("ul", { children: items.map((page, index) => (0, jsx_runtime_1.jsx)("li", { children: (0, jsx_runtime_1.jsxs)("button", { type: "button", "aria-current": page.path === current ? 'page' : undefined, className: `manual-library__page ${page.path === current ? 'is-active' : ''}`, onClick: () => onChoose(page.path), children: [(0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: (0, manual_semantics_1.manualPageIcon)(page), className: "manual-library__chapter-icon" }), (0, jsx_runtime_1.jsx)("span", { children: page.title }), bookmarks.includes(page.path) && (0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "check" })] }) }, page.path)) })] }, group)), !groups.length && (0, jsx_runtime_1.jsx)("p", { className: "manual-no-results", children: "No chapters match this filter." })] }), !compact && (0, jsx_runtime_1.jsxs)("div", { className: "manual-library__colophon", children: [(0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "checklist" }), (0, jsx_runtime_1.jsxs)("span", { children: ["Agda 2.9 chapter map", (0, jsx_runtime_1.jsx)("br", {}), (0, jsx_runtime_1.jsx)("small", { children: "Editable Monad edition" })] })] })] });
}
function Outline({ doc, active, onJump }) {
    return (0, jsx_runtime_1.jsxs)("div", { className: "manual-outline", children: [(0, jsx_runtime_1.jsxs)("div", { className: "manual-outline__header", children: [(0, jsx_runtime_1.jsx)("span", { children: "ON THIS PAGE" }), (0, jsx_runtime_1.jsx)("strong", { children: "Contents" }), (0, jsx_runtime_1.jsxs)("small", { children: [doc?.headings.length || 0, " sections"] })] }), (0, jsx_runtime_1.jsx)("nav", { "aria-label": "Page contents", children: doc?.headings.map((heading, i) => (0, jsx_runtime_1.jsxs)("button", { type: "button", className: `manual-outline__item manual-outline__level-${heading.level} ${active === heading.id ? 'is-current' : ''}`, onClick: () => onJump(heading.id), "aria-current": active === heading.id ? 'location' : undefined, children: [(0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: heading.level <= 2 ? 'hash' : 'link', className: "manual-outline__section-icon" }), (0, jsx_runtime_1.jsx)("span", { children: heading.text })] }, heading.id)) }), !doc && (0, jsx_runtime_1.jsx)("p", { className: "manual-outline__empty", children: "Open a chapter to see its sections." }), (0, jsx_runtime_1.jsxs)("div", { className: "manual-outline__tip", children: [(0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "key" }), (0, jsx_runtime_1.jsxs)("span", { children: [(0, jsx_runtime_1.jsx)("kbd", { children: "j" }), "/", (0, jsx_runtime_1.jsx)("kbd", { children: "k" }), " scroll \u00B7 ", (0, jsx_runtime_1.jsx)("kbd", { children: "n" }), "/", (0, jsx_runtime_1.jsx)("kbd", { children: "p" }), " sections", (0, jsx_runtime_1.jsx)("br", {}), (0, jsx_runtime_1.jsx)("kbd", { children: "[" }), "/", (0, jsx_runtime_1.jsx)("kbd", { children: "]" }), " pages \u00B7 ", (0, jsx_runtime_1.jsx)("kbd", { children: "/" }), " search"] })] })] });
}
function ManualApp() {
    const initial = (0, react_1.useMemo)(manual_api_1.initialManualTarget, []);
    const [path, setPath] = (0, react_1.useState)(initial.path);
    const [pendingAnchor, setPendingAnchor] = (0, react_1.useState)(initial.anchor);
    const [catalog, setCatalog] = (0, react_1.useState)(null);
    const [doc, setDoc] = (0, react_1.useState)(null);
    const [busy, setBusy] = (0, react_1.useState)(true);
    const [error, setError] = (0, react_1.useState)('');
    const [panel, setPanel] = (0, react_1.useState)(null);
    const [filter, setFilter] = (0, react_1.useState)('');
    const [query, setQuery] = (0, react_1.useState)('');
    const [scope, setScope] = (0, react_1.useState)('all');
    const [hits, setHits] = (0, react_1.useState)([]);
    const [searching, setSearching] = (0, react_1.useState)(false);
    const [searchError, setSearchError] = (0, react_1.useState)('');
    const [active, setActive] = (0, react_1.useState)('');
    const [progress, setProgress] = (0, react_1.useState)(0);
    const [lightbox, setLightbox] = (0, react_1.useState)(null);
    const [toast, setToast] = (0, react_1.useState)('');
    const [focused, setFocused] = (0, react_1.useState)(false);
    const [shelf, setShelf] = (0, react_1.useState)(manual_shelf_1.readManualShelf);
    const loadedPathRef = (0, react_1.useRef)('');
    const progressSavedRef = (0, react_1.useRef)({ path: '', value: 0 });
    const restoreRef = (0, react_1.useRef)(null);
    const shelfRef = (0, react_1.useRef)(shelf);
    shelfRef.current = shelf;
    const { preferences, update, reset } = (0, useReadingPreferences_1.useReadingPreferences)();
    const scrollRef = (0, react_1.useRef)(null);
    const articleRef = (0, react_1.useRef)(null);
    const searchInputRef = (0, react_1.useRef)(null);
    const panelRef = (0, react_1.useRef)(panel);
    panelRef.current = panel;
    const pathRef = (0, react_1.useRef)(path);
    pathRef.current = path;
    const docRef = (0, react_1.useRef)(doc);
    docRef.current = doc;
    const catalogRef = (0, react_1.useRef)(catalog);
    catalogRef.current = catalog;
    (0, react_1.useEffect)(() => { (0, manual_shelf_1.writeManualShelf)(shelf); }, [shelf]);
    (0, react_1.useEffect)(() => { setShelf(prev => (0, manual_shelf_1.visitManual)(prev, path)); }, [path]);
    const isSaved = shelf.saved.includes(path);
    const toggleCurrent = (0, react_1.useCallback)(() => setShelf(prev => (0, manual_shelf_1.toggleSaved)(prev, pathRef.current)), []);
    (0, react_1.useEffect)(() => { const controller = new AbortController(); (0, manual_api_1.fetchCatalog)(controller.signal).then(setCatalog).catch(err => { if (!controller.signal.aborted)
        setError(String(err)); }); return () => controller.abort(); }, []);
    (0, react_1.useEffect)(() => {
        const controller = new AbortController();
        setBusy(true);
        setError('');
        setDoc(null);
        loadedPathRef.current = '';
        (0, manual_api_1.fetchPage)(path, controller.signal).then(html => {
            if (controller.signal.aborted)
                return;
            const result = (0, manual_document_1.parseManual)(html, path);
            loadedPathRef.current = path;
            setDoc(result);
            document.title = `${result.title} · Monad`;
            requestAnimationFrame(() => {
                requestAnimationFrame(() => {
                    if (pendingAnchor)
                        jump(pendingAnchor, false);
                    else if (restoreRef.current?.path === path) {
                        const percent = restoreRef.current.percent;
                        const target = scrollRef.current;
                        if (target) {
                            const max = Math.max(0, target.scrollHeight - target.clientHeight);
                            target.scrollTo({ top: max * percent / 100, behavior: 'instant' });
                        }
                    }
                    else
                        scrollRef.current?.scrollTo({ top: 0, behavior: 'instant' });
                    restoreRef.current = null;
                });
            });
        }).catch(err => { if (!controller.signal.aborted)
            setError(String(err)); }).finally(() => { if (!controller.signal.aborted)
            setBusy(false); });
        return () => controller.abort();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [path]);
    (0, react_1.useEffect)(() => {
        if (!doc)
            return;
        const id = pendingAnchor;
        if (id) {
            requestAnimationFrame(() => jump(id, false));
            setPendingAnchor('');
        }
        else {
            setActive(doc.headings[0]?.id || '');
            setProgress(0);
        }
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [doc]);
    (0, react_1.useEffect)(() => {
        if (!doc)
            return;
        const localKatex = window.katex;
        if (!localKatex)
            return;
        articleRef.current?.querySelectorAll('.math').forEach(element => {
            if (element.querySelector('math,.katex,mjx-container'))
                return;
            let tex = (element.textContent || '').trim();
            if (tex.startsWith('\\(') && tex.endsWith('\\)'))
                tex = tex.slice(2, -2);
            if (tex.startsWith('\\[') && tex.endsWith('\\]'))
                tex = tex.slice(2, -2);
            if (!tex)
                return;
            try {
                localKatex.render(tex, element, { throwOnError: false, trust: false, displayMode: element.classList.contains('display') });
            }
            catch { /* An unsupported macro must never prevent reading the page. */ }
        });
    }, [doc]);
    const navigate = (0, react_1.useCallback)((next, anchor = '', replace = false, restore = false) => {
        const clean = (0, manual_api_1.normalizeManualPath)(next);
        if (!clean)
            return;
        if (clean === pathRef.current) {
            history.replaceState(null, '', (0, manual_api_1.readerHref)(clean, anchor));
            if (anchor)
                jump(anchor, false);
            else if (restore) {
                const percent = shelfRef.current.recent.find(v => v.path === clean)?.progress || 0;
                const target = scrollRef.current;
                if (target)
                    target.scrollTo({ top: Math.max(0, target.scrollHeight - target.clientHeight) * percent / 100 });
            }
            else
                scrollRef.current?.scrollTo({ top: 0, behavior: reduceMotion() ? 'instant' : 'smooth' });
            setPanel(null);
            return;
        }
        const href = (0, manual_api_1.readerHref)(clean, anchor);
        if (replace)
            history.replaceState(null, '', href);
        else
            history.pushState(null, '', href);
        restoreRef.current = restore ? { path: clean, percent: shelfRef.current.recent.find(v => v.path === clean)?.progress || 0 } : null;
        setPendingAnchor(anchor);
        setPath(clean);
        setPanel(null);
        setLightbox(null);
    }, []);
    (0, react_1.useEffect)(() => {
        const onPop = () => { const target = (0, manual_api_1.initialManualTarget)(); setPendingAnchor(target.anchor); if (target.path === pathRef.current) {
            jump(target.anchor, false);
        }
        else
            setPath(target.path); };
        window.addEventListener('popstate', onPop);
        return () => window.removeEventListener('popstate', onPop);
    }, []);
    const pages = catalog?.pages || [];
    const currentIndex = pages.findIndex(page => page.path === path);
    const before = currentIndex > 0 ? pages[currentIndex - 1] : undefined;
    const after = currentIndex >= 0 ? pages[currentIndex + 1] : undefined;
    const copy = (0, react_1.useCallback)(async (value) => {
        try {
            await navigator.clipboard.writeText(value);
            setToast('Copied to clipboard');
        }
        catch {
            setToast('Clipboard permission denied');
        }
        window.setTimeout(() => setToast(''), 2200);
    }, []);
    const jump = (0, react_1.useCallback)((id, historyChange = true) => {
        if (!id) {
            scrollRef.current?.scrollTo({ top: 0, behavior: 'smooth' });
            return;
        }
        const element = Array.from(articleRef.current?.querySelectorAll('[id]') || []).find(item => item.id === id);
        if (!element)
            return;
        element.scrollIntoView({ block: 'start', behavior: reduceMotion() ? 'instant' : 'smooth' });
        setActive(id);
        if (historyChange)
            history.replaceState(null, '', (0, manual_api_1.readerHref)(pathRef.current, id));
    }, []);
    const updateScroll = (0, react_1.useCallback)(() => {
        const target = scrollRef.current;
        if (!target)
            return;
        const max = target.scrollHeight - target.clientHeight;
        const nextProgress = max > 0 ? Math.min(100, Math.round(100 * target.scrollTop / max)) : 100;
        setProgress(nextProgress);
        const prior = progressSavedRef.current;
        if (loadedPathRef.current === pathRef.current && (prior.path !== pathRef.current || Math.abs(prior.value - nextProgress) >= 5 || nextProgress === 100 && prior.value !== 100)) {
            progressSavedRef.current = { path: pathRef.current, value: nextProgress };
            setShelf(prev => (0, manual_shelf_1.updateManualProgress)(prev, pathRef.current, nextProgress));
        }
        const headings = docRef.current?.headings || [];
        let selected = headings[0]?.id || '';
        for (const item of headings) {
            const el = Array.from(articleRef.current?.querySelectorAll('[id]') || []).find(node => node.id === item.id);
            if (el && el.getBoundingClientRect().top < 170)
                selected = item.id;
        }
        setActive(selected);
    }, []);
    const moveSection = (0, react_1.useCallback)((direction) => {
        const headings = docRef.current?.headings || [];
        if (!headings.length)
            return;
        const index = headings.findIndex(h => h.id === active);
        const next = Math.min(headings.length - 1, Math.max(0, (index < 0 ? 0 : index) + direction));
        jump(headings[next]?.id || '');
    }, [active, jump]);
    const openSearch = (0, react_1.useCallback)(() => { setPanel('search'); setQuery(''); setScope('all'); }, []);
    (0, react_1.useEffect)(() => { if (path === 'search.html')
        openSearch(); }, [path, openSearch]);
    (0, react_1.useEffect)(() => {
        if (panel !== 'search' || !query.trim()) {
            setHits([]);
            setSearching(false);
            setSearchError('');
            return;
        }
        const controller = new AbortController();
        setSearching(true);
        setSearchError('');
        const task = window.setTimeout(() => (0, manual_api_1.searchPages)(query, scope === 'page' ? path : '', controller.signal)
            .then(result => { if (!controller.signal.aborted)
            setHits(result.results); })
            .catch(err => { if (!controller.signal.aborted)
            setSearchError(String(err)); })
            .finally(() => { if (!controller.signal.aborted)
            setSearching(false); }), 210);
        return () => { controller.abort(); clearTimeout(task); };
    }, [query, panel, scope, path]);
    (0, react_1.useEffect)(() => {
        if (!lightbox)
            return;
        const closeImage = (event) => { if (event.key === 'Escape') {
            event.preventDefault();
            setLightbox(null);
        } };
        document.addEventListener('keydown', closeImage, true);
        return () => document.removeEventListener('keydown', closeImage, true);
    }, [lightbox]);
    (0, react_1.useEffect)(() => {
        const onKey = (event) => {
            if (event.defaultPrevented || event.isComposing || event.ctrlKey || event.metaKey || event.altKey || isEditable(event.target) || panelRef.current || lightbox)
                return;
            if (document.querySelector('dialog[open],[role="dialog"][aria-modal="true"]'))
                return;
            let handled = true;
            const scroll = scrollRef.current;
            switch (event.key) {
                case '/':
                    openSearch();
                    break;
                case 'j':
                    scroll?.scrollBy({ top: 112, behavior: reduceMotion() ? 'instant' : 'smooth' });
                    break;
                case 'k':
                    scroll?.scrollBy({ top: -112, behavior: reduceMotion() ? 'instant' : 'smooth' });
                    break;
                case 'n':
                    moveSection(1);
                    break;
                case 'p':
                    moveSection(-1);
                    break;
                case '[': {
                    const i = catalogRef.current?.pages.findIndex(x => x.path === pathRef.current) || 0;
                    const prev = catalogRef.current?.pages[i - 1];
                    if (prev)
                        navigate(prev.path);
                    break;
                }
                case ']': {
                    const i = catalogRef.current?.pages.findIndex(x => x.path === pathRef.current) || 0;
                    const next = catalogRef.current?.pages[i + 1];
                    if (next)
                        navigate(next.path);
                    break;
                }
                case 'f':
                    setFocused(value => !value);
                    break;
                case 'b':
                    toggleCurrent();
                    break;
                case 'r':
                    setPanel('shelf');
                    break;
                case 't':
                    setPanel('outline');
                    break;
                case 'g':
                case 'Home':
                    scroll?.scrollTo({ top: 0, behavior: 'smooth' });
                    break;
                case 'End':
                    scroll?.scrollTo({ top: scroll.scrollHeight, behavior: 'smooth' });
                    break;
                case '?':
                    setPanel('help');
                    break;
                default: handled = false;
            }
            if (handled)
                event.preventDefault();
        };
        document.addEventListener('keydown', onKey, true);
        return () => document.removeEventListener('keydown', onKey, true);
    }, [openSearch, moveSection, navigate, lightbox, toggleCurrent]);
    const onContentClick = (0, react_1.useCallback)((event) => {
        const target = event.target;
        const permalinker = target.closest('.manual-heading-link');
        if (permalinker) {
            event.preventDefault();
            const id = decodeURIComponent(permalinker.hash.slice(1));
            jump(id);
            void copy(new URL((0, manual_api_1.readerHref)(pathRef.current, id), location.href).href);
            return;
        }
        const foldButton = target.closest('.manual-code-fold');
        if (foldButton) {
            event.preventDefault();
            const pre = foldButton.closest('pre');
            if (pre) {
                const collapsed = pre.classList.toggle('is-collapsed');
                foldButton.setAttribute('aria-expanded', String(!collapsed));
                foldButton.title = collapsed ? 'Expand this code example' : 'Collapse this code example';
            }
            return;
        }
        const copyButton = target.closest('.manual-copy');
        if (copyButton) {
            event.preventDefault();
            const pre = copyButton.closest('pre');
            const original = pre?.querySelector('code');
            const copyRoot = original || pre?.cloneNode(true);
            if (!original && copyRoot) {
                copyRoot.querySelectorAll('.manual-code-label,.manual-copy,.manual-code-fold').forEach(el => el.remove());
            }
            const code = copyRoot?.textContent || '';
            void copy(code);
            return;
        }
        const image = target.closest('img');
        if (image && !image.closest('a')) {
            setLightbox(image.src);
            return;
        }
        const link = target.closest('a[href]');
        if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey)
            return;
        const url = new URL(link.href, location.href);
        if (url.pathname === location.pathname && url.searchParams.has('manual')) {
            const dest = (0, manual_api_1.normalizeManualPath)(url.searchParams.get('manual'));
            if (!dest)
                return;
            event.preventDefault();
            navigate(dest, url.hash ? decodeURIComponent(url.hash.slice(1)) : '');
        }
        else if (url.pathname === location.pathname && url.search === location.search && url.hash) {
            event.preventDefault();
            jump(decodeURIComponent(url.hash.slice(1)));
        }
    }, [navigate, copy, jump]);
    const currentTitle = doc?.title || pages.find(page => page.path === path)?.title || 'Monad manual';
    const onResult = (result) => { navigate(result.path, result.anchor); setPanel(null); };
    return (0, jsx_runtime_1.jsxs)("div", { className: "manual-react-app manual-agda-app", id: "monad-manual-app", children: [(0, jsx_runtime_1.jsxs)(ReadingWorkspace_1.ReadingWorkspace, { className: `manual-reading-workspace ${focused ? 'manual-reading-workspace--focus' : ''}`, left: (0, jsx_runtime_1.jsx)(BookList, { pages: pages, current: path, query: filter, setQuery: setFilter, onChoose: value => navigate(value), onShelf: () => setPanel('shelf'), savedCount: shelf.saved.length, bookmarks: shelf.saved }), right: (0, jsx_runtime_1.jsxs)("div", { className: "manual-aside", children: [(0, jsx_runtime_1.jsx)(Outline, { doc: doc, active: active, onJump: jump }), (0, jsx_runtime_1.jsx)(ManualRelated_1.ManualRelated, { pages: pages, doc: doc, current: path, onNavigate: navigate })] }), children: [(0, jsx_runtime_1.jsxs)("main", { className: `manual-paper ${preferences.measure === 'wide' ? 'manual-paper--wide' : ''} ${preferences.font === 'sans' ? 'manual-paper--sans' : ''}`, style: { '--manual-font-size': `${preferences.size}px` }, ref: scrollRef, onScroll: updateScroll, id: "manual-reader-main", tabIndex: -1, children: [(0, jsx_runtime_1.jsx)("div", { className: "manual-paper__progress", role: "progressbar", "aria-label": "Reading progress", "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": progress, children: (0, jsx_runtime_1.jsx)("span", { style: { width: `${progress}%` } }) }), (0, jsx_runtime_1.jsxs)("div", { className: "manual-paper__inner", children: [(0, jsx_runtime_1.jsxs)("div", { className: "manual-paper__utility", children: [(0, jsx_runtime_1.jsxs)("div", { className: "manual-paper__location", children: [(0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "book" }), (0, jsx_runtime_1.jsx)("button", { type: "button", onClick: () => navigate(manual_api_1.DEFAULT_PAGE), children: "Manual" }), (0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "chevron" }), (0, jsx_runtime_1.jsx)("span", { children: pages.find(page => page.path === path)?.group || 'Reference' })] }), (0, jsx_runtime_1.jsxs)("div", { className: "manual-paper__actions", children: [(0, jsx_runtime_1.jsx)(ReadingWorkspace_1.ReadingIconButton, { icon: "library", label: "Browse chapters", onClick: () => setPanel('library') }), (0, jsx_runtime_1.jsx)(ReadingWorkspace_1.ReadingIconButton, { icon: "search", label: "Search the manual", onClick: openSearch, shortcut: "/" }), (0, jsx_runtime_1.jsx)(ReadingWorkspace_1.ReadingIconButton, { icon: "list", label: "Page outline", onClick: () => setPanel('outline'), shortcut: "t" }), (0, jsx_runtime_1.jsx)(ReadingWorkspace_1.ReadingIconButton, { icon: isSaved ? 'check' : 'checklist', label: isSaved ? 'Remove saved chapter' : 'Save chapter', pressed: isSaved, onClick: toggleCurrent, shortcut: "b" }), (0, jsx_runtime_1.jsx)(ReadingWorkspace_1.ReadingIconButton, { icon: "history", label: "Reading desk and bookmarks", onClick: () => setPanel('shelf'), shortcut: "r" }), (0, jsx_runtime_1.jsx)(ReadingWorkspace_1.ReadingIconButton, { icon: "window", label: focused ? 'Restore side navigation' : 'Focus reading: hide sidebars', onClick: () => setFocused(value => !value) }), (0, jsx_runtime_1.jsx)(ReadingWorkspace_1.ReadingIconButton, { icon: "gear", label: "Reading settings", onClick: () => setPanel('settings') }), (0, jsx_runtime_1.jsx)(ReadingWorkspace_1.ReadingIconButton, { icon: "copy", label: "Copy link to chapter", onClick: () => void copy(location.href) }), (0, jsx_runtime_1.jsxs)("a", { className: "manual-paper__source", href: sourceHref(path, catalog?.source || 'starter'), title: "Open the source page in Source Desk", children: [(0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "code" }), (0, jsx_runtime_1.jsx)("span", { children: "Source" })] })] })] }), (0, jsx_runtime_1.jsxs)("header", { className: "manual-paper__heading", children: [(0, jsx_runtime_1.jsxs)("p", { className: "manual-paper__eyebrow", children: [(0, jsx_runtime_1.jsx)("span", { className: "manual-paper__dot" }), " MONAD / LANGUAGE DOCUMENTATION", currentIndex >= 0 && (0, jsx_runtime_1.jsxs)("span", { className: "manual-paper__chapter-count", children: [String(currentIndex + 1).padStart(2, '0'), " ", (0, jsx_runtime_1.jsxs)("small", { children: ["/ ", String(pages.length).padStart(2, '0')] })] })] }), (0, jsx_runtime_1.jsx)("h1", { children: currentTitle }), (0, jsx_runtime_1.jsxs)("p", { className: "manual-paper__subtitle", children: [pages.find(page => page.path === path)?.group || 'Documentation', " ", (0, jsx_runtime_1.jsx)("span", { children: "\u00B7" }), catalog?.imported_pages ? 'Adapted Agda draft · verification needed' : catalog?.editable ? 'Editable local scaffold' : 'Compiler-generated reference', shelf.recent.find(v => v.path === path)?.progress > 0 && (0, jsx_runtime_1.jsxs)(jsx_runtime_1.Fragment, { children: [(0, jsx_runtime_1.jsx)("span", { children: "\u00B7" }), shelf.recent.find(v => v.path === path)?.progress, "% read"] })] })] }), busy ? (0, jsx_runtime_1.jsxs)("div", { className: "manual-paper__message", role: "status", children: [(0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "book" }), (0, jsx_runtime_1.jsx)("h2", { children: "Opening chapter" }), (0, jsx_runtime_1.jsx)("p", { children: "Reading the local manual\u2026" })] }) :
                                        error ? (0, jsx_runtime_1.jsxs)("div", { className: "manual-paper__message", role: "alert", children: [(0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "alert" }), (0, jsx_runtime_1.jsx)("h2", { children: "Documentation unavailable" }), (0, jsx_runtime_1.jsx)("p", { children: error }), (0, jsx_runtime_1.jsx)("button", { type: "button", onClick: () => navigate(manual_api_1.DEFAULT_PAGE), children: "Return to manual home" })] }) :
                                            (0, jsx_runtime_1.jsx)("article", { ref: articleRef, className: "manual-paper__document", "aria-label": currentTitle, onClick: onContentClick, dangerouslySetInnerHTML: { __html: doc?.html || '' } }), !busy && !error && (0, jsx_runtime_1.jsxs)("footer", { className: "manual-paper__footer", children: [(0, jsx_runtime_1.jsx)("p", { className: "manual-paper__footer-title", children: "Continue reading" }), (0, jsx_runtime_1.jsxs)("div", { className: "manual-paper__continuations", children: [before ? (0, jsx_runtime_1.jsxs)("button", { type: "button", onClick: () => navigate(before.path), children: [(0, jsx_runtime_1.jsx)("span", { children: "PREVIOUS CHAPTER" }), (0, jsx_runtime_1.jsx)("strong", { children: before.title }), (0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "chevron" })] }) : (0, jsx_runtime_1.jsx)("div", {}), after ? (0, jsx_runtime_1.jsxs)("button", { type: "button", onClick: () => navigate(after.path), children: [(0, jsx_runtime_1.jsx)("span", { children: "NEXT CHAPTER" }), (0, jsx_runtime_1.jsx)("strong", { children: after.title }), (0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "chevron" })] }) : (0, jsx_runtime_1.jsx)("div", {})] }), (0, jsx_runtime_1.jsxs)("div", { className: "manual-paper__colophon", children: [(0, jsx_runtime_1.jsx)("span", { children: "M" }), (0, jsx_runtime_1.jsx)("span", { children: "Monad documentation \u00B7 local reference" })] })] })] })] }), panel === 'library' && (0, jsx_runtime_1.jsx)(ReadingWorkspace_1.ReadingSheet, { title: "Manual library", eyebrow: "MONAD REFERENCE", onClose: () => setPanel(null), children: (0, jsx_runtime_1.jsx)(BookList, { compact: true, pages: pages, current: path, query: filter, setQuery: setFilter, bookmarks: shelf.saved, onChoose: value => navigate(value) }) }), panel === 'outline' && (0, jsx_runtime_1.jsx)(ReadingWorkspace_1.ReadingSheet, { title: "In this chapter", eyebrow: "SECTION NAVIGATION", onClose: () => setPanel(null), children: (0, jsx_runtime_1.jsx)(Outline, { doc: doc, active: active, onJump: id => { jump(id); setPanel(null); } }) }), panel === 'shelf' && (0, jsx_runtime_1.jsx)(ReadingWorkspace_1.ReadingSheet, { title: "Reading desk", eyebrow: "LOCAL \u00B7 PRIVATE \u00B7 ON THIS DEVICE", onClose: () => setPanel(null), children: (0, jsx_runtime_1.jsxs)("div", { className: "manual-shelf", children: [(0, jsx_runtime_1.jsxs)("div", { className: "manual-shelf__heading", children: [(0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "checklist" }), (0, jsx_runtime_1.jsx)("h3", { children: "Saved chapters" }), (0, jsx_runtime_1.jsx)("small", { children: shelf.saved.length })] }), shelf.saved.length ? (0, jsx_runtime_1.jsx)("div", { className: "manual-shelf__entries", children: shelf.saved.map(savedPath => {
                                        const entry = pages.find(p => p.path === savedPath);
                                        return entry ? (0, jsx_runtime_1.jsxs)("div", { className: "manual-shelf__entry", children: [(0, jsx_runtime_1.jsxs)("button", { type: "button", onClick: () => navigate(savedPath), children: [(0, jsx_runtime_1.jsx)("strong", { children: entry.title }), (0, jsx_runtime_1.jsx)("small", { children: entry.group })] }), (0, jsx_runtime_1.jsx)("button", { type: "button", className: "manual-shelf__remove", title: `Remove ${entry.title} from saved chapters`, "aria-label": `Remove ${entry.title} from saved chapters`, onClick: () => setShelf(prev => (0, manual_shelf_1.toggleSaved)(prev, savedPath)), children: (0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "check" }) })] }, savedPath) : null;
                                    }) }) : (0, jsx_runtime_1.jsxs)("p", { className: "manual-shelf__empty", children: ["Save a chapter with ", (0, jsx_runtime_1.jsx)("kbd", { children: "b" }), " or the checkmark control to keep it here."] }), (0, jsx_runtime_1.jsxs)("div", { className: "manual-shelf__heading", children: [(0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "history" }), (0, jsx_runtime_1.jsx)("h3", { children: "Recently read" }), (0, jsx_runtime_1.jsx)("button", { type: "button", onClick: () => setShelf(prev => ({ ...prev, recent: [] })), children: "Clear history" })] }), shelf.recent.length ? (0, jsx_runtime_1.jsx)("div", { className: "manual-shelf__entries", children: shelf.recent.map(visit => {
                                        const entry = pages.find(p => p.path === visit.path);
                                        return entry ? (0, jsx_runtime_1.jsxs)("button", { className: "manual-shelf__recent", type: "button", onClick: () => navigate(visit.path, '', false, true), children: [(0, jsx_runtime_1.jsxs)("span", { children: [(0, jsx_runtime_1.jsx)("strong", { children: entry.title }), (0, jsx_runtime_1.jsx)("small", { children: entry.group })] }), (0, jsx_runtime_1.jsxs)("span", { className: "manual-shelf__percent", children: [visit.progress, "%"] }), (0, jsx_runtime_1.jsx)("span", { className: "manual-shelf__bar", children: (0, jsx_runtime_1.jsx)("span", { style: { width: `${visit.progress}%` } }) })] }, visit.path) : null;
                                    }) }) : (0, jsx_runtime_1.jsx)("p", { className: "manual-shelf__empty", children: "Your reading history appears here as you open chapters." })] }) }), panel === 'search' && (0, jsx_runtime_1.jsx)(ReadingWorkspace_1.ReadingSheet, { title: "Find in the manual", eyebrow: "LOCAL FULL-TEXT SEARCH", onClose: () => setPanel(null), children: (0, jsx_runtime_1.jsxs)("div", { className: "manual-search", children: [(0, jsx_runtime_1.jsx)("div", { className: "manual-search__query", children: (0, jsx_runtime_1.jsx)(ReadingWorkspace_1.ReadingField, { id: "manual-search-input", value: query, onChange: setQuery, label: "Search full text", placeholder: "Definitions, concepts, examples\u2026", inputRef: searchInputRef }) }), (0, jsx_runtime_1.jsx)("div", { className: "manual-search__suggestions", "aria-label": "Example searches", children: ['Cubical', 'Universe', 'Type checking', 'Rewriting'].map(term => (0, jsx_runtime_1.jsxs)("button", { type: "button", onClick: () => { setQuery(term); setScope('all'); }, children: [(0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "search" }), term] }, term)) }), (0, jsx_runtime_1.jsxs)("div", { className: "manual-search__scope", children: [(0, jsx_runtime_1.jsxs)("label", { children: [(0, jsx_runtime_1.jsx)("input", { type: "radio", checked: scope === 'all', onChange: () => setScope('all') }), " Entire manual"] }), (0, jsx_runtime_1.jsxs)("label", { children: [(0, jsx_runtime_1.jsx)("input", { type: "radio", checked: scope === 'page', onChange: () => setScope('page') }), " This page"] })] }), (0, jsx_runtime_1.jsx)("div", { className: "manual-search__results", "aria-live": "polite", children: searchError ? (0, jsx_runtime_1.jsx)("p", { role: "alert", children: searchError }) :
                                        searching ? (0, jsx_runtime_1.jsx)("p", { children: "Searching local chapters\u2026" }) : !query.trim() ? (0, jsx_runtime_1.jsx)("p", { children: "Search within real, local documentation pages. Results open the exact section." }) :
                                            !hits.length ? (0, jsx_runtime_1.jsxs)("p", { children: ["No passages matched \u201C", query, "\u201D."] }) : hits.map((hit, index) => (0, jsx_runtime_1.jsxs)("button", { type: "button", onClick: () => onResult(hit), children: [(0, jsx_runtime_1.jsxs)("small", { children: [(0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "file" }), hit.title, " / ", hit.section] }), (0, jsx_runtime_1.jsx)("strong", { children: hit.section || hit.title }), (0, jsx_runtime_1.jsx)("span", { children: (0, jsx_runtime_1.jsx)(HighlightSnippet, { text: hit.snippet, query: query }) }), (0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "chevron" })] }, `${hit.path}:${hit.anchor}:${index}`)) })] }) }), panel === 'settings' && (0, jsx_runtime_1.jsx)(ReadingWorkspace_1.ReadingSheet, { title: "Reading preferences", eyebrow: "MAKE SPACE FOR THE TEXT", onClose: () => setPanel(null), children: (0, jsx_runtime_1.jsxs)("div", { className: "manual-preferences", children: [(0, jsx_runtime_1.jsx)(ManualThemePicker_1.ManualThemePicker, {}), (0, jsx_runtime_1.jsxs)("fieldset", { children: [(0, jsx_runtime_1.jsx)("legend", { children: "Typography" }), (0, jsx_runtime_1.jsx)("button", { type: "button", "aria-pressed": preferences.font === 'serif', onClick: () => update({ font: 'serif' }), children: "Serif" }), (0, jsx_runtime_1.jsx)("button", { type: "button", "aria-pressed": preferences.font === 'sans', onClick: () => update({ font: 'sans' }), children: "Sans serif" })] }), (0, jsx_runtime_1.jsxs)("fieldset", { children: [(0, jsx_runtime_1.jsx)("legend", { children: "Text size" }), (0, jsx_runtime_1.jsx)("button", { type: "button", onClick: () => update({ size: preferences.size - 1 }), "aria-label": "Decrease text size", children: "A\u2212" }), (0, jsx_runtime_1.jsxs)("output", { children: [preferences.size, "px"] }), (0, jsx_runtime_1.jsx)("button", { type: "button", onClick: () => update({ size: preferences.size + 1 }), "aria-label": "Increase text size", children: "A+" })] }), (0, jsx_runtime_1.jsxs)("fieldset", { children: [(0, jsx_runtime_1.jsx)("legend", { children: "Reading measure" }), (0, jsx_runtime_1.jsx)("button", { type: "button", "aria-pressed": preferences.measure === 'comfortable', onClick: () => update({ measure: 'comfortable' }), children: "Comfortable" }), (0, jsx_runtime_1.jsx)("button", { type: "button", "aria-pressed": preferences.measure === 'wide', onClick: () => update({ measure: 'wide' }), children: "Wide" })] }), (0, jsx_runtime_1.jsx)("button", { className: "manual-preferences__reset", type: "button", onClick: reset, children: "Restore defaults" })] }) }), panel === 'help' && (0, jsx_runtime_1.jsx)(ReadingWorkspace_1.ReadingSheet, { title: "Reader shortcuts", eyebrow: "KEYBOARD REFERENCE", onClose: () => setPanel(null), children: (0, jsx_runtime_1.jsx)("dl", { className: "manual-keymap", children: [['j / k', 'Scroll down / up'], ['n / p', 'Next / previous section'], ['[ / ]', 'Previous / next page'],
                                ['/', 'Search the local manual'], ['b', 'Save or unsave chapter'], ['r', 'Open reading desk'], ['t', 'Open chapter outline'], ['f', 'Toggle focus reading'], ['g', 'Top of page'], ['Home / End', 'Start / end of page'], ['?', 'This keymap']].map(([key, value]) => (0, jsx_runtime_1.jsxs)("div", { children: [(0, jsx_runtime_1.jsx)("dt", { children: (0, jsx_runtime_1.jsx)("kbd", { children: key }) }), (0, jsx_runtime_1.jsx)("dd", { children: value })] }, key)) }) })] }), lightbox && (0, jsx_runtime_1.jsxs)("div", { className: "manual-image-overlay", role: "dialog", "aria-modal": "true", "aria-label": "Expanded manual image", onClick: () => setLightbox(null), onKeyDown: event => { if (event.key === 'Escape')
                    setLightbox(null); }, children: [(0, jsx_runtime_1.jsx)("button", { type: "button", "aria-label": "Close image", onClick: () => setLightbox(null), children: "\u00D7" }), (0, jsx_runtime_1.jsx)("img", { src: lightbox, alt: "Expanded documentation illustration" })] }), toast && (0, jsx_runtime_1.jsx)("div", { className: "manual-toast", role: "status", children: toast }), (0, jsx_runtime_1.jsx)("div", { className: "reading-sr-only", role: "status", "aria-live": "polite", children: busy ? 'Loading manual' : error || `${currentTitle} ready` })] });
}

},
"src/components/icons/NytrixIcon.tsx":function(module,exports,require){
"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.NytrixIcon = NytrixIcon;
const jsx_runtime_1 = require("react/jsx-runtime");
// Uses the repository's Nytrix SVGs through CSS masks so icons inherit the
// current theme's foreground color without introducing third-party glyphs.
function NytrixIcon({ name, className = '' }) {
    return (0, jsx_runtime_1.jsx)("span", { "aria-hidden": "true", className: `nytrix nytrix--${name} ${className}`.trim() });
}

},
"src/components/reading/ReadingWorkspace.tsx":function(module,exports,require){
"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.ReadingWorkspace = ReadingWorkspace;
exports.ReadingRailHeading = ReadingRailHeading;
exports.ReadingButton = ReadingButton;
exports.ReadingIconButton = ReadingIconButton;
exports.ReadingField = ReadingField;
exports.ReadingListButton = ReadingListButton;
exports.ReadingEmpty = ReadingEmpty;
exports.ReadingSheet = ReadingSheet;
const jsx_runtime_1 = require("react/jsx-runtime");
const react_1 = require("react");
const NytrixIcon_1 = require("../icons/NytrixIcon");
require("./reading-workspace.css");
/** Reading primitives are content-agnostic: Info, Org, Wiki and manuals can
 * share their layout, command surfaces, landmark semantics and focus policy. */
function ReadingWorkspace({ left, right, children, className = '' }) {
    return (0, jsx_runtime_1.jsx)("div", { className: "reading-workspace-frame", children: (0, jsx_runtime_1.jsxs)("div", { className: `reading-workspace ${className}`, children: [left && (0, jsx_runtime_1.jsx)("aside", { className: "reading-workspace__left", "aria-label": "Library navigation", children: left }), (0, jsx_runtime_1.jsx)("div", { className: "reading-workspace__main", children: children }), right && (0, jsx_runtime_1.jsx)("aside", { className: "reading-workspace__right", "aria-label": "Document outline", children: right })] }) });
}
function ReadingRailHeading({ eyebrow, title, action }) {
    return (0, jsx_runtime_1.jsxs)("div", { className: "reading-rail-heading", children: [(0, jsx_runtime_1.jsxs)("div", { children: [(0, jsx_runtime_1.jsx)("span", { className: "reading-eyebrow", children: eyebrow }), (0, jsx_runtime_1.jsx)("h2", { children: title })] }), action] });
}
function ReadingButton({ icon, label, selected = false, shortcut, children, disabled, onClick, className = '' }) {
    return (0, jsx_runtime_1.jsxs)("button", { className: `reading-button ${selected ? 'is-selected' : ''} ${className}`, type: "button", "aria-label": label, "aria-pressed": selected || undefined, title: shortcut ? `${label} (${shortcut})` : label, disabled: disabled, onClick: onClick, children: [(0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: icon }), children && (0, jsx_runtime_1.jsx)("span", { className: "reading-button__text", children: children }), shortcut && (0, jsx_runtime_1.jsx)("kbd", { children: shortcut })] });
}
function ReadingIconButton({ icon, label, onClick, disabled = false, pressed, shortcut, className = '' }) {
    return (0, jsx_runtime_1.jsx)("button", { type: "button", className: `reading-icon-button ${className}`, "aria-label": label, "aria-pressed": pressed, title: shortcut ? `${label} · ${shortcut}` : label, disabled: disabled, onClick: onClick, children: (0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: icon }) });
}
function ReadingField({ id, value, onChange, placeholder, label, inputRef }) {
    return (0, jsx_runtime_1.jsxs)("div", { className: "reading-search-field", children: [(0, jsx_runtime_1.jsx)("label", { htmlFor: id, className: "reading-sr-only", children: label }), (0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "search" }), (0, jsx_runtime_1.jsx)("input", { id: id, type: "search", ref: inputRef, value: value, autoComplete: "off", placeholder: placeholder, onChange: event => onChange(event.target.value) }), value && (0, jsx_runtime_1.jsx)("button", { type: "button", "aria-label": `Clear ${label.toLowerCase()}`, onClick: () => onChange(''), children: "\u00D7" })] });
}
function ReadingListButton({ active, icon, title, description, trailing, onClick }) {
    return (0, jsx_runtime_1.jsxs)("button", { className: `reading-list-button ${active ? 'is-active' : ''}`, "aria-current": active ? 'page' : undefined, type: "button", onClick: onClick, title: title, children: [icon && (0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: icon }), (0, jsx_runtime_1.jsxs)("span", { className: "reading-list-button__content", children: [(0, jsx_runtime_1.jsx)("strong", { children: title }), description && (0, jsx_runtime_1.jsx)("small", { children: description })] }), trailing && (0, jsx_runtime_1.jsx)("span", { className: "reading-list-button__trailing", children: trailing })] });
}
function ReadingEmpty({ icon, title, description }) {
    return (0, jsx_runtime_1.jsxs)("div", { className: "reading-empty", children: [(0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: icon }), (0, jsx_runtime_1.jsx)("strong", { children: title }), (0, jsx_runtime_1.jsx)("p", { children: description })] });
}
/** One reusable accessible overlay. It restores focus and traps Tab inside;
 * the surrounding reader's keymap yields while this dialog is active. */
function ReadingSheet({ title, eyebrow, children, onClose, className = '' }) {
    const sheet = (0, react_1.useRef)(null);
    const previousFocus = (0, react_1.useRef)(null);
    (0, react_1.useEffect)(() => {
        previousFocus.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
        const first = sheet.current?.querySelector('input,button,[tabindex="0"]');
        first?.focus({ preventScroll: true });
        const keydown = (event) => {
            if (event.key === 'Escape') {
                event.preventDefault();
                event.stopPropagation();
                onClose();
                return;
            }
            if (event.key !== 'Tab' || !sheet.current)
                return;
            const all = Array.from(sheet.current.querySelectorAll('input:not(:disabled),button:not(:disabled),a[href],[tabindex="0"]'))
                .filter(element => element.getClientRects().length > 0);
            if (!all.length)
                return;
            const first = all[0], last = all[all.length - 1];
            if (event.shiftKey && document.activeElement === first) {
                event.preventDefault();
                last.focus();
            }
            else if (!event.shiftKey && document.activeElement === last) {
                event.preventDefault();
                first.focus();
            }
        };
        document.addEventListener('keydown', keydown, true);
        return () => { document.removeEventListener('keydown', keydown, true); previousFocus.current?.focus({ preventScroll: true }); };
    }, [onClose]);
    return (0, jsx_runtime_1.jsx)("div", { className: "reading-overlay", onMouseDown: event => { if (event.target === event.currentTarget)
            onClose(); }, children: (0, jsx_runtime_1.jsxs)("section", { ref: sheet, role: "dialog", "aria-modal": "true", "aria-label": title, className: `reading-sheet ${className}`, children: [(0, jsx_runtime_1.jsxs)("header", { className: "reading-sheet__heading", children: [(0, jsx_runtime_1.jsxs)("div", { children: [eyebrow && (0, jsx_runtime_1.jsx)("span", { className: "reading-eyebrow", children: eyebrow }), (0, jsx_runtime_1.jsx)("h2", { children: title })] }), (0, jsx_runtime_1.jsx)(ReadingIconButton, { icon: "check", label: "Close panel", onClick: onClose })] }), children] }) });
}

},
"src/components/reading/useReadingPreferences.ts":function(module,exports,require){
"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.DEFAULT_READING_PREFERENCES = void 0;
exports.normalizeReadingPreferences = normalizeReadingPreferences;
exports.useReadingPreferences = useReadingPreferences;
const react_1 = require("react");
exports.DEFAULT_READING_PREFERENCES = { font: 'serif', size: 18, measure: 'comfortable' };
const KEY = 'monad:reading:v1';
function normalizeReadingPreferences(raw) {
    if (!raw || typeof raw !== 'object')
        return { ...exports.DEFAULT_READING_PREFERENCES };
    const item = raw;
    return {
        font: item.font === 'sans' ? 'sans' : 'serif',
        measure: item.measure === 'wide' ? 'wide' : 'comfortable',
        size: typeof item.size === 'number' && Number.isFinite(item.size) ? Math.max(15, Math.min(22, Math.round(item.size))) : 18,
    };
}
function initial() {
    try {
        return normalizeReadingPreferences(JSON.parse(localStorage.getItem(KEY) || 'null'));
    }
    catch {
        return { ...exports.DEFAULT_READING_PREFERENCES };
    }
}
/** Reader preferences follow the person across Info and future React readers. */
function useReadingPreferences() {
    const [preferences, setPreferences] = (0, react_1.useState)(initial);
    (0, react_1.useEffect)(() => { try {
        localStorage.setItem(KEY, JSON.stringify(preferences));
    }
    catch { /* optional */ } }, [preferences]);
    return { preferences, update: (next) => setPreferences(prev => normalizeReadingPreferences({ ...prev, ...next })), reset: () => setPreferences({ ...exports.DEFAULT_READING_PREFERENCES }) };
}

},
"src/features/manual/manual-api.ts":function(module,exports,require){
"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.DEFAULT_PAGE = exports.MANUAL_ROOT = void 0;
exports.normalizeManualPath = normalizeManualPath;
exports.initialManualTarget = initialManualTarget;
exports.readerHref = readerHref;
exports.rawHref = rawHref;
exports.fetchCatalog = fetchCatalog;
exports.fetchPage = fetchPage;
exports.searchPages = searchPages;
/** The Mark URL remains stable whether pages are compiled or editable starters. */
exports.MANUAL_ROOT = '/documentation/reference/mark/';
exports.DEFAULT_PAGE = 'index.html';
function normalizeManualPath(value) {
    if (typeof value !== 'string' || !value || value.includes('\\') || value.includes('\0'))
        return null;
    let text = value.trim();
    if (text.startsWith(exports.MANUAL_ROOT))
        text = text.slice(exports.MANUAL_ROOT.length);
    if (text.startsWith('mark/'))
        text = text.slice(5);
    if (text === 'mark' || text === '')
        return exports.DEFAULT_PAGE;
    if (text.startsWith('/') || text.includes('?') || text.includes('#'))
        return null;
    try {
        text = decodeURIComponent(text);
    }
    catch {
        return null;
    }
    if (text.split('/').some(segment => !segment || segment === '.' || segment === '..' || segment.startsWith('.')))
        return null;
    return /^[\p{L}\p{N}_/-]+\.html$/u.test(text) ? text : null;
}
function initialManualTarget() {
    const params = new URLSearchParams(location.search);
    return { path: normalizeManualPath(params.get('manual') || exports.DEFAULT_PAGE) || exports.DEFAULT_PAGE,
        anchor: decodeURIComponent(location.hash.slice(1)) };
}
function readerHref(path, anchor = '') {
    const clean = normalizeManualPath(path) || exports.DEFAULT_PAGE;
    return `reader.html?manual=${encodeURIComponent('mark/' + clean)}${anchor ? '#' + encodeURIComponent(anchor) : ''}`;
}
function rawHref(path) {
    const normalized = normalizeManualPath(path) || exports.DEFAULT_PAGE;
    return exports.MANUAL_ROOT + normalized.split('/').map(encodeURIComponent).join('/') + '?__manual_raw=1';
}
async function fetchCatalog(signal) {
    const result = await fetch('/__api/manual/catalog', { signal, cache: 'no-store' });
    if (!result.ok)
        throw new Error(`Manual catalog unavailable (HTTP ${result.status})`);
    const payload = await result.json();
    if (!Array.isArray(payload.pages))
        throw new Error('Invalid manual catalog');
    return { ...payload, pages: payload.pages.filter(page => normalizeManualPath(page.path) === page.path) };
}
async function fetchPage(path, signal) {
    if (!normalizeManualPath(path))
        throw new Error('Invalid manual page');
    const response = await fetch(rawHref(path), { signal, cache: 'no-store' });
    if (!response.ok)
        throw new Error(`Page unavailable (HTTP ${response.status})`);
    return response.text();
}
async function searchPages(query, scope, signal) {
    const params = new URLSearchParams({ q: query.slice(0, 180), manual: 'mark' });
    if (scope)
        params.set('scope', scope);
    const response = await fetch(`/__api/manual-search?${params}`, { signal, cache: 'no-store' });
    if (!response.ok)
        throw new Error(`Search unavailable (HTTP ${response.status})`);
    return response.json();
}

},
"src/features/manual/manual-document.ts":function(module,exports,require){
"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.parseManual = parseManual;
const manual_api_1 = require("./manual-api");
const manual_crossrefs_1 = require("./manual-crossrefs");
const BLOCKED = 'script,style,iframe,object,embed,form,button,input,select,textarea,base,meta,link,video,audio,canvas,svg,template';
const ASSET_EXT = /\.(?:svg|png|jpg|jpeg|gif|webp)$/i;
function slug(text) { return text.toLocaleLowerCase().normalize('NFKD').replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '').slice(0, 90) || 'section'; }
/** Source HTML is untrusted, even when it comes from a local generator.
 * Strip executable content and reject cross-root paths before inserting it. */
function parseManual(html, path) {
    const doc = new DOMParser().parseFromString(html, 'text/html');
    const root = doc.querySelector('.document-main,.document .body,.document,main[role="main"],main,article');
    if (!root)
        throw new Error('This page has no readable document body');
    const content = root.cloneNode(true);
    content.querySelectorAll(BLOCKED + ',.sphinxsidebar,.sphinxsidebarwrapper,.related,.footer,.headerlink').forEach(el => el.remove());
    const base = new URL(manual_api_1.MANUAL_ROOT + path, location.origin);
    for (const node of [content, ...Array.from(content.querySelectorAll('*'))]) {
        for (const { name } of Array.from(node.attributes)) {
            if (!['id', 'class', 'title', 'alt', 'href', 'src', 'lang', 'dir', 'rowspan', 'colspan', 'scope', 'role', 'aria-label', 'aria-describedby', 'aria-hidden', 'start'].includes(name))
                node.removeAttribute(name);
        }
        if (node instanceof HTMLAnchorElement) {
            const value = node.getAttribute('href') || '';
            if (!value) {
                node.removeAttribute('href');
                continue;
            }
            if (value.startsWith('#'))
                continue;
            let url;
            try {
                url = new URL(value, base);
            }
            catch {
                node.removeAttribute('href');
                continue;
            }
            if (url.origin === location.origin && url.pathname.startsWith(manual_api_1.MANUAL_ROOT)) {
                const raw = url.pathname.slice(manual_api_1.MANUAL_ROOT.length);
                const local = (0, manual_api_1.normalizeManualPath)(raw);
                if (local)
                    node.href = (0, manual_api_1.readerHref)(local, url.hash ? decodeURIComponent(url.hash.slice(1)) : '');
                else
                    node.removeAttribute('href');
            }
            else if (url.origin === location.origin && url.pathname.startsWith('/documentation/')) {
                // Source references and related site pages are local, not external.
                // Let the shared navigation router handle Source Desk split panes.
                node.href = url.pathname + url.search + url.hash;
            }
            else if (['https:', 'http:', 'mailto:'].includes(url.protocol)) {
                node.href = url.href;
                node.rel = 'noopener noreferrer';
                node.target = '_blank';
            }
            else
                node.removeAttribute('href');
        }
        else if (node instanceof HTMLImageElement) {
            let url;
            try {
                url = new URL(node.getAttribute('src') || '', base);
            }
            catch {
                node.remove();
                continue;
            }
            if (url.origin !== location.origin || !url.pathname.startsWith(manual_api_1.MANUAL_ROOT) || !ASSET_EXT.test(url.pathname)) {
                node.remove();
                continue;
            }
            node.src = url.pathname + '?__manual_raw=1';
            node.loading = 'lazy';
            node.decoding = 'async';
        }
    }
    const headings = [];
    const seen = new Set();
    content.querySelectorAll('h1,h2,h3,h4').forEach((heading, i) => {
        let id = heading.id || heading.closest('section[id]')?.id || slug(heading.textContent || 'section');
        if (seen.has(id))
            id = `${id}-${i + 1}`;
        seen.add(id);
        heading.id = id;
        headings.push({ id, text: (heading.textContent || '').trim(), level: Number(heading.tagName[1]) });
    });
    // A deep link icon on every heading, including Sphinx sections. The button
    // is authored here so imported HTML cannot attach scripts or event handlers.
    content.querySelectorAll('h2,h3,h4').forEach(heading => {
        const label = doc.createElement('a');
        label.className = 'manual-heading-link';
        label.href = '#' + encodeURIComponent(heading.id);
        label.setAttribute('aria-label', 'Copy a link to ' + (heading.textContent || 'this section').trim());
        const icon = doc.createElement('span');
        icon.className = 'nytrix nytrix--link';
        icon.setAttribute('aria-hidden', 'true');
        label.append(icon);
        heading.append(label);
    });
    // Keep real table markup intact, even for hundreds of columns, and let the
    // central reading surface scroll the table locally instead of overflowing.
    content.querySelectorAll('table').forEach(table => {
        const wrapper = doc.createElement('div');
        wrapper.className = 'manual-table-scroll';
        table.parentElement?.insertBefore(wrapper, table);
        wrapper.append(table);
    });
    // Imported Sphinx fragments may already have Pygments spans. Only tokenize
    // plain-text code where no upstream highlighter exists. Never change bytes.
    const colorize = (element) => {
        if (element.querySelector('span,a,em,strong'))
            return;
        const text = element.textContent || '';
        if (!text || text.length > 16000)
            return;
        const re = /(--[^\n]*|"(?:[^"\\]|\\.)*"|\b(?:module|where|import|open|data|record|Set|Type|postulate|rewrite|with|let|in|case|of|instance|private|abstract|mutual|field|pattern|forall|fun|inductive|def|theorem|opaque|quantity)\b|#[tf]\b|\b\d+(?:\.\d+)?\b|[→←∀λℕΣΠ⊥⊤≡∧∨↔↑↓⟨⟩]|\b[A-Z][\p{L}\p{N}_]*\b)/gu;
        let last = 0;
        const fragment = doc.createDocumentFragment();
        for (const match of text.matchAll(re)) {
            if (match.index > last)
                fragment.append(doc.createTextNode(text.slice(last, match.index)));
            const token = doc.createElement('span');
            token.textContent = match[0];
            token.className = match[0].startsWith('--') ? 'manual-token--comment' : match[0].startsWith('"') ? 'manual-token--string' :
                /^\d/.test(match[0]) ? 'manual-token--number' : /^#/.test(match[0]) ? 'manual-token--bool' :
                    /^[→←∀λℕΣΠ⊥⊤≡∧∨↔↑↓⟨⟩]$/u.test(match[0]) ? 'manual-token--operator' :
                        /^[A-Z]/u.test(match[0]) ? 'manual-token--type' : 'manual-token--keyword';
            fragment.append(token);
            last = match.index + match[0].length;
        }
        if (!last)
            return;
        fragment.append(doc.createTextNode(text.slice(last)));
        element.replaceChildren(fragment);
    };
    content.querySelectorAll('pre').forEach(pre => {
        const code = pre.querySelector('code') || pre;
        colorize(code);
        const lines = (code.textContent || '').replace(/\n$/, '').split('\n').length;
        const hint = pre.closest('.highlight-agda,.highlight-lagda') ? 'Agda' : pre.closest('.highlight-monad') ? 'Monad' : 'Source';
        pre.classList.add('manual-codeblock');
        const label = doc.createElement('span');
        label.className = 'manual-code-label';
        label.textContent = `${hint.toUpperCase()} · ${lines} ${lines === 1 ? 'LINE' : 'LINES'}`;
        pre.append(label);
        const button = doc.createElement('button');
        button.className = 'manual-copy';
        button.type = 'button';
        button.setAttribute('aria-label', 'Copy code example');
        const copy = doc.createElement('span');
        copy.className = 'nytrix nytrix--copy';
        copy.setAttribute('aria-hidden', 'true');
        button.append(copy, doc.createTextNode('Copy'));
        pre.append(button);
        if (lines >= 10) {
            const fold = doc.createElement('button');
            fold.type = 'button';
            fold.className = 'manual-code-fold';
            fold.setAttribute('aria-expanded', 'true');
            fold.title = 'Collapse this code example';
            const glyph = doc.createElement('span');
            glyph.className = 'nytrix nytrix--chevron';
            glyph.setAttribute('aria-hidden', 'true');
            fold.append(glyph, doc.createTextNode('Fold'));
            pre.append(fold);
        }
    });
    (0, manual_crossrefs_1.addManualCrossrefs)(content, doc, path);
    const title = headings.find(item => item.level === 1)?.text || doc.title.replace(/\s+[—–-].*$/, '') || 'Monad manual';
    return { html: content.innerHTML, headings, title };
}

},
"src/features/manual/manual-crossrefs.ts":function(module,exports,require){
"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.MANUAL_TERMS = void 0;
exports.addManualCrossrefs = addManualCrossrefs;
const manual_api_1 = require("./manual-api");
/** Documentation-reference links are attached only to explanatory prose.
 * Typechecked examples remain untouched, byte-for-byte. The local destination
 * table is checked by verify_agda_parity.py against catalog.json. */
exports.MANUAL_TERMS = [
    ['Dependent pattern matching', 'language/dependent-pattern-matching.html'],
    ['Generalization of declared variables', 'language/generalization-of-declared-variables.html'],
    ['Positivity checking', 'language/positivity-checking.html'],
    ['Termination checking', 'language/termination-checking.html'],
    ['Coverage checking', 'language/coverage-checking.html'],
    ['Universe levels', 'language/universe-levels.html'],
    ['Instance arguments', 'language/instance-arguments.html'],
    ['Implicit arguments', 'language/implicit-arguments.html'],
    ['Pattern synonyms', 'language/pattern-synonyms.html'],
    ['Module system', 'language/module-system.html'],
    ['Mixfix operators', 'language/mixfix-operators.html'],
    ['Function types', 'language/function-types.html'],
    ['Record types', 'language/record-types.html'],
    ['Data types', 'language/data-types.html'],
    ['Sort system', 'language/sort-system.html'],
    ['With-abstraction', 'language/with-abstraction.html'],
    ['Local rewriting', 'language/local-rewriting.html'],
    ['Lossy unification', 'language/lossy-unification.html'],
    ['Irrelevance', 'language/irrelevance.html'],
    ['Reflection', 'language/reflection.html'],
    ['Cubical', 'language/cubical.html'],
    ['Copatterns', 'language/copatterns.html'],
    ['Coinduction', 'language/coinduction.html'],
    ['Postulates', 'language/postulates.html'],
    ['Pragmas', 'language/pragmas.html'],
    ['Rewriting', 'language/rewriting.html'],
    ['Literate programming', 'tools/literate-programming.html'],
    ['Command-line options', 'tools/command-line-options.html'],
    ['Emacs Mode', 'tools/emacs-mode.html'],
    ['Quantitative usage', 'language/quantities.html'],
    ['Identity types', 'language/identity-types.html'],
];
const escapeRegExp = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const expression = new RegExp(`(?<![\\p{L}\\p{N}_])(${[...exports.MANUAL_TERMS].sort((a, b) => b[0].length - a[0].length).map(([text]) => escapeRegExp(text)).join('|')})(?![\\p{L}\\p{N}_])`, 'giu');
const lookup = new Map(exports.MANUAL_TERMS.map(([term, path]) => [term.toLocaleLowerCase(), path]));
/** Adds genuine links to chapter names. Never changes a literal source sample. */
function addManualCrossrefs(content, owner, currentPath) {
    const walker = owner.createTreeWalker(content, NodeFilter.SHOW_TEXT);
    const candidates = [];
    while (walker.nextNode()) {
        const text = walker.currentNode;
        const parent = text.parentElement;
        if (!parent || !text.data.trim() || !parent.closest('p,li,dd,blockquote'))
            continue;
        if (parent.closest('a,pre,code,kbd,samp,script,style,h1,h2,h3,h4,.highlight,.admonition-title,.manual-original-credit'))
            continue;
        if (candidates.length < 1200)
            candidates.push(text);
    }
    let count = 0;
    for (const text of candidates) {
        if (count >= 160)
            break;
        const source = text.data;
        expression.lastIndex = 0;
        const matches = Array.from(source.matchAll(expression));
        if (!matches.length)
            continue;
        const fragment = owner.createDocumentFragment();
        let position = 0, localCount = 0;
        for (const match of matches) {
            const word = match[0], target = lookup.get(word.toLocaleLowerCase());
            if (!target || target === currentPath || match.index === undefined)
                continue;
            fragment.append(owner.createTextNode(source.slice(position, match.index)));
            const link = owner.createElement('a');
            link.href = (0, manual_api_1.readerHref)(target);
            link.className = 'manual-crossref';
            link.title = `Read ${word} in the Monad reference`;
            link.append(owner.createTextNode(word));
            fragment.append(link);
            position = match.index + word.length;
            count++;
            localCount++;
            if (localCount >= 3 || count >= 160)
                break;
        }
        if (!localCount)
            continue;
        fragment.append(owner.createTextNode(source.slice(position)));
        text.parentNode?.replaceChild(fragment, text);
    }
    return count;
}

},
"src/features/manual/ManualThemePicker.tsx":function(module,exports,require){
"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.ManualThemePicker = ManualThemePicker;
const jsx_runtime_1 = require("react/jsx-runtime");
const react_1 = require("react");
const NytrixIcon_1 = require("../../components/icons/NytrixIcon");
/** Shares the ONE theme engine used by History, Info, Source, and the shell. */
function ManualThemePicker() {
    const themeAPI = () => window.MonadThemes;
    const [active, setActive] = (0, react_1.useState)(() => document.documentElement.dataset.theme || 'paper');
    (0, react_1.useEffect)(() => {
        const sync = () => setActive(themeAPI()?.current()?.id || document.documentElement.dataset.theme || 'paper');
        sync();
        window.addEventListener('monad-theme-change', sync);
        window.addEventListener('storage', sync);
        return () => { window.removeEventListener('monad-theme-change', sync); window.removeEventListener('storage', sync); };
    }, []);
    const options = themeAPI()?.themes || [];
    return (0, jsx_runtime_1.jsxs)("fieldset", { className: "manual-theme-picker", children: [(0, jsx_runtime_1.jsxs)("legend", { children: [(0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "atom" }), " Appearance ", (0, jsx_runtime_1.jsx)("span", { children: "Shared with Monad" })] }), (0, jsx_runtime_1.jsx)("div", { className: "manual-theme-picker__options", role: "group", "aria-label": "Documentation color theme", children: options.map(option => (0, jsx_runtime_1.jsxs)("button", { type: "button", "aria-pressed": active === option.id, className: "manual-theme-picker__choice", onClick: () => { if (themeAPI()?.apply(option.id))
                        setActive(option.id); }, children: [(0, jsx_runtime_1.jsx)("span", { className: "manual-theme-picker__swatch", "aria-hidden": "true", style: { background: option.swatches?.[0] || 'var(--ui-paper)', color: option.swatches?.[1] || 'var(--ui-ink)' }, children: (0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "book" }) }), (0, jsx_runtime_1.jsxs)("span", { children: [(0, jsx_runtime_1.jsx)("strong", { children: option.label }), (0, jsx_runtime_1.jsx)("small", { children: option.detail || 'Theme' })] }), active === option.id && (0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "check" })] }, option.id)) }), (0, jsx_runtime_1.jsx)("p", { children: "Your selection follows you across the documentation, GNU Info, Git History and Source Desk." })] });
}

},
"src/features/manual/manual-semantics.ts":function(module,exports,require){
"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.manualPageIcon = manualPageIcon;
exports.manualGroupIcon = manualGroupIcon;
/** The same small icon vocabulary as the shell, used with real reader semantics. */
function manualPageIcon(page) {
    const path = page.path.toLowerCase();
    if (path.includes('cubical') || path.includes('equality') || path.includes('universe') || path.includes('sort'))
        return 'atom';
    if (path.includes('type') || path.includes('modalit') || path.includes('coinduction') || path.includes('prop'))
        return 'math';
    if (path.includes('compiler') || path.includes('backend') || path.includes('optimization'))
        return 'cpu';
    if (path.includes('module') || path.includes('record') || path.includes('data-type') || path.includes('built-in'))
        return 'layers';
    if (path.includes('scope') || path.includes('search') || path.includes('index'))
        return 'search';
    if (path.includes('termination') || path.includes('coverage') || path.includes('positivity') || path.includes('checking'))
        return 'shield';
    if (path.includes('refl') || path.includes('rewrit') || path.includes('pattern'))
        return 'workflow';
    if (path.includes('editor') || path.includes('emacs'))
        return 'window';
    if (path.includes('installation') || path.includes('library-management'))
        return 'package';
    if (path.includes('command') || path.includes('debug'))
        return 'terminal';
    if (path.includes('html') || path.includes('latex') || path.includes('literate'))
        return 'file';
    if (path.includes('license') || path.includes('contribute'))
        return 'checklist';
    if (path.includes('syntax') || path.includes('lambda') || path.includes('function') || path.includes('lexical'))
        return 'code';
    if (page.group === 'Getting Started')
        return 'zap';
    if (page.group === 'Tools')
        return 'wrench';
    if (page.group === 'Language Reference')
        return 'book';
    if (page.group === 'Monad Extensions')
        return 'network';
    return 'file';
}
function manualGroupIcon(group) {
    const table = {
        'Getting Started': 'zap', 'Language Reference': 'math', Tools: 'wrench', Contribute: 'git-branch',
        About: 'info', 'Indices and tables': 'list', 'Monad Extensions': 'layers', Overview: 'home'
    };
    return table[group] || 'library';
}

},
"src/features/manual/ManualRelated.tsx":function(module,exports,require){
"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.linkedChapters = linkedChapters;
exports.ManualRelated = ManualRelated;
const jsx_runtime_1 = require("react/jsx-runtime");
const react_1 = require("react");
const NytrixIcon_1 = require("../../components/icons/NytrixIcon");
const manual_semantics_1 = require("./manual-semantics");
const manual_api_1 = require("./manual-api");
/** Only verified, navigable local chapter targets are offered. No fake links. */
function linkedChapters(doc, pages, current) {
    if (!doc)
        return [];
    const known = new Map(pages.map(page => [page.path, page]));
    const found = [];
    const seen = new Set();
    const parser = new DOMParser().parseFromString(doc.html, 'text/html');
    for (const a of parser.querySelectorAll('a[href]')) {
        try {
            const url = new URL(a.getAttribute('href') || '', location.href);
            const path = (0, manual_api_1.normalizeManualPath)(url.searchParams.get('manual') || '');
            if (!path || path === current || seen.has(path) || !known.has(path))
                continue;
            seen.add(path);
            found.push(known.get(path));
        }
        catch { /* ignore malformed upstream references */ }
        if (found.length >= 6)
            break;
    }
    if (found.length)
        return found;
    const currentPage = known.get(current);
    return pages.filter(p => p.path !== current && p.group === currentPage?.group).slice(0, 4);
}
function ManualRelated({ pages, doc, current, onNavigate }) {
    const related = (0, react_1.useMemo)(() => linkedChapters(doc, pages, current), [pages, doc, current]);
    if (!related.length)
        return null;
    return (0, jsx_runtime_1.jsxs)("section", { className: "manual-related", "aria-label": "Related reading", children: [(0, jsx_runtime_1.jsxs)("header", { children: [(0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "route" }), (0, jsx_runtime_1.jsx)("span", { children: "CONNECTED READING" })] }), (0, jsx_runtime_1.jsx)("div", { className: "manual-related__items", children: related.map(page => (0, jsx_runtime_1.jsxs)("button", { type: "button", title: `Read ${page.title} · ${(0, manual_api_1.readerHref)(page.path)}`, onClick: () => onNavigate(page.path), children: [(0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: (0, manual_semantics_1.manualPageIcon)(page) }), (0, jsx_runtime_1.jsx)("span", { children: page.title }), (0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "chevron" })] }, page.path)) }), (0, jsx_runtime_1.jsxs)("a", { href: "reader.html?manual=mark%2Findex.html", children: [(0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "library" }), "Browse complete manual", (0, jsx_runtime_1.jsx)(NytrixIcon_1.NytrixIcon, { name: "external" })] })] });
}

},
"src/features/manual/manual-shelf.ts":function(module,exports,require){
"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.normalizeShelf = normalizeShelf;
exports.readManualShelf = readManualShelf;
exports.writeManualShelf = writeManualShelf;
exports.toggleSaved = toggleSaved;
exports.visitManual = visitManual;
exports.updateManualProgress = updateManualProgress;
const manual_api_1 = require("./manual-api");
const STORAGE_KEY = 'monad:manual:shelf:v1';
const EMPTY = { version: 1, saved: [], recent: [] };
const RECENT_LIMIT = 24;
function normalizeShelf(raw) {
    if (!raw || typeof raw !== 'object')
        return { ...EMPTY, saved: [], recent: [] };
    const item = raw;
    const saved = Array.isArray(item.saved) ? item.saved.filter((value) => typeof value === 'string' && (0, manual_api_1.normalizeManualPath)(value) === value).slice(0, 100) : [];
    const recent = Array.isArray(item.recent) ? item.recent.filter((value) => {
        if (!value || typeof value !== 'object')
            return false;
        const visit = value;
        return typeof visit.path === 'string' && (0, manual_api_1.normalizeManualPath)(visit.path) === visit.path;
    }).slice(0, RECENT_LIMIT).map(v => ({ path: v.path, date: Number.isFinite(v.date) ? v.date : 0,
        progress: Number.isFinite(v.progress) ? Math.max(0, Math.min(100, v.progress)) : 0 })) : [];
    return { version: 1, saved: Array.from(new Set(saved)), recent };
}
function readManualShelf() {
    try {
        return normalizeShelf(JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null'));
    }
    catch {
        return normalizeShelf(null);
    }
}
function writeManualShelf(shelf) {
    try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(shelf));
    }
    catch { /* Optional local storage. */ }
}
function toggleSaved(shelf, path) {
    if (!(0, manual_api_1.normalizeManualPath)(path))
        return shelf;
    const exists = shelf.saved.includes(path);
    return { ...shelf, saved: exists ? shelf.saved.filter(v => v !== path) : [path, ...shelf.saved] };
}
function visitManual(shelf, path, date = Date.now()) {
    if (!(0, manual_api_1.normalizeManualPath)(path))
        return shelf;
    const previous = shelf.recent.find(v => v.path === path);
    const visit = { path, date, progress: previous?.progress ?? 0 };
    return { ...shelf, recent: [visit, ...shelf.recent.filter(v => v.path !== path)].slice(0, RECENT_LIMIT) };
}
function updateManualProgress(shelf, path, progress) {
    if (!(0, manual_api_1.normalizeManualPath)(path) || !Number.isFinite(progress))
        return shelf;
    const rounded = Math.max(0, Math.min(100, Math.round(progress)));
    const current = shelf.recent.find(v => v.path === path);
    if (!current || current.progress === rounded)
        return shelf;
    return { ...shelf, recent: shelf.recent.map(v => v.path === path ? { ...v, progress: rounded } : v) };
}

}
};
const cache={};
function load(id){ if(cache[id])return cache[id].exports;
 const module={exports:{}};cache[id]=module;
 const original=modules[id];if(!original)throw Error('Unknown module '+id);
 original(module,module.exports,(specifier)=>{
  if(specifier.endsWith('.css'))return {};
  const runtime=window.MonadReactRuntime;
  if(specifier==='react')return runtime.React;
  if(specifier==='react-dom/client')return runtime.ReactDOM;
  if(specifier==='react/jsx-runtime')return runtime.jsxRuntime;
  const parts=id.split('/');parts.pop();
  for(const segment of specifier.split('/')){
   if(segment==='..')parts.pop();else if(segment!=='.')parts.push(segment);
  }
  for(const ext of ['.tsx','.ts','.js']){
   const name=parts.join('/')+ext;
   if(modules[name])return load(name);
  }
  throw Error('Cannot load '+specifier+' in '+id);
 });return module.exports;
}
function init(){
 const host=document.getElementById('manual-react-root');
 if(!host||host.dataset.reactMounted==='true')return;
 const runtime=window.MonadReactRuntime;
 if(!runtime){console.warn('Monad React runtime not yet ready.');return;}
 host.dataset.reactMounted='true';
 runtime.ReactDOM.createRoot(host).render(runtime.React.createElement(load('src/features/manual/ManualApp.tsx').ManualApp));
}
if(document.readyState==='complete')init();else window.addEventListener('load',init,{once:true});
