/* eslint-disable */
// monaco-vim imports "monaco-editor/esm/vs/editor/editor.api". We load Monaco
// from the CDN (AMD) instead of bundling it, so this alias forwards property
// access to the global `monaco` that the loader defines. monaco-vim is only
// imported after the editor has mounted, so the global always exists by then.
module.exports = new Proxy(
  {},
  {
    get(_target, key) {
      return globalThis.monaco ? globalThis.monaco[key] : undefined;
    },
  },
);
