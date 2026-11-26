"""واجهة ويب بسيطة (RTL) لتجربة وكيل مركز الشفاء الطبي."""

from __future__ import annotations

import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from faq_agent import FAQAgent

HOST = "127.0.0.1"
PORT = 8000

AGENT = FAQAgent()

HTML_PAGE = """<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>وكيل مركز الشفاء الطبي</title>
  <style>
    :root {
      --bg: #f3f7f9;
      --card: #ffffff;
      --primary: #0f766e;
      --primary-dark: #0d5c56;
      --user-bg: #0f766e;
      --bot-bg: #eef4f6;
      --text: #1e293b;
      --muted: #64748b;
      --border: #dce6ea;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: "Segoe UI", Tahoma, Arial, sans-serif;
      background: var(--bg);
      color: var(--text);
      display: flex;
      justify-content: center;
      min-height: 100vh;
      padding: 20px;
    }
    .app {
      width: 100%;
      max-width: 760px;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 16px;
      box-shadow: 0 10px 30px rgba(15, 23, 42, 0.06);
      display: flex;
      flex-direction: column;
      overflow: hidden;
      height: calc(100vh - 40px);
      max-height: 780px;
    }
    header {
      padding: 16px 20px;
      background: var(--primary);
      color: #fff;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
    }
    header h1 {
      margin: 0;
      font-size: 1.1rem;
    }
    .subtitle {
      font-size: 0.82rem;
      opacity: 0.9;
      margin-top: 3px;
    }
    .reset-btn {
      background: rgba(255, 255, 255, 0.16);
      color: #fff;
      border: 1px solid rgba(255, 255, 255, 0.3);
      padding: 7px 12px;
      border-radius: 8px;
      cursor: pointer;
      font-size: 0.85rem;
    }
    .reset-btn:hover { background: rgba(255, 255, 255, 0.25); }
    .samples {
      padding: 10px 16px;
      border-bottom: 1px solid var(--border);
      background: #fafcfd;
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
    }
    .samples span {
      font-size: 0.82rem;
      color: var(--muted);
    }
    .chip {
      border: 1px solid var(--border);
      background: #fff;
      color: var(--text);
      padding: 5px 10px;
      border-radius: 999px;
      cursor: pointer;
      font-size: 0.82rem;
    }
    .chip:hover {
      border-color: var(--primary);
      color: var(--primary);
    }
    #chat {
      flex: 1;
      overflow-y: auto;
      padding: 18px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    .msg {
      max-width: 82%;
      padding: 11px 14px;
      border-radius: 14px;
      line-height: 1.6;
      font-size: 0.95rem;
      white-space: pre-wrap;
    }
    .msg.user {
      align-self: flex-start;
      background: var(--user-bg);
      color: #fff;
      border-bottom-right-radius: 4px;
    }
    .msg.bot {
      align-self: flex-end;
      background: var(--bot-bg);
      color: var(--text);
      border-bottom-left-radius: 4px;
    }
    .meta {
      margin-top: 6px;
      font-size: 0.75rem;
      color: var(--muted);
    }
    form {
      display: flex;
      gap: 10px;
      padding: 14px 16px;
      border-top: 1px solid var(--border);
      background: #fff;
    }
    input[type="text"] {
      flex: 1;
      padding: 11px 14px;
      border: 1px solid var(--border);
      border-radius: 10px;
      font-size: 0.95rem;
      outline: none;
    }
    input[type="text"]:focus { border-color: var(--primary); }
    button[type="submit"] {
      background: var(--primary);
      color: #fff;
      border: none;
      padding: 0 20px;
      border-radius: 10px;
      cursor: pointer;
      font-size: 0.95rem;
      font-weight: 600;
    }
    button[type="submit"]:hover { background: var(--primary-dark); }
    button:disabled { opacity: 0.6; cursor: not-allowed; }
  </style>
</head>
<body>
  <div class="app">
    <header>
      <div>
        <h1>وكيل مركز الشفاء الطبي (AI Agent)</h1>
        <div class="subtitle" id="status-line">يجيب من ملف الأسئلة فقط — جاري التحميل...</div>
      </div>
      <button class="reset-btn" id="reset-btn" type="button">محادثة جديدة</button>
    </header>

    <div class="samples">
      <span>جرّب:</span>
      <button class="chip" type="button">وين موقعكم؟</button>
      <button class="chip" type="button">كم سعر الكشف؟</button>
      <button class="chip" type="button">هل يوجد طبيب أطفال؟</button>
      <button class="chip" type="button">ما عاصمة فرنسا؟</button>
    </div>

    <div id="chat">
      <div class="msg bot">مرحبًا بك! اسألني أي سؤال عن مركز الشفاء الطبي، وسأجيبك من ملف الأسئلة المعتمد فقط.</div>
    </div>

    <form id="chat-form">
      <input id="query-input" type="text" placeholder="اكتب سؤالك هنا..." autocomplete="off" required />
      <button id="send-btn" type="submit">إرسال</button>
    </form>
  </div>

  <script>
    const chat = document.getElementById("chat");
    const form = document.getElementById("chat-form");
    const input = document.getElementById("query-input");
    const sendBtn = document.getElementById("send-btn");
    const resetBtn = document.getElementById("reset-btn");
    const statusLine = document.getElementById("status-line");

    function addMessage(text, role, metaText = "") {
      const div = document.createElement("div");
      div.className = `msg ${role}`;
      div.textContent = text;
      if (metaText) {
        const meta = document.createElement("div");
        meta.className = "meta";
        meta.textContent = metaText;
        div.appendChild(meta);
      }
      chat.appendChild(div);
      chat.scrollTop = chat.scrollHeight;
    }

    async function loadStatus() {
      try {
        const res = await fetch("/api/status");
        const data = await res.json();
        const modelText = data.model ? ` (${data.model})` : "";
        statusLine.textContent = `يجيب من ملف الأسئلة فقط | الوضع: ${data.mode}${modelText}`;
      } catch {
        statusLine.textContent = "يجيب من ملف الأسئلة فقط";
      }
    }

    async function sendQuery(query) {
      if (!query.trim()) return;
      addMessage(query, "user");
      input.value = "";
      sendBtn.disabled = true;

      try {
        const res = await fetch("/api/ask", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ query }),
        });
        const data = await res.json();
        if (!res.ok) {
          addMessage(data.error || "حدث خطأ أثناء المعالجة.", "bot");
          return;
        }
        const tools = (data.tools_used && data.tools_used.length) ? data.tools_used.join("، ") : "بدون";
        const meta = `الوضع: ${data.mode} | الأدوات: ${tools} | الثقة: ${data.confidence}`;
        addMessage(data.answer, "bot", meta);
      } catch {
        addMessage("تعذر الاتصال بالخادم المحلي.", "bot");
      } finally {
        sendBtn.disabled = false;
        input.focus();
      }
    }

    form.addEventListener("submit", (e) => {
      e.preventDefault();
      sendQuery(input.value);
    });

    document.querySelectorAll(".chip").forEach((btn) => {
      btn.addEventListener("click", () => sendQuery(btn.textContent));
    });

    resetBtn.addEventListener("click", async () => {
      await fetch("/api/reset", { method: "POST" });
      chat.innerHTML = "";
      addMessage("تم بدء محادثة جديدة. اسألني عن مركز الشفاء الطبي.", "bot");
    });

    loadStatus();
  </script>
</body>
</html>
"""


class AgentWebHandler(BaseHTTPRequestHandler):
    """معالج طلبات HTTP لواجهة تجربة الوكيل."""

    agent: FAQAgent = AGENT

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/":
            body = HTML_PAGE.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if self.path == "/api/status":
            model = self.agent.llm_config.model if self.agent.llm_config else None
            self._send_json(HTTPStatus.OK, {"mode": self.agent.mode, "model": model})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_POST(self) -> None:
        if self.path == "/api/reset":
            self.agent.reset()
            self._send_json(HTTPStatus.OK, {"ok": True})
            return

        if self.path == "/api/ask":
            length = int(self.headers.get("Content-Length", "0") or 0)
            raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
            try:
                data = json.loads(raw)
                query = str(data.get("query", ""))
                result = self.agent.ask(query)
                self._send_json(HTTPStatus.OK, result)
            except json.JSONDecodeError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON"})
            except RuntimeError as exc:
                self._send_json(HTTPStatus.BAD_GATEWAY, {"error": f"تعذر الاتصال بالنموذج اللغوي: {exc}"})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def log_message(self, format: str, *args) -> None:
        return


def run_server(host: str = HOST, port: int = PORT) -> None:
    server = ThreadingHTTPServer((host, port), AgentWebHandler)
    print(f"واجهة التجربة تعمل الآن على: http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nتم إيقاف الخادم.")
    finally:
        server.server_close()


if __name__ == "__main__":
    run_server()
