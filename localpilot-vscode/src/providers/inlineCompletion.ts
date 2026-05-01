/**
 * LocalPilot — InlineCompletionItemProvider
 * Adaptive debounce · LRU cache · AbortController · Status bar integration
 */
import * as vscode from 'vscode';
import * as path from 'path';
import { streamPost } from '../services/apiClient';
import { configService } from '../services/configService';

// ── LRU cache ─────────────────────────────────────────────────────────────────
const CACHE_SIZE = 20;
const CACHE_TTL_MS = 60_000; // 1 minute

interface CacheEntry { text: string; ts: number; }
const _cache = new Map<string, CacheEntry>();

function cacheGet(key: string): string | undefined {
  const entry = _cache.get(key);
  if (!entry) { return undefined; }
  if (Date.now() - entry.ts > CACHE_TTL_MS) { _cache.delete(key); return undefined; }
  return entry.text;
}

function cacheSet(key: string, text: string): void {
  if (_cache.size >= CACHE_SIZE) {
    // Evict oldest entry
    const oldest = [..._cache.entries()].sort((a, b) => a[1].ts - b[1].ts)[0];
    if (oldest) { _cache.delete(oldest[0]); }
  }
  _cache.set(key, { text, ts: Date.now() });
}

/** Last 200 chars of prefix — used as cache key (fast, avoids hashing huge strings). */
function cacheKey(prefix: string, language: string): string {
  return `${language}::${prefix.slice(-200)}`;
}

// ── Trigger guards ────────────────────────────────────────────────────────────

const _SKIP_LINE_PATTERNS = [
  /^\s*#/,              // Python comment
  /^\s*\/\//,           // JS/TS comment
  /^\s*\/\*/,           // block comment start
  /^\s*\*/,             // block comment continuation
  /^\s*(import|from)\s/, // import statements (already know what's there)
];

function shouldSkip(document: vscode.TextDocument, position: vscode.Position): boolean {
  const line = document.lineAt(position.line).text;
  const trimmed = line.trim();

  // Skip blank/comment lines
  if (!trimmed) { return true; }
  for (const pat of _SKIP_LINE_PATTERNS) {
    if (pat.test(line)) { return true; }
  }

  // Skip if cursor is inside a string literal (heuristic: odd number of quotes before cursor)
  const beforeCursor = line.slice(0, position.character);
  const singleQuotes = (beforeCursor.match(/'/g) ?? []).length;
  const doubleQuotes = (beforeCursor.match(/"/g) ?? []).length;
  if (singleQuotes % 2 !== 0 || doubleQuotes % 2 !== 0) { return true; }

  return false;
}

/** Adaptive debounce: shorter after natural pause characters. */
function debounceMs(document: vscode.TextDocument, position: vscode.Position): number {
  const base = configService.debounceMs;
  const char = position.character > 0
    ? document.lineAt(position.line).text[position.character - 1]
    : '';
  // After newline, colon, open-paren/bracket — user likely paused naturally
  if ('\n:({[,'.includes(char) || position.character === 0) {
    return Math.max(150, base - 150);
  }
  return base;
}

// ── Provider ──────────────────────────────────────────────────────────────────

export class InlineCompletionProvider implements vscode.InlineCompletionItemProvider {
  private _debounceTimer: ReturnType<typeof setTimeout> | undefined;
  private _abortController: AbortController | undefined;
  private _lastPosition: vscode.Position | undefined;
  private _status: { set(state: string): void } | undefined;

  constructor(status?: { set(state: string): void }) {
    this._status = status;
  }

  async provideInlineCompletionItems(
    document: vscode.TextDocument,
    position: vscode.Position,
    _context: vscode.InlineCompletionContext,
    token: vscode.CancellationToken
  ): Promise<vscode.InlineCompletionList | undefined> {
    if (!configService.enabled) { return undefined; }
    if (!configService.isLanguageEnabled(document.languageId)) { return undefined; }
    if (shouldSkip(document, position)) { return undefined; }

    // Require at least 10 non-whitespace chars of real code before cursor
    const prefix = document.getText(new vscode.Range(new vscode.Position(0, 0), position));
    if (prefix.replace(/\s/g, '').length < 10) { return undefined; }

    // ── Cancel any in-flight request ────────────────────────────────────────
    this._abortController?.abort();
    if (this._debounceTimer) { clearTimeout(this._debounceTimer); }
    this._lastPosition = position;

    const delay = debounceMs(document, position);

    return new Promise<vscode.InlineCompletionList | undefined>((resolve) => {
      this._debounceTimer = setTimeout(async () => {
        if (token.isCancellationRequested) { resolve(undefined); return; }

        // Check if position changed since we queued
        if (this._lastPosition !== position) { resolve(undefined); return; }

        // ── Cache check ────────────────────────────────────────────────────
        const key = cacheKey(prefix, document.languageId);
        const cached = cacheGet(key);
        if (cached) {
          resolve(this._buildCompletion(cached, position));
          return;
        }

        // ── Abort controller (for Node http abort) ─────────────────────────
        this._abortController = new AbortController();
        const abort = this._abortController;
        token.onCancellationRequested(() => abort.abort());

        this._status?.set('thinking');
        try {
          const result = await this._fetchCompletion(document, position, prefix, abort.signal);
          if (result && result.items.length > 0) {
            const text = (result.items[0].insertText as string) ?? '';
            if (text.trim()) { cacheSet(key, text); }
          }
          resolve(result);
        } catch {
          resolve(undefined);
        } finally {
          this._status?.set('ready');
        }
      }, delay);
    });
  }

  private async _fetchCompletion(
    document: vscode.TextDocument,
    position: vscode.Position,
    prefix: string,
    abortSignal: AbortSignal
  ): Promise<vscode.InlineCompletionList | undefined> {
    const workspaceFolder = vscode.workspace.getWorkspaceFolder(document.uri);
    const workspacePath = workspaceFolder?.uri.fsPath ?? path.dirname(document.uri.fsPath);

    // Suffix: rest of current line + next 15 lines (context for FIM)
    const suffixEnd = Math.min(position.line + 15, document.lineCount - 1);
    const suffix = document.getText(
      new vscode.Range(
        new vscode.Position(position.line, position.character),
        new vscode.Position(suffixEnd, document.lineAt(suffixEnd).text.length)
      )
    );

    let accumulated = '';

    await streamPost(
      '/v1/complete',
      {
        file_path: document.uri.fsPath,
        prefix,
        suffix,
        language: document.languageId,
        workspace_path: workspacePath,
        max_tokens: configService.maxCompletionTokens,
      },
      (tok: string) => { accumulated += tok; },
      undefined,      // no vscode CancellationToken here — we use abortSignal
      abortSignal
    );

    if (abortSignal.aborted) { return undefined; }

    const trimmed = accumulated.trim();
    if (!trimmed) { return undefined; }

    return this._buildCompletion(accumulated, position);
  }

  private _buildCompletion(
    text: string,
    position: vscode.Position
  ): vscode.InlineCompletionList {
    const item = new vscode.InlineCompletionItem(
      text,
      new vscode.Range(position, position)
    );
    // Pressing Tab accepts; pressing Escape dismisses
    item.command = { command: 'editor.action.inlineSuggest.commit', title: 'Accept' };
    return { items: [item] };
  }

  dispose(): void {
    if (this._debounceTimer) { clearTimeout(this._debounceTimer); }
    this._abortController?.abort();
    _cache.clear();
  }
}
