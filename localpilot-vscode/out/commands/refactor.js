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
exports.refactorCommand = refactorCommand;
const vscode = __importStar(require("vscode"));
const chatPanel_1 = require("../panels/chatPanel");
async function refactorCommand(context) {
    const editor = vscode.window.activeTextEditor;
    if (!editor) {
        vscode.window.showErrorMessage('LocalPilot: No active editor.');
        return;
    }
    if (editor.selection.isEmpty) {
        vscode.window.showWarningMessage('LocalPilot: Please select code to refactor.');
        return;
    }
    const selectedCode = editor.document.getText(editor.selection);
    if (!selectedCode.trim()) {
        vscode.window.showWarningMessage('LocalPilot: Selection is empty.');
        return;
    }
    const instruction = await vscode.window.showInputBox({
        prompt: 'Describe the refactoring you want to apply',
        placeHolder: 'e.g. "Add type hints", "Extract to separate functions", "Use dataclasses"',
        validateInput: (val) => val.trim() ? null : 'Please enter a refactoring instruction.',
    });
    if (!instruction) {
        return;
    }
    const filePath = editor.document.uri.fsPath;
    const language = editor.document.languageId;
    const workspacePath = vscode.workspace.getWorkspaceFolder(editor.document.uri)?.uri.fsPath ?? '';
    const panel = chatPanel_1.ChatPanel.show(context);
    await new Promise(r => setTimeout(r, 300));
    await panel.runAction('refactor', selectedCode, instruction, filePath, workspacePath, language);
}
//# sourceMappingURL=refactor.js.map