"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || (function () {
    var ownKeys = function(o) {
        ownKeys = Object.getOwnPropertyNames || function (o) {
            var ar = [];
            for (var k in o) if (Object.prototype.hasOwnProperty.call(o, k)) ar[ar.length] = k;
            return ar;
        };
        return ownKeys(o);
    };
    return function (mod) {
        if (mod && mod.__esModule) return mod;
        var result = {};
        if (mod != null) for (var k = ownKeys(mod), i = 0; i < k.length; i++) if (k[i] !== "default") __createBinding(result, mod, k[i]);
        __setModuleDefault(result, mod);
        return result;
    };
})();
Object.defineProperty(exports, "__esModule", { value: true });
exports.activate = activate;
exports.deactivate = deactivate;
/**
 * LocalPilot VS Code Extension — Entry Point
 *
 * Industry-grade features:
 *   1. InlineCompletionItemProvider  — ghost text with LRU cache + adaptive debounce
 *   2. Code Actions (lightbulb)      — Explain / Tests / Refactor in right-click menu
 *   3. Animated status bar           — shows live state: ready / thinking / error / offline
 *   4. Commands                      — explain, generateTests, refactor, reindex, openChat
 *   5. File save watcher             — incremental re-index on save
 *   6. Periodic health polling       — detects server going offline/online
 *   7. Config change watcher         — hot-reloads settings without restart
 */
const vscode = __importStar(require("vscode"));
const path = __importStar(require("path"));
const inlineCompletion_1 = require("./providers/inlineCompletion");
const chatPanel_1 = require("./panels/chatPanel");
const explain_1 = require("./commands/explain");
const generateTests_1 = require("./commands/generateTests");
const refactor_1 = require("./commands/refactor");
const fixBug_1 = require("./commands/fixBug");
const docstring_1 = require("./commands/docstring");
const review_1 = require("./commands/review");
const commitMessage_1 = require("./commands/commitMessage");
const addTypes_1 = require("./commands/addTypes");
const findIssues_1 = require("./commands/findIssues");
const apiClient_1 = require("./services/apiClient");
const configService_1 = require("./services/configService");
class StatusManager {
    _item;
    _healthTimer;
    _thinkingTimer;
    _dots = 0;
    _model = 'LocalPilot';
    constructor(item) {
        this._item = item;
    }
    set(state, detail) {
        this._stopThinking();
        switch (state) {
            case 'ready':
                this._item.text = `$(sparkle) ${this._model}`;
                this._item.tooltip = `LocalPilot ✓ — ${detail ?? 'Ready'}\nClick to open AI Chat`;
                this._item.backgroundColor = undefined;
                this._item.color = undefined;
                break;
            case 'thinking':
                this._startThinking();
                this._item.backgroundColor = undefined;
                this._item.color = new vscode.ThemeColor('statusBarItem.prominentForeground');
                break;
            case 'indexing':
                this._item.text = '$(sync~spin) LocalPilot: Indexing…';
                this._item.tooltip = 'LocalPilot is indexing your workspace';
                this._item.backgroundColor = undefined;
                break;
            case 'error':
                this._item.text = '$(warning) LocalPilot';
                this._item.tooltip = `LocalPilot: ${detail ?? 'Ollama not reachable'}`;
                this._item.backgroundColor = new vscode.ThemeColor('statusBarItem.warningBackground');
                break;
            case 'offline':
                this._item.text = '$(circle-slash) LocalPilot (offline)';
                this._item.tooltip = `Server not running. In localpilot-server/: make start`;
                this._item.backgroundColor = new vscode.ThemeColor('statusBarItem.errorBackground');
                break;
        }
    }
    setModel(name) {
        this._model = name;
    }
    startHealthPolling() {
        // Poll every 30 seconds to detect server going offline/online
        this._healthTimer = setInterval(() => this._poll(), 30_000);
    }
    async _poll() {
        const health = await apiClient_1.apiClient.health();
        if (!health) {
            this.set('offline');
        }
        else if (health.status === 'ok') {
            this.setModel(health.ollama_complete_model ?? 'LocalPilot');
            this.set('ready', `${health.ollama_complete_model} · ${health.index_stats?.qdrant_vectors ?? 0} vectors`);
        }
        else {
            this.set('error', 'Ollama not reachable');
        }
    }
    _startThinking() {
        const frames = ['$(loading~spin) LocalPilot', '$(loading~spin) LocalPilot ·', '$(loading~spin) LocalPilot ··', '$(loading~spin) LocalPilot ···'];
        this._dots = 0;
        this._item.text = frames[0];
        this._item.tooltip = 'LocalPilot is generating…';
        this._thinkingTimer = setInterval(() => {
            this._dots = (this._dots + 1) % frames.length;
            this._item.text = frames[this._dots];
        }, 400);
    }
    _stopThinking() {
        if (this._thinkingTimer) {
            clearInterval(this._thinkingTimer);
            this._thinkingTimer = undefined;
        }
    }
    dispose() {
        this._stopThinking();
        if (this._healthTimer) {
            clearInterval(this._healthTimer);
        }
        this._item.dispose();
    }
}
// ── Code Actions Provider (lightbulb menu) ────────────────────────────────────
class LocalPilotCodeActionsProvider {
    static PROVIDED_CODE_ACTION_KINDS = [vscode.CodeActionKind.RefactorRewrite];
    _context;
    constructor(context) {
        this._context = context;
    }
    provideCodeActions(document, range) {
        if (range.isEmpty) {
            return [];
        }
        const make = (label, cmd, kind = vscode.CodeActionKind.Empty) => {
            const a = new vscode.CodeAction(label, kind);
            a.command = { command: cmd, title: label };
            return a;
        };
        return [
            make('✦ Explain', 'localpilot.explain'),
            make('✦ Generate Tests', 'localpilot.generateTests'),
            make('✦ Refactor…', 'localpilot.refactor', vscode.CodeActionKind.RefactorRewrite),
            make('✦ Fix Bug', 'localpilot.fix'),
            make('✦ Add Types', 'localpilot.addTypes'),
            make('✦ Docstring', 'localpilot.docstring'),
            make('✦ Find Issues', 'localpilot.findIssues'),
            make('✦ Code Review', 'localpilot.review'),
        ];
    }
}
// ── Extension activation ──────────────────────────────────────────────────────
async function activate(context) {
    console.log('[LocalPilot] Activating…');
    // ── Status bar ────────────────────────────────────────────────────────────
    const statusItem = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 100);
    statusItem.text = '$(sparkle) LocalPilot';
    statusItem.tooltip = 'LocalPilot — Local AI Code Assistant';
    statusItem.command = 'localpilot.openChat';
    if (configService_1.configService.showStatusBar) {
        statusItem.show();
    }
    context.subscriptions.push(statusItem);
    const status = new StatusManager(statusItem);
    context.subscriptions.push({ dispose: () => status.dispose() });
    // ── Inline completion provider ────────────────────────────────────────────
    const completionProvider = new inlineCompletion_1.InlineCompletionProvider(status);
    context.subscriptions.push(vscode.languages.registerInlineCompletionItemProvider({ pattern: '**' }, completionProvider));
    // ── Code Actions (lightbulb) ──────────────────────────────────────────────
    context.subscriptions.push(vscode.languages.registerCodeActionsProvider({ pattern: '**' }, new LocalPilotCodeActionsProvider(context), { providedCodeActionKinds: LocalPilotCodeActionsProvider.PROVIDED_CODE_ACTION_KINDS }));
    // ── Commands ──────────────────────────────────────────────────────────────
    context.subscriptions.push(vscode.commands.registerCommand('localpilot.explain', () => (0, explain_1.explainCommand)(context)), vscode.commands.registerCommand('localpilot.generateTests', () => (0, generateTests_1.generateTestsCommand)(context)), vscode.commands.registerCommand('localpilot.refactor', () => (0, refactor_1.refactorCommand)(context)), vscode.commands.registerCommand('localpilot.openChat', () => chatPanel_1.ChatPanel.show(context)), vscode.commands.registerCommand('localpilot.fix', () => (0, fixBug_1.fixBugCommand)(context)), vscode.commands.registerCommand('localpilot.docstring', () => (0, docstring_1.docstringCommand)(context)), vscode.commands.registerCommand('localpilot.review', () => (0, review_1.reviewCommand)(context)), vscode.commands.registerCommand('localpilot.commitMessage', () => (0, commitMessage_1.commitMessageCommand)(context)), vscode.commands.registerCommand('localpilot.addTypes', () => (0, addTypes_1.addTypesCommand)(context)), vscode.commands.registerCommand('localpilot.findIssues', () => (0, findIssues_1.findIssuesCommand)(context)), vscode.commands.registerCommand('localpilot.reindex', async () => {
        const folder = vscode.workspace.workspaceFolders?.[0];
        if (!folder) {
            vscode.window.showErrorMessage('LocalPilot: No workspace folder open.');
            return;
        }
        status.set('indexing');
        vscode.window.showInformationMessage(`LocalPilot: Indexing ${path.basename(folder.uri.fsPath)}…`);
        try {
            const result = await apiClient_1.apiClient.startIndex({ workspace_path: folder.uri.fsPath, force: false });
            vscode.window.showInformationMessage(`LocalPilot: Indexing started (${result.job_id.slice(0, 8)}…)`);
        }
        catch {
            vscode.window.showErrorMessage('LocalPilot: Could not start indexing. Is the server running?');
        }
        finally {
            status.set('ready');
        }
    }), vscode.commands.registerCommand('localpilot.toggle', () => {
        const cfg = vscode.workspace.getConfiguration('localpilot');
        const current = cfg.get('enabled', true);
        cfg.update('enabled', !current, vscode.ConfigurationTarget.Global);
        vscode.window.showInformationMessage(`LocalPilot completions ${!current ? 'enabled' : 'disabled'}.`);
    }));
    // ── File save → incremental re-index ─────────────────────────────────────
    context.subscriptions.push(vscode.workspace.onDidSaveTextDocument(async (doc) => {
        if (!configService_1.configService.enabled) {
            return;
        }
        const folder = vscode.workspace.getWorkspaceFolder(doc.uri);
        if (!folder) {
            return;
        }
        try {
            await apiClient_1.apiClient.indexFile(doc.uri.fsPath, folder.uri.fsPath);
        }
        catch { /* silent */ }
    }));
    // ── Config changes ────────────────────────────────────────────────────────
    context.subscriptions.push(vscode.workspace.onDidChangeConfiguration((e) => {
        if (e.affectsConfiguration('localpilot.showStatusBar')) {
            configService_1.configService.showStatusBar ? statusItem.show() : statusItem.hide();
        }
    }));
    // ── Initial health check + periodic polling ───────────────────────────────
    _initialHealthCheck(status);
    status.startHealthPolling();
    console.log('[LocalPilot] Activated.');
}
function deactivate() {
    console.log('[LocalPilot] Deactivated.');
}
// ── Helpers ───────────────────────────────────────────────────────────────────
async function _initialHealthCheck(status) {
    const health = await apiClient_1.apiClient.health();
    if (!health) {
        status.set('offline');
        vscode.window.showWarningMessage('LocalPilot server is offline. Run `make start` in localpilot-server/.', 'Got it');
    }
    else if (health.status === 'ok') {
        status.setModel(health.ollama_complete_model ?? 'LocalPilot');
        status.set('ready', `${health.ollama_complete_model} · ${health.index_stats?.qdrant_vectors ?? 0} vectors indexed`);
    }
    else {
        status.set('error', 'Ollama not reachable — run `ollama serve`');
        vscode.window.showWarningMessage('LocalPilot: Ollama is not running. Start it with `ollama serve`.');
    }
}
//# sourceMappingURL=extension.js.map