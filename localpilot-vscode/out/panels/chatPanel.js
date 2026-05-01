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
exports.ChatPanel = void 0;
/**
 * LocalPilot — Chat WebView Panel (premium redesign)
 */
const path = __importStar(require("path"));
const vscode = __importStar(require("vscode"));
const apiClient_1 = require("../services/apiClient");
class ChatPanel {
    static _instance;
    _panel;
    _context;
    _disposables = [];
    _messages = [];
    _isStreaming = false;
    constructor(panel, context) {
        this._panel = panel;
        this._context = context;
        this._panel.webview.html = this._getHtml();
        this._panel.onDidDispose(() => this.dispose(), null, this._disposables);
        this._panel.webview.onDidReceiveMessage((msg) => this._handleWebviewMessage(msg), null, this._disposables);
    }
    static show(context) {
        const column = vscode.ViewColumn.Beside;
        if (ChatPanel._instance) {
            ChatPanel._instance._panel.reveal(column);
            return ChatPanel._instance;
        }
        const panel = vscode.window.createWebviewPanel('localpilot.chat', '✦ LocalPilot', column, {
            enableScripts: true,
            retainContextWhenHidden: true,
            localResourceRoots: [vscode.Uri.file(path.join(context.extensionPath, 'src', 'webview'))],
        });
        ChatPanel._instance = new ChatPanel(panel, context);
        return ChatPanel._instance;
    }
    async runAction(action, code, instruction, filePath, workspacePath, language) {
        if (this._isStreaming) {
            vscode.window.showWarningMessage('LocalPilot is busy. Please wait for the current response to finish.');
            return;
        }
        this._panel.reveal(vscode.ViewColumn.Beside);
        const userLabel = this._actionLabel(action, instruction);
        this._addUserMessage(userLabel);
        this._startAssistantMessage();
        this._isStreaming = true;
        try {
            const base = { code, file_path: filePath ?? '', workspace_path: workspacePath ?? '', language: language ?? 'python' };
            if (action === 'explain') {
                await apiClient_1.apiClient.streamExplain(base, (t) => this._appendToken(t));
            }
            else if (action === 'generateTests') {
                await apiClient_1.apiClient.streamGenerateTests({ ...base, test_framework: 'pytest' }, (t) => this._appendToken(t));
            }
            else if (action === 'refactor') {
                await apiClient_1.apiClient.streamRefactor({ ...base, instruction: instruction ?? 'Refactor this code.' }, (t) => this._appendToken(t));
            }
            else if (action === 'fix') {
                await apiClient_1.apiClient.streamFix({ ...base, error: instruction ?? '' }, (t) => this._appendToken(t));
            }
            else if (action === 'docstring') {
                await apiClient_1.apiClient.streamDocstring({ ...base, style: instruction ?? 'google' }, (t) => this._appendToken(t));
            }
            else if (action === 'review') {
                await apiClient_1.apiClient.streamReview({ ...base, focus: instruction ?? '' }, (t) => this._appendToken(t));
            }
            else if (action === 'commitMessage') {
                await apiClient_1.apiClient.streamCommitMessage({ diff: code, workspace_path: workspacePath ?? '' }, (t) => this._appendToken(t));
            }
            else if (action === 'addTypes') {
                await apiClient_1.apiClient.streamAddTypes(base, (t) => this._appendToken(t));
            }
            else if (action === 'findIssues') {
                await apiClient_1.apiClient.streamFindIssues(base, (t) => this._appendToken(t));
            }
        }
        catch (err) {
            const message = err instanceof Error ? err.message : String(err);
            this._appendToken(`\n\n❌ Error: ${message}`);
        }
        finally {
            this._isStreaming = false;
            this._finishAssistantMessage();
        }
    }
    _addUserMessage(content) {
        this._messages.push({ role: 'user', content });
        this._panel.webview.postMessage({ type: 'userMessage', content });
    }
    _startAssistantMessage() {
        this._messages.push({ role: 'assistant', content: '' });
        this._panel.webview.postMessage({ type: 'startAssistant' });
    }
    _appendToken(token) {
        if (this._messages.length > 0) {
            this._messages[this._messages.length - 1].content += token;
        }
        this._panel.webview.postMessage({ type: 'token', content: token });
    }
    _finishAssistantMessage() {
        this._panel.webview.postMessage({ type: 'done' });
    }
    _handleWebviewMessage(msg) {
        if (msg.type === 'clear') {
            this._messages = [];
        }
        else if (msg.type === 'copy') {
            vscode.env.clipboard.writeText(msg.content ?? '');
        }
        else if (msg.type === 'ready') {
            this._panel.webview.postMessage({ type: 'replay', messages: this._messages });
        }
    }
    _actionLabel(action, instruction) {
        const labels = {
            explain: '🔍 Explain this code',
            generateTests: '🧪 Generate pytest tests',
            refactor: `✨ Refactor: ${instruction ?? ''}`,
            fix: '🐛 Fix bug' + (instruction ? ` (error: ${instruction.slice(0, 60)})` : ''),
            docstring: `📝 Generate ${instruction ?? 'google'}-style docstring`,
            review: `👁️ Code review${instruction ? ` · focus: ${instruction}` : ''}`,
            commitMessage: '💬 Generate commit message',
            addTypes: '🔷 Add type hints',
            findIssues: '🔎 Find issues',
        };
        return labels[action] ?? action;
    }
    _getHtml() {
        return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1.0"/>
<meta http-equiv="Content-Security-Policy"
  content="default-src 'none'; style-src 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; script-src 'unsafe-inline';"/>
<title>LocalPilot</title>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet"/>
<style>
*,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
:root{
  --bg:#0e0e14;--bg2:#16161f;--bg3:#1e1e2a;--bg4:#252535;
  --border:rgba(255,255,255,0.07);--border2:rgba(255,255,255,0.13);
  --accent:#7c6af7;--accent2:#a89cf8;--accent-bg:rgba(124,106,247,0.12);--accent-glow:rgba(124,106,247,0.25);
  --teal:#2dd4bf;--amber:#fbbf24;--green:#34d399;--red:#f87171;
  --txt1:#f0eeff;--txt2:#a09dc0;--txt3:#5e5b78;
  --mono:'JetBrains Mono',monospace;--sans:'Inter',-apple-system,sans-serif;
  --r:14px;--r2:10px;--r3:6px;
}
html,body{height:100%;background:var(--bg);color:var(--txt1);font-family:var(--sans);font-size:13px;line-height:1.6;overflow:hidden;-webkit-font-smoothing:antialiased}
.app{display:flex;flex-direction:column;height:100vh}

/* Header */
.header{display:flex;align-items:center;gap:10px;padding:13px 16px;background:var(--bg2);border-bottom:1px solid var(--border);flex-shrink:0}
.logo{width:30px;height:30px;background:linear-gradient(135deg,#7c6af7,#4f46e5);border-radius:9px;display:flex;align-items:center;justify-content:center;font-size:16px;box-shadow:0 0 18px var(--accent-glow);flex-shrink:0}
.hinfo{flex:1}
.hname{font-size:13px;font-weight:600;color:var(--txt1);letter-spacing:-0.2px}
.hsub{font-size:10px;color:var(--txt3);margin-top:1px}
.pill{font-size:10px;font-weight:500;padding:3px 9px;background:var(--accent-bg);color:var(--accent2);border:1px solid rgba(124,106,247,0.25);border-radius:20px;letter-spacing:0.3px}
.btn-clr{background:none;border:1px solid var(--border2);color:var(--txt2);padding:4px 10px;border-radius:var(--r3);cursor:pointer;font-size:11px;font-family:var(--sans);transition:all .15s;white-space:nowrap}
.btn-clr:hover{background:var(--bg4);color:var(--txt1)}

/* Messages */
.messages{flex:1;overflow-y:auto;padding:18px 16px;display:flex;flex-direction:column;gap:18px;scroll-behavior:smooth}
.messages::-webkit-scrollbar{width:3px}
.messages::-webkit-scrollbar-thumb{background:var(--bg4);border-radius:2px}

/* Welcome */
.welcome{display:flex;flex-direction:column;align-items:center;text-align:center;padding:28px 16px;gap:14px}
.wglyph{width:64px;height:64px;background:linear-gradient(135deg,var(--accent),#4f46e5);border-radius:20px;display:flex;align-items:center;justify-content:center;font-size:28px;box-shadow:0 8px 32px var(--accent-glow);animation:float 3.5s ease-in-out infinite}
@keyframes float{0%,100%{transform:translateY(0)}50%{transform:translateY(-7px)}}
.welcome h2{font-size:15px;font-weight:700;color:var(--txt1);letter-spacing:-0.3px;margin-top:2px}
.wtag{font-size:12px;color:var(--txt2);line-height:1.7;max-width:230px}
.cards{display:flex;flex-direction:column;gap:8px;width:100%;margin-top:4px}
.card{display:flex;align-items:center;gap:12px;background:var(--bg2);border:1px solid var(--border);border-radius:var(--r2);padding:11px 14px;transition:border-color .15s}
.card:hover{border-color:var(--border2)}
.cicon{width:32px;height:32px;border-radius:8px;display:flex;align-items:center;justify-content:center;font-size:15px;flex-shrink:0}
.ip{background:rgba(124,106,247,0.15)}
.it{background:rgba(45,212,191,0.12)}
.ia{background:rgba(251,191,36,0.12)}
.ir{background:rgba(248,113,113,0.12)}
.clabel{flex:1;text-align:left}
.clabel b{font-size:12px;font-weight:600;color:var(--txt1);display:block}
.clabel span{font-size:11px;color:var(--txt2)}
.kbd{font-family:var(--mono);font-size:10px;background:var(--bg4);border:1px solid var(--border2);color:var(--accent2);padding:2px 7px;border-radius:4px;white-space:nowrap}

/* Messages */
.message{display:flex;flex-direction:column;gap:5px;animation:fadeUp .2s ease}
@keyframes fadeUp{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
.mhdr{display:flex;align-items:center;gap:7px;font-size:11px;font-weight:500;color:var(--txt3)}
.av{width:20px;height:20px;border-radius:6px;display:flex;align-items:center;justify-content:center;font-size:11px;flex-shrink:0}
.av-u{background:linear-gradient(135deg,#4f46e5,#7c6af7)}
.av-a{background:linear-gradient(135deg,var(--accent),#4f46e5);box-shadow:0 0 10px var(--accent-glow)}
.mbody{padding:13px 15px;border-radius:var(--r2);border:1px solid var(--border);font-size:13px;line-height:1.75;position:relative}
.user-msg .mbody{background:linear-gradient(135deg,rgba(79,70,229,0.08),rgba(124,106,247,0.05));border-color:rgba(124,106,247,0.2);margin-left:28px}
.ai-msg .mbody{background:var(--bg2);border-color:var(--border)}

/* Markdown */
.ai-msg h1,.ai-msg h2,.ai-msg h3{font-size:13px;font-weight:700;color:var(--accent2);margin:14px 0 6px;padding-bottom:5px;border-bottom:1px solid var(--border)}
.ai-msg p{margin-bottom:9px}
.ai-msg p:last-child{margin-bottom:0}
.ai-msg ul,.ai-msg ol{margin-left:18px;margin-bottom:9px}
.ai-msg li{margin-bottom:4px}
.ai-msg strong{color:var(--txt1);font-weight:600}
.ai-msg em{color:var(--teal);font-style:italic}
.ai-msg code{font-family:var(--mono);font-size:12px;background:var(--bg4);border:1px solid var(--border2);border-radius:4px;padding:1px 6px;color:#93c5fd}

/* Code blocks */
.cblock{position:relative;margin:11px 0;border-radius:var(--r2);overflow:hidden;border:1px solid var(--border2)}
.cbhdr{display:flex;align-items:center;justify-content:space-between;padding:7px 13px;background:var(--bg3);border-bottom:1px solid var(--border);font-size:11px;color:var(--txt3);font-family:var(--mono)}
.clng{color:var(--teal);font-weight:500}
.cblock pre{margin:0;padding:15px;overflow-x:auto;background:var(--bg);font-family:var(--mono);font-size:12px;line-height:1.65;color:#e2e0ff}
.btn-cp{background:none;border:1px solid var(--border2);color:var(--txt3);padding:2px 9px;border-radius:4px;cursor:pointer;font-size:10px;font-family:var(--sans);transition:all .15s}
.btn-cp:hover{border-color:var(--accent2);color:var(--accent2)}
.btn-cp.ok{border-color:var(--green);color:var(--green)}

/* Typing */
.dots{display:flex;align-items:center;gap:5px;padding:4px 2px}
.dot{width:7px;height:7px;border-radius:50%;background:var(--accent);opacity:.4;animation:bounce 1.3s ease infinite}
.dot:nth-child(2){animation-delay:.15s}
.dot:nth-child(3){animation-delay:.3s}
@keyframes bounce{0%,60%,100%{transform:translateY(0);opacity:.4}30%{transform:translateY(-7px);opacity:1}}

/* Status */
.status{padding:7px 16px;background:var(--bg2);border-top:1px solid var(--border);font-size:11px;color:var(--txt3);display:flex;align-items:center;gap:7px;flex-shrink:0}
.sdot{width:6px;height:6px;border-radius:50%;background:var(--green);flex-shrink:0}
.sdot.spin{background:var(--accent);animation:pulse 1s ease infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.3}}
</style>
</head>
<body>
<div class="app">
  <div class="header">
    <div class="logo">✦</div>
    <div class="hinfo">
      <div class="hname">LocalPilot</div>
      <div class="hsub">Local AI &middot; Zero Cloud</div>
    </div>
    <span class="pill">100% Private</span>
    <button class="btn-clr" id="btn-clear">Clear</button>
  </div>

  <div class="messages" id="messages">
    <div class="welcome" id="welcome">
      <div class="wglyph">✦</div>
      <h2>Your AI Pair Programmer</h2>
      <p class="wtag">Select code · right-click or use a command · get instant AI assistance.</p>
      <div class="cards">
        <div class="card"><div class="cicon ip">🔍</div><div class="clabel"><b>Explain</b><span>Understand any snippet</span></div><span class="kbd">⌘⇧E</span></div>
        <div class="card"><div class="cicon it">🧪</div><div class="clabel"><b>Generate Tests</b><span>Auto-write pytest cases</span></div><span class="kbd">⌘⇧T</span></div>
        <div class="card"><div class="cicon ia">✨</div><div class="clabel"><b>Refactor</b><span>Improve with instruction</span></div><span class="kbd">⌘⇧R</span></div>
        <div class="card"><div class="cicon ir">🐛</div><div class="clabel"><b>Fix Bug</b><span>Fix errors &amp; mistakes</span></div><span class="kbd">Palette</span></div>
        <div class="card"><div class="cicon ip">📝</div><div class="clabel"><b>Docstring</b><span>Generate documentation</span></div><span class="kbd">Palette</span></div>
        <div class="card"><div class="cicon it">🔷</div><div class="clabel"><b>Add Types</b><span>Add Python type hints</span></div><span class="kbd">Palette</span></div>
        <div class="card"><div class="cicon ir">🔎</div><div class="clabel"><b>Find Issues</b><span>Static analysis &amp; bugs</span></div><span class="kbd">Palette</span></div>
        <div class="card"><div class="cicon ia">👁️</div><div class="clabel"><b>Code Review</b><span>Quality &amp; security review</span></div><span class="kbd">Palette</span></div>
        <div class="card"><div class="cicon it">💬</div><div class="clabel"><b>Commit Message</b><span>From git diff --staged</span></div><span class="kbd">Palette</span></div>
      </div>
    </div>
  </div>

  <div class="status">
    <div class="sdot" id="sdot"></div>
    <span id="stxt">Ready &middot; 100% Local</span>
  </div>
</div>
<script>
const vsc = acquireVsCodeApi();
const msgsEl = document.getElementById('messages');
const welcomeEl = document.getElementById('welcome');
const sdot = document.getElementById('sdot');
const stxt = document.getElementById('stxt');
let curEl = null, curRaw = '';

function esc(s){return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}

function md(raw){
  let h = esc(raw);
  h = h.replace(/\`\`\`(\w*)\n?([\s\S]*?)\`\`\`/g,(_,lang,code)=>{
    const l=lang||'code', c=code.trim();
    return \`<div class="cblock"><div class="cbhdr"><span class="clng">\${l}</span><button class="btn-cp" onclick="cp(this,\${JSON.stringify(c)})">Copy</button></div><pre>\${c}</pre></div>\`;
  });
  h = h.replace(/\`([^\`]+)\`/g,'<code>$1</code>');
  h = h.replace(/\*\*(.+?)\*\*/g,'<strong>$1</strong>');
  h = h.replace(/\*(.+?)\*/g,'<em>$1</em>');
  h = h.replace(/^### (.+)$/gm,'<h3>$1</h3>');
  h = h.replace(/^## (.+)$/gm,'<h2>$1</h2>');
  h = h.replace(/^# (.+)$/gm,'<h1>$1</h1>');
  h = h.replace(/^\d+\. (.+)$/gm,'<li>$1</li>');
  h = h.replace(/^[-*] (.+)$/gm,'<li>$1</li>');
  h = h.replace(/(<li>[\s\S]*?<\/li>)+/g,m=>'<ul>'+m+'</ul>');
  h = h.replace(/\n\n/g,'</p><p>').replace(/\n/g,'<br>');
  return '<p>'+h+'</p>';
}

function cp(btn,code){
  vsc.postMessage({type:'copy',content:code});
  btn.textContent='Copied!'; btn.classList.add('ok');
  setTimeout(()=>{btn.textContent='Copy';btn.classList.remove('ok');},2000);
}

function setStatus(loading,text){
  sdot.className='sdot'+(loading?' spin':'');
  stxt.textContent=text;
}

function hideWelcome(){if(welcomeEl)welcomeEl.style.display='none';}
function scrollBottom(){msgsEl.scrollTop=msgsEl.scrollHeight;}

function addUser(content){
  hideWelcome();
  const d=document.createElement('div');
  d.className='message user-msg';
  d.innerHTML=\`<div class="mhdr"><div class="av av-u">👤</div><span>You</span></div><div class="mbody">\${md(content)}</div>\`;
  msgsEl.appendChild(d); scrollBottom();
}

function startAI(){
  hideWelcome(); curRaw='';
  const d=document.createElement('div');
  d.className='message ai-msg';
  d.innerHTML=\`<div class="mhdr"><div class="av av-a">✦</div><span>LocalPilot</span></div><div class="mbody" id="cur"><div class="dots"><div class="dot"></div><div class="dot"></div><div class="dot"></div></div></div>\`;
  msgsEl.appendChild(d);
  curEl=d.querySelector('#cur');
  curEl.id='cur_'+Date.now();
  setStatus(true,'Thinking…'); scrollBottom();
}

function appendTok(t){
  if(!curEl)return; curRaw+=t;
  curEl.innerHTML=md(curRaw); scrollBottom();
}

function finishAI(){
  curEl=null; setStatus(false,'Ready · 100% Local'); scrollBottom();
}

window.addEventListener('message',ev=>{
  const m=ev.data;
  switch(m.type){
    case 'userMessage':    addUser(m.content); break;
    case 'startAssistant': startAI(); break;
    case 'token':          appendTok(m.content); break;
    case 'done':           finishAI(); break;
    case 'replay':
      m.messages.forEach(msg=>{
        if(msg.role==='user')addUser(msg.content);
        else{startAI();curRaw=msg.content;if(curEl)curEl.innerHTML=md(msg.content);finishAI();}
      });
      break;
  }
});

document.getElementById('btn-clear').addEventListener('click',()=>{
  msgsEl.innerHTML=\`<div class="welcome" id="welcome">
    <div class="wglyph">✦</div>
    <h2>Your AI Pair Programmer</h2>
    <p class="wtag">Select code and use a shortcut to get started.</p>
  </div>\`;
  curEl=null; curRaw='';
  vsc.postMessage({type:'clear'});
});

vsc.postMessage({type:'ready'});
</script>
</body>
</html>`;
    }
    dispose() {
        ChatPanel._instance = undefined;
        this._panel.dispose();
        this._disposables.forEach(d => d.dispose());
    }
}
exports.ChatPanel = ChatPanel;
//# sourceMappingURL=chatPanel.js.map