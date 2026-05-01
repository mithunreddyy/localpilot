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
exports.reviewCommand = reviewCommand;
const vscode = __importStar(require("vscode"));
const chatPanel_1 = require("../panels/chatPanel");
async function reviewCommand(context) {
    const editor = vscode.window.activeTextEditor;
    if (!editor) {
        vscode.window.showErrorMessage('LocalPilot: No active editor.');
        return;
    }
    const code = editor.selection.isEmpty ? editor.document.getText() : editor.document.getText(editor.selection);
    if (!code.trim()) {
        return;
    }
    const focus = await vscode.window.showQuickPick(['General', 'Security', 'Performance', 'Style & Readability', 'Correctness'], { placeHolder: 'Review focus', title: 'LocalPilot: Code Review' }) ?? 'General';
    const panel = chatPanel_1.ChatPanel.show(context);
    await new Promise(r => setTimeout(r, 300));
    await panel.runAction('review', code, focus === 'General' ? '' : focus, editor.document.uri.fsPath, vscode.workspace.getWorkspaceFolder(editor.document.uri)?.uri.fsPath ?? '', editor.document.languageId);
}
//# sourceMappingURL=review.js.map