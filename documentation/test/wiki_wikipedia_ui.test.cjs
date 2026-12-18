/* Browser-independent DOM contract tests: encyclopedia data stays text. */
const assert = require('node:assert/strict');
const path = require('node:path');

class SafeNode {
  constructor(name) {
    this.name = name;
    this.children = [];
    this.classes = '';
    this.events = new Map();
    this._text = '';
    this.href = '';
  }
  set className(value) {this.classes = value;}
  set textContent(value) {this._text = String(value);this.children = [];}
  get textContent() {return this._text + this.children.map(item => item.textContent).join('');}
  set innerHTML(_) {throw new Error('Imported wiki content must never use innerHTML');}
  append(...children) {this.children.push(...children);}
  addEventListener(name, callback) {this.events.set(name, callback);}
  click() {this.events.get('click')?.();}
  findNodes(name) {
    return (this.name === name ? [this] : []).concat(this.children.flatMap(node => node.findNodes?.(name) || []));
  }
}
global.window = {};
global.document = {createElement: name => new SafeNode(name)};
require(path.resolve(__dirname, '../wiki-core.js'));
const wiki = window.MonadWikiCore;

assert.equal(wiki.cleanQuery('  λ   calculus\n'), 'λ calculus');
assert.equal(wiki.cleanQuery('x'.repeat(1000)).length, 180);
assert.equal(wiki.cleanQuery('  '), '');
let opened = '';
const results = wiki.makeResults([{title: '∀', summary: '<img src=x onerror=alert(1)>'}], title => {opened = title;});
assert.match(results.textContent, /<img src=x onerror=alert\(1\)>/);
assert.equal(results.findNodes('img').length, 0);
results.findNodes('button')[0].click();
assert.equal(opened, '∀');

const outline = [];
const article = wiki.buildArticle({
  title: 'λ calculus <script>alert(1)</script>', requested_title: 'λ calculus', redirected: false,
  language: 'en', snapshot: 'test', body: 'The λ calculus.\nSyntax\n<script>malicious()</script>\n',
  summary: 'Type theory <script>content</script>',
  sections: [{title: 'Syntax', level: 2, offset: 16}],
  related: [{title: 'Dependent type', label: 'Dependent type'}],
  source_url: 'https://en.wikipedia.org/wiki/Lambda_calculus',
  history_url: 'https://en.wikipedia.org/wiki/Lambda_calculus?action=history',
  license_url: 'https://creativecommons.org/licenses/by-sa/4.0/',
  revision: '22', timestamp: '2026-11-04', truncated: false,
}, {open: title => {opened = title;}, onOutline: items => outline.push(...items)});
assert.match(article.textContent, /<script>malicious\(\)<\/script>/);
assert.equal(article.findNodes('script').length, 0);
assert.equal(article.findNodes('a').length, 3);
assert.equal(article.findNodes('h1').length, 1);
assert.equal(outline[0].title, 'Syntax');
article.findNodes('button')[0].click();
assert.equal(opened, 'Dependent type');

const unsafe = wiki.buildArticle({
  title: 'test',language: 'en',body: 'x',summary: '',sections: [],related: [],
  source_url: 'javascript:alert(1)', history_url: 'http://evil.example/',license_url: 'data:text/html,attack',
});
assert.equal(unsafe.findNodes('a').length, 0);
console.log('wiki-core: text-only DOM and URL allowlist tests passed');
