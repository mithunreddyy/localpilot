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
exports.apiClient = void 0;
exports.streamPost = streamPost;
const configService_1 = require("./configService");
const http = __importStar(require("http"));
// ── SSE streaming helper ────────────────────────────────────────────────────
/**
 * Stream tokens from an SSE endpoint.
 * Uses Node.js http module (no fetch/EventSource in VS Code extension host).
 *
 * @param endpoint  Path like "/v1/complete"
 * @param body      JSON request body
 * @param onToken   Called for each token received
 * @param token     CancellationToken to abort the stream
 */
async function streamPost(endpoint, body, onToken, cancellationToken, abortSignal) {
    return new Promise((resolve, reject) => {
        const serverUrl = new URL(configService_1.configService.serverUrl);
        const postData = JSON.stringify(body);
        const options = {
            hostname: serverUrl.hostname,
            port: parseInt(serverUrl.port || '8765', 10),
            path: endpoint,
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Accept': 'text/event-stream',
                'Content-Length': Buffer.byteLength(postData),
                'Cache-Control': 'no-cache',
                'Connection': 'close',
            },
        };
        const req = http.request(options, (res) => {
            let buffer = '';
            res.on('data', (chunk) => {
                buffer += chunk.toString('utf-8');
                const lines = buffer.split('\n');
                buffer = lines.pop() ?? '';
                for (const line of lines) {
                    const trimmed = line.trim();
                    if (!trimmed.startsWith('data:')) {
                        continue;
                    }
                    const jsonStr = trimmed.slice(5).trim();
                    if (!jsonStr || jsonStr === '[DONE]') {
                        continue;
                    }
                    try {
                        const parsed = JSON.parse(jsonStr);
                        if (parsed.done) {
                            req.destroy();
                            resolve();
                            return;
                        }
                        if (parsed.token !== undefined && parsed.token !== '') {
                            onToken(parsed.token);
                        }
                        if (parsed.error) {
                            reject(new Error(parsed.error));
                            return;
                        }
                    }
                    catch {
                        // Ignore malformed SSE chunks
                    }
                }
            });
            res.on('end', () => resolve());
            res.on('error', (err) => reject(err));
        });
        req.on('error', (err) => {
            if (err.code === 'ECONNRESET') {
                resolve(); // normal on abort
            }
            else {
                reject(err);
            }
        });
        if (cancellationToken) {
            cancellationToken.onCancellationRequested(() => { req.destroy(); resolve(); });
        }
        if (abortSignal) {
            if (abortSignal.aborted) {
                req.destroy();
                resolve();
                return;
            }
            abortSignal.addEventListener('abort', () => { req.destroy(); resolve(); }, { once: true });
        }
        req.write(postData);
        req.end();
    });
}
// ── REST helpers ─────────────────────────────────────────────────────────────
async function jsonPost(endpoint, body) {
    const url = `${configService_1.configService.serverUrl}${endpoint}`;
    const resp = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
    });
    if (!resp.ok) {
        throw new Error(`LocalPilot API error ${resp.status}: ${await resp.text()}`);
    }
    return resp.json();
}
async function jsonGet(endpoint) {
    const url = `${configService_1.configService.serverUrl}${endpoint}`;
    const resp = await fetch(url);
    if (!resp.ok) {
        throw new Error(`LocalPilot API error ${resp.status}: ${await resp.text()}`);
    }
    return resp.json();
}
// ── Public API ────────────────────────────────────────────────────────────────
exports.apiClient = {
    /** Check server health. Returns null if server is unreachable. */
    async health() {
        try {
            return await jsonGet('/v1/health');
        }
        catch {
            return null;
        }
    },
    /** Start an async workspace index job. Returns the job ID. */
    async startIndex(request) {
        return jsonPost('/v1/index', request);
    },
    /** Incrementally re-index a single file. */
    async indexFile(filePath, workspacePath) {
        await jsonPost('/v1/index/file', {
            file_path: filePath,
            workspace_path: workspacePath,
        });
    },
    /** Stream a code completion. Calls onToken for each token. */
    streamComplete(request, onToken, cancellationToken) {
        return streamPost('/v1/complete', request, onToken, cancellationToken);
    },
    /** Stream an explanation. Calls onToken for each token. */
    streamExplain(request, onToken, cancellationToken) {
        return streamPost('/v1/explain', request, onToken, cancellationToken);
    },
    /** Stream test generation. Calls onToken for each token. */
    streamGenerateTests(request, onToken, cancellationToken) {
        return streamPost('/v1/generate-tests', request, onToken, cancellationToken);
    },
    streamRefactor(request, onToken) {
        return streamPost('/v1/refactor', request, onToken);
    },
    streamFix(request, onToken) {
        return streamPost('/v1/fix', request, onToken);
    },
    streamDocstring(request, onToken) {
        return streamPost('/v1/docstring', request, onToken);
    },
    streamReview(request, onToken) {
        return streamPost('/v1/review', request, onToken);
    },
    streamCommitMessage(request, onToken) {
        return streamPost('/v1/commit-message', request, onToken);
    },
    streamAddTypes(request, onToken) {
        return streamPost('/v1/add-types', request, onToken);
    },
    streamFindIssues(request, onToken) {
        return streamPost('/v1/find-issues', request, onToken);
    },
};
//# sourceMappingURL=apiClient.js.map