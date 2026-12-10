"use strict";
// Before linkedom and Mermaid load into V8 (engine.render_mermaid): what bare V8 lacks that a browser has and the
// bundles touch at load. On Mermaid 13, which needs no DOM, this file goes with linkedom and the DOM half of
// mermaid-render.js. Base64 and text encoding first.
(() => {
  const A = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  globalThis.btoa ??= (s) => {
    let out = "";
    for (let i = 0; i < s.length; i += 3) {
      const [a, b, c] = [s.charCodeAt(i), s.charCodeAt(i + 1), s.charCodeAt(i + 2)];
      const n = (a << 16) | ((b || 0) << 8) | (c || 0);
      out += A[(n >> 18) & 63] + A[(n >> 12) & 63] + (i + 1 < s.length ? A[(n >> 6) & 63] : "=") + (i + 2 < s.length ? A[n & 63] : "=");
    }
    return out;
  };
  globalThis.atob ??= (s) => {
    s = String(s).replace(/[^A-Za-z0-9+/]/g, "");
    let out = "";
    for (let i = 0; i < s.length; i += 4) {
      const n = (A.indexOf(s[i]) << 18) | (A.indexOf(s[i + 1]) << 12) | ((A.indexOf(s[i + 2]) & 63) << 6) | (A.indexOf(s[i + 3]) & 63);
      out += String.fromCharCode((n >> 16) & 255);
      if (s[i + 2] !== undefined && s[i + 2] !== "=") out += String.fromCharCode((n >> 8) & 255);
      if (s[i + 3] !== undefined && s[i + 3] !== "=") out += String.fromCharCode(n & 255);
    }
    return out;
  };
  globalThis.TextEncoder ??= class {
    encode(s) {
      const b = unescape(encodeURIComponent(s));
      return Uint8Array.from(b, (c) => c.charCodeAt(0));
    }
  };
  globalThis.TextDecoder ??= class {
    decode(a) {
      return decodeURIComponent(escape(String.fromCharCode(...(a || []))));
    }
  };
})();
// URL, as far as Mermaid's link sanitizer (@braintree/sanitize-url) reads one: an address's scheme and host, which it
// writes back lower-cased. tabard keeps no link of a drawing's anyway (drawing.still).
globalThis.URL ??= class URL {
  constructor(address) {
    const found = /^([a-z][a-z0-9+.-]*:)(\/\/([^/?#]*))?(.*)$/is.exec(String(address));
    if (!found) throw new TypeError(`Invalid URL: ${address}`);
    this.protocol = found[1];
    this.slashes = found[2] !== undefined;
    this.hostname = found[3] ?? "";
    this.rest = found[4];
  }
  static canParse(address) {
    try {
      return Boolean(new URL(address));
    } catch {
      return false;
    }
  }
  get href() {
    return `${this.protocol}${this.slashes ? `//${this.hostname}` : ""}${this.rest}`;
  }
  toString() {
    return this.href;
  }
};
// CSSStyleSheet: Mermaid builds its class styles with insertRule and reads them back as cssText.
(() => {
  class Declarations {
    constructor(body = "") {
      this._p = new Map();
      for (const part of body.split(";")) {
        const at = part.indexOf(":");
        if (at > 0) this._p.set(part.slice(0, at).trim(), part.slice(at + 1).trim());
      }
    }
    setProperty(name, value, priority) {
      this._p.set(name, priority ? `${value} !${priority}` : String(value));
    }
    getPropertyValue(name) {
      return this._p.get(name) ?? "";
    }
    removeProperty(name) {
      this._p.delete(name);
    }
    get length() {
      return this._p.size;
    }
    get cssText() {
      return [...this._p].map(([k, v]) => `${k}: ${v};`).join(" ");
    }
  }
  class Rule {
    constructor(text) {
      const open = text.indexOf("{");
      this.selectorText = text.slice(0, open).trim();
      this.style = new Declarations(text.slice(open + 1, text.lastIndexOf("}")));
    }
    get cssText() {
      return `${this.selectorText} { ${this.style.cssText} }`;
    }
  }
  globalThis.CSSStyleSheet ??= class {
    constructor() {
      this.cssRules = [];
    }
    insertRule(text, index = 0) {
      this.cssRules.splice(index, 0, new Rule(text));
      return index;
    }
    deleteRule(index) {
      this.cssRules.splice(index, 1);
    }
  };
})();
