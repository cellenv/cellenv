// Minimal local runtime for the *.dc.html console mockups, so they open in a
// plain browser (python3 -m http.server). Supports only what the mockups use:
// <helmet>, <x-dc>, <sc-for list as>, <sc-if value>, {{expr}} in text and
// attributes, on*="{{fn}}" handlers, and a DCLogic class with state/setState.
(function () {
  class DCLogic {
    constructor() { this.state = {}; }
    setState(patch) { this.state = Object.assign({}, this.state, patch); render(); }
  }
  window.DCLogic = DCLogic;

  let root, template, logic;

  function get(scope, path) {
    path = path.trim();
    if (path === 'true') return true;
    if (path === 'false') return false;
    return path.split('.').reduce((o, k) => (o == null ? undefined : o[k]), scope);
  }
  const ONLY = /^\{\{([^}]+)\}\}$/;
  const ANY = /\{\{([^}]+)\}\}/g;
  const subst = (s, scope) => s.replace(ANY, (_, p) => { const v = get(scope, p); return v == null ? '' : String(v); });

  function expand(node, scope) {
    if (node.nodeType === 3) { node.textContent = subst(node.textContent, scope); return [node]; }
    if (node.nodeType !== 1) return [node];
    const tag = node.tagName.toLowerCase() === 'template' && node.dataset.sc ? 'sc-' + node.dataset.sc : node.tagName.toLowerCase();
    const body = tag.startsWith('sc-') ? node.content.childNodes : null;
    if (tag === 'sc-for') {
      const m = (node.getAttribute('list') || '').match(ONLY);
      const list = (m && get(scope, m[1])) || [];
      const as = node.getAttribute('as') || 'item';
      const out = [];
      list.forEach((item, i) => {
        const s = Object.assign(Object.create(scope), { [as]: item, $index: i });
        body.forEach(c => out.push(...expand(c.cloneNode(true), s)));
      });
      return out;
    }
    if (tag === 'sc-if') {
      const m = (node.getAttribute('value') || '').match(ONLY);
      if (!(m && get(scope, m[1]))) return [];
      const out = [];
      body.forEach(c => out.push(...expand(c.cloneNode(true), scope)));
      return out;
    }
    for (const a of Array.from(node.attributes)) {
      const m = a.value.match(ONLY);
      if (/^on/i.test(a.name) && m) {
        const fn = get(scope, m[1]);
        node.removeAttribute(a.name);
        if (typeof fn === 'function') node.addEventListener(a.name.slice(2).toLowerCase(), fn);
      } else if (a.value.includes('{{')) {
        node.setAttribute(a.name, subst(a.value, scope));
      }
    }
    const kids = Array.from(node.childNodes);
    kids.forEach(c => { const r = expand(c, scope); c.replaceWith(...r); });
    return [node];
  }

  function render() {
    const scope = logic && logic.renderVals ? logic.renderVals() : {};
    const frag = template.content.cloneNode(true);
    Array.from(frag.childNodes).forEach(c => { const r = expand(c, scope); c.replaceWith(...r); });
    root.replaceChildren(frag);
  }

  document.addEventListener('DOMContentLoaded', async () => {
    root = document.querySelector('x-dc');
    if (!root) return;
    const helmet = root.querySelector('helmet');
    if (helmet) { Array.from(helmet.childNodes).forEach(n => document.head.appendChild(n)); helmet.remove(); }
    const script = document.querySelector('script[data-dc-script]');
    if (script) {
      // The mockups are trusted local design files written for this runtime.
      const Component = new Function('DCLogic', script.textContent + '\nreturn Component;')(DCLogic);
      logic = new Component();
    }
    // Re-read the raw source: the HTML parser moves <sc-for> out of <table>,
    // so turn the loops into <template> elements, which may sit anywhere.
    const src = await (await fetch(location.href)).text();
    const inner = src.slice(src.indexOf('<x-dc>') + 6, src.lastIndexOf('</x-dc>'))
      .replace(/<helmet>[\s\S]*?<\/helmet>/, '')
      .replace(/<sc-(for|if)\b/g, '<template data-sc="$1"')
      .replace(/<\/sc-(for|if)>/g, '</template>');
    template = document.createElement('template');
    template.innerHTML = inner;
    render();
  });
})();
