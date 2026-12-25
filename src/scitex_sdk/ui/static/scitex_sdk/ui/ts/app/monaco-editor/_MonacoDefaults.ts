/**
 * Monaco Editor Defaults — scitex-ui
 * Single source of truth for editor options across all SciTeX modules.
 */

/**
 * Off unless an app asks: suggestions of words from the text, clickable
 * addresses, and boxes around characters that look like others (they would
 * mark ordinary Japanese text).
 */
export const MONACO_QUIET_OPTIONS = {
  wordBasedSuggestions: "off" as const,
  links: false,
  unicodeHighlight: {
    ambiguousCharacters: false,
    invisibleCharacters: false,
    nonBasicASCII: false,
  },
} as const;

export const MONACO_EDITOR_DEFAULTS = {
  ...MONACO_QUIET_OPTIONS,
  automaticLayout: true,
  fontSize: 14,
  fontFamily: "'JetBrains Mono', 'Monaco', 'Menlo', monospace",
  minimap: { enabled: true },
  lineNumbers: "on" as const,
  renderWhitespace: "selection" as const,
  scrollBeyondLastLine: false,
  wordWrap: "on" as const,
  tabSize: 4,
  insertSpaces: true,
  glyphMargin: true,
  folding: true,
  suggest: {
    showKeywords: true,
    showSnippets: true,
  },
  quickSuggestions: true,
  parameterHints: { enabled: true },
  formatOnPaste: true,
  formatOnType: true,
} as const;
