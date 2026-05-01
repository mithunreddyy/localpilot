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
exports.configService = exports.ConfigService = void 0;
/**
 * LocalPilot VS Code Extension — Configuration Service
 *
 * Typed wrapper around VS Code workspace configuration.
 * Single source of truth for all user settings.
 */
const vscode = __importStar(require("vscode"));
const CONFIG_SECTION = 'localpilot';
class ConfigService {
    get config() {
        return vscode.workspace.getConfiguration(CONFIG_SECTION);
    }
    get serverUrl() {
        return this.config.get('serverUrl', 'http://127.0.0.1:8765');
    }
    get enabled() {
        return this.config.get('enabled', true);
    }
    get debounceMs() {
        return this.config.get('debounceMs', 400);
    }
    get enabledLanguages() {
        return this.config.get('enabledLanguages', ['python']);
    }
    get maxCompletionTokens() {
        return this.config.get('maxCompletionTokens', 256);
    }
    get showStatusBar() {
        return this.config.get('showStatusBar', true);
    }
    isLanguageEnabled(languageId) {
        return this.enabledLanguages.includes(languageId);
    }
    /** Full config snapshot (for diagnostics). */
    getAll() {
        return {
            serverUrl: this.serverUrl,
            enabled: this.enabled,
            debounceMs: this.debounceMs,
            enabledLanguages: this.enabledLanguages,
            maxCompletionTokens: this.maxCompletionTokens,
            showStatusBar: this.showStatusBar,
        };
    }
}
exports.ConfigService = ConfigService;
exports.configService = new ConfigService();
//# sourceMappingURL=configService.js.map