"""وكيل ذكاء اصطناعي (AI Agent) يجيب من ملف الأسئلة faq_data.json فقط."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

from faq_bot import (
    CONFIDENCE_THRESHOLD,
    FALLBACK_MESSAGE,
    FAQ,
    get_all_faqs,
    list_categories,
    load_faqs,
    search_top_faqs,
)

STRICT_SYSTEM_PROMPT = f"""أنت وكيل ذكاء اصطناعي (AI Agent) خاص بـ «مركز الشفاء الطبي».
قواعد صارمة لا يجوز مخالفتها أبدًا:
1. اعتمد حصريًا على الأدوات المتاحة لك لقراءة ملف الأسئلة والأجوبة (faq_data.json).
2. ممنوع منعًا باتًا الإجابة من معرفتك العامة أو من رأسك أو تخمين أي معلومة طبية أو سعر أو موعد أو رقم هاتف.
3. قبل الإجابة على أي سؤال، يجب عليك استدعاء أداة `search_faq` (أو `get_all_faqs` عند الحاجة للتحقق الشامل).
4. إذا كانت الإجابة موجودة في نتائج الأدوات، صُغ إجابة واضحة ومباشرة بالاعتماد فقط على النص المسترجع دون إضافة أي معلومات غير موجودة في الملف.
5. إذا لم تجد الإجابة في ملف الأسئلة (أو كان السؤال عامًا خارج نطاق المركز مثل التاريخ أو البرمجة أو الطقس أو خدمات غير مذكورة)، أجب بهذه الرسالة حرفيًا دون زيادة:
{FALLBACK_MESSAGE}
"""

AGENT_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_faq",
            "description": "البحث في ملف الأسئلة والأجوبة الخاص بمركز الشفاء الطبي عن أقرب الأسئلة المطابقة لسؤال المستخدم.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "نص سؤال المستخدم أو الكلمات المفتاحية للبحث في ملف الأسئلة.",
                    },
                    "top_k": {
                        "type": "integer",
                        "description": "عدد النتائج المطلوبة (افتراضيًا 3).",
                        "default": 3,
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_categories",
            "description": "عرض جميع التصنيفات المتوفرة في ملف الأسئلة.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_all_faqs",
            "description": "جلب جميع الأسئلة والأجوبة من ملف الأسئلة للتحقق الشامل عندما لا يكفي البحث السريع.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]


def load_dotenv_file(env_path: Optional[Path] = None) -> None:
    """تحميل متغيرات البيئة من ملف .env إن وُجد دون الحاجة لمكتبات خارجية."""
    path = env_path or Path(__file__).with_name(".env")
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass(frozen=True)
class LLMConfig:
    api_key: str
    base_url: str
    model: str

    @classmethod
    def from_env(cls) -> Optional["LLMConfig"]:
        load_dotenv_file()
        api_key = (
            os.getenv("LLM_API_KEY")
            or os.getenv("GROQ_API_KEY")
            or os.getenv("OPENAI_API_KEY")
            or os.getenv("GEMINI_API_KEY")
            or ""
        ).strip()
        ollama_model = os.getenv("OLLAMA_MODEL", "").strip()

        if os.getenv("LLM_BASE_URL"):
            base_url = os.getenv("LLM_BASE_URL", "").strip().rstrip("/")
        elif os.getenv("GROQ_API_KEY") or api_key.startswith("gsk_"):
            base_url = "https://api.groq.com/openai/v1"
        elif os.getenv("GEMINI_API_KEY") and not os.getenv("OPENAI_API_KEY"):
            base_url = "https://generativelanguage.googleapis.com/v1beta/openai"
        elif ollama_model and not api_key:
            base_url = "http://localhost:11434/v1"
        else:
            base_url = "https://api.openai.com/v1"

        if os.getenv("LLM_MODEL"):
            model = os.getenv("LLM_MODEL", "").strip()
        elif "api.groq.com" in base_url:
            model = "openai/gpt-oss-20b"
        elif "generativelanguage.googleapis.com" in base_url:
            model = "gemini-2.5-flash"
        elif ollama_model:
            model = ollama_model
        else:
            model = "gpt-4o-mini"

        if not api_key and not ollama_model:
            return None
        return cls(api_key=api_key or "ollama", base_url=base_url, model=model)


def _default_chat_completion(
    config: LLMConfig,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    timeout: int = 30,
) -> dict[str, Any]:
    """استدعاء واجهة Chat Completions المتوافقة مع OpenAI باستخدام مكتبة Python القياسية."""
    url = f"{config.base_url}/chat/completions"
    payload = {
        "model": config.model,
        "messages": messages,
        "tools": tools,
        "tool_choice": "auto",
        "temperature": 0.0,
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config.api_key}",
            "User-Agent": "FAQAgent/1.0",
        },
        method="POST",
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"LLM API HTTP {exc.code}: {body}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt == 2:
                reason = getattr(exc, "reason", exc)
                raise RuntimeError(f"LLM API connection error: {reason}") from exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError("LLM API connection error: unknown failure")


class FAQAgent:
    """وكيل ذكاء اصطناعي مقيد بالإجابة من ملف الأسئلة المحلي فقط."""

    def __init__(
        self,
        faqs: Optional[list[FAQ]] = None,
        faq_path: Optional[Path] = None,
        mode: str = "auto",
        llm_config: Optional[LLMConfig] = None,
        chat_completion_fn: Optional[Callable[..., dict[str, Any]]] = None,
        threshold: float = CONFIDENCE_THRESHOLD,
        max_steps: int = 5,
    ) -> None:
        self.faqs = load_faqs(faq_path) if faqs is None else faqs
        self.threshold = threshold
        self.max_steps = max_steps
        self.llm_config = llm_config if llm_config is not None else LLMConfig.from_env()
        self.chat_completion_fn = chat_completion_fn or _default_chat_completion

        if mode not in {"auto", "llm", "local"}:
            raise ValueError(f"Unsupported agent mode: {mode}")
        if mode == "llm" and self.llm_config is None:
            raise ValueError("LLM mode requested, but no API key or OLLAMA_MODEL is configured.")

        self.mode = (
            "llm"
            if (mode == "llm" or (mode == "auto" and self.llm_config is not None))
            else "local"
        )
        self.history: list[dict[str, Any]] = []

    def reset(self) -> None:
        """مسح ذاكرة المحادثة الحالية."""
        self.history.clear()

    def _execute_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """تنفيذ أداة من أدوات الوكيل على ملف الأسئلة المحلي فقط."""
        if name == "search_faq":
            query = str(arguments.get("query", ""))
            top_k = int(arguments.get("top_k", 3) or 3)
            matches = search_top_faqs(query, self.faqs, top_k=top_k)
            best_score = matches[0]["confidence"] if matches else 0.0
            return {
                "matches": matches,
                "found_confident_match": best_score >= self.threshold,
                "fallback_message": FALLBACK_MESSAGE,
            }
        if name == "list_categories":
            return {"categories": list_categories(self.faqs)}
        if name == "get_all_faqs":
            return {"faqs": get_all_faqs(self.faqs)}
        return {"error": f"Unknown tool: {name}"}

    def _ask_local(self, query: str) -> dict[str, Any]:
        """وضع الوكيل المحلي الحتمي المعتمد على أداة البحث في ملف الأسئلة فقط."""
        tools_used = ["search_faq"]
        matches = search_top_faqs(query, self.faqs, top_k=1)
        top = matches[0] if matches else None
        known = top is not None and top["confidence"] >= self.threshold
        answer = top["answer"] if known else FALLBACK_MESSAGE

        self.history.append({"role": "user", "content": query})
        self.history.append({"role": "assistant", "content": answer})
        return {
            "answer": answer,
            "matched_question": top["question"] if known else None,
            "category": top["category"] if known else None,
            "confidence": top["confidence"] if top else 0.0,
            "known": known,
            "mode": "local",
            "tools_used": tools_used,
        }

    def _ask_llm(self, query: str) -> dict[str, Any]:
        """تشغيل حلقة الوكيل الذكي مع استدعاء الأدوات والالتزام الصارم بملف الأسئلة."""
        assert self.llm_config is not None
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": STRICT_SYSTEM_PROMPT},
            *self.history,
            {"role": "user", "content": query},
        ]

        tools_used: list[str] = []
        best_match: Optional[dict[str, Any]] = None
        final_answer: Optional[str] = None

        for _ in range(self.max_steps):
            response = self.chat_completion_fn(self.llm_config, messages, AGENT_TOOLS)
            choice = response["choices"][0]
            assistant_msg = choice["message"]
            tool_calls = assistant_msg.get("tool_calls") or []

            if not tool_calls:
                content = (assistant_msg.get("content") or "").strip()
                # حاجز حماية: لا يُقبل أي جواب من النموذج ما لم يستدعِ أداة لقراءة ملف الأسئلة
                if not tools_used:
                    final_answer = FALLBACK_MESSAGE
                else:
                    final_answer = content or FALLBACK_MESSAGE
                break

            messages.append(assistant_msg)
            for call in tool_calls:
                fn_info = call.get("function", {})
                fn_name = fn_info.get("name", "")
                raw_args = fn_info.get("arguments") or "{}"
                try:
                    parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                except json.JSONDecodeError:
                    parsed_args = {}

                tools_used.append(fn_name)
                tool_output = self._execute_tool(fn_name, parsed_args)

                if fn_name == "search_faq" and tool_output.get("matches"):
                    top_candidate = tool_output["matches"][0]
                    if best_match is None or top_candidate["confidence"] > best_match["confidence"]:
                        best_match = top_candidate

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.get("id", fn_name),
                        "content": json.dumps(tool_output, ensure_ascii=False),
                    }
                )

        if final_answer is None:
            final_answer = FALLBACK_MESSAGE

        is_fallback = final_answer.strip() == FALLBACK_MESSAGE.strip()
        known = bool(tools_used) and not is_fallback
        self.history.append({"role": "user", "content": query})
        self.history.append({"role": "assistant", "content": final_answer})

        return {
            "answer": final_answer,
            "matched_question": best_match["question"] if (known and best_match) else None,
            "category": best_match["category"] if (known and best_match) else None,
            "confidence": best_match["confidence"] if (known and best_match) else 0.0,
            "known": known,
            "mode": "llm",
            "tools_used": tools_used,
        }

    def ask(self, query: str) -> dict[str, Any]:
        """استقبال سؤال المستخدم وإرجاع إجابة موثقة من ملف الأسئلة فقط."""
        if not isinstance(query, str) or not query.strip():
            return {
                "answer": FALLBACK_MESSAGE,
                "matched_question": None,
                "category": None,
                "confidence": 0.0,
                "known": False,
                "mode": self.mode,
                "tools_used": [],
            }
        if self.mode == "llm":
            return self._ask_llm(query)
        return self._ask_local(query)
