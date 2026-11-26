import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

from faq_agent import FAQAgent, LLMConfig, STRICT_SYSTEM_PROMPT
from faq_bot import FALLBACK_MESSAGE, load_faqs
from web_app import AgentWebHandler


class FAQAgentTests(unittest.TestCase):
    def setUp(self):
        self.faqs = load_faqs()

    def test_local_agent_answers_only_from_faq_file(self):
        agent = FAQAgent(faqs=self.faqs, mode="local")
        for faq in self.faqs:
            result = agent.ask(faq.question)
            self.assertTrue(result["known"], faq.question)
            self.assertEqual(result["matched_question"], faq.question)
            self.assertEqual(result["answer"], faq.answer)
            self.assertEqual(result["mode"], "local")
            self.assertIn("search_faq", result["tools_used"])

    def test_local_agent_common_paraphrases(self):
        agent = FAQAgent(faqs=self.faqs, mode="local")
        cases = {
            "وين موقعكم؟": "أين يقع المركز؟",
            "بكم المعاينة؟": "كم سعر الكشف؟",
            "دوامكم إلى متى؟": "متى يفتح المركز؟",
        }
        for query, expected_question in cases.items():
            result = agent.ask(query)
            self.assertTrue(result["known"], query)
            self.assertEqual(result["matched_question"], expected_question)

    def test_local_agent_refuses_general_and_unknown_questions(self):
        agent = FAQAgent(faqs=self.faqs, mode="local")
        for query in ["ما عاصمة فرنسا؟", "اكتب لي دالة بايثون", "هل توفرون زراعة الأعضاء؟"]:
            result = agent.ask(query)
            self.assertFalse(result["known"], query)
            self.assertIsNone(result["matched_question"])
            self.assertEqual(result["answer"], FALLBACK_MESSAGE)

    def test_empty_question_returns_safe_fallback(self):
        agent = FAQAgent(faqs=self.faqs, mode="local")
        result = agent.ask("")
        self.assertFalse(result["known"])
        self.assertEqual(result["answer"], FALLBACK_MESSAGE)
        self.assertEqual(result["tools_used"], [])

    def test_llm_agent_uses_search_tool_and_strict_prompt(self):
        calls = []

        def fake_completion(config, messages, tools):
            calls.append(messages)
            if len(calls) == 1:
                return {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": None,
                                "tool_calls": [
                                    {
                                        "id": "call_1",
                                        "type": "function",
                                        "function": {
                                            "name": "search_faq",
                                            "arguments": json.dumps({"query": "وين موقعكم؟"}),
                                        },
                                    }
                                ],
                            }
                        }
                    ]
                }
            tool_msg = json.loads(messages[-1]["content"])
            matched_answer = tool_msg["matches"][0]["answer"]
            return {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": matched_answer,
                        }
                    }
                ]
            }

        agent = FAQAgent(
            faqs=self.faqs,
            mode="llm",
            llm_config=LLMConfig(api_key="test-key", base_url="https://example.com/v1", model="test-model"),
            chat_completion_fn=fake_completion,
        )
        result = agent.ask("وين موقعكم؟")
        self.assertEqual(result["mode"], "llm")
        self.assertTrue(result["known"])
        self.assertEqual(result["tools_used"], ["search_faq"])
        self.assertIn("صنعاء", result["answer"])
        self.assertEqual(calls[0][0]["content"], STRICT_SYSTEM_PROMPT)

    def test_llm_agent_blocks_ungrounded_answer_without_tool_call(self):
        def fake_hallucinating_completion(config, messages, tools):
            return {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "عاصمة فرنسا هي باريس.",
                        }
                    }
                ]
            }

        agent = FAQAgent(
            faqs=self.faqs,
            mode="llm",
            llm_config=LLMConfig(api_key="test-key", base_url="https://example.com/v1", model="test-model"),
            chat_completion_fn=fake_hallucinating_completion,
        )
        result = agent.ask("ما عاصمة فرنسا؟")
        self.assertFalse(result["known"])
        self.assertEqual(result["tools_used"], [])
        self.assertEqual(result["answer"], FALLBACK_MESSAGE)

    def test_agent_reset_clears_history(self):
        agent = FAQAgent(faqs=self.faqs, mode="local")
        agent.ask("كم سعر الكشف؟")
        self.assertEqual(len(agent.history), 2)
        agent.reset()
        self.assertEqual(agent.history, [])

    def test_web_app_endpoints(self):
        class TestHandler(AgentWebHandler):
            agent = FAQAgent(faqs=self.faqs, mode="local")

        server = ThreadingHTTPServer(("127.0.0.1", 0), TestHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/") as resp:
                html = resp.read().decode("utf-8")
                self.assertEqual(resp.status, 200)
                self.assertIn("وكيل مركز الشفاء الطبي", html)

            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/ask",
                data=json.dumps({"query": "كم سعر الكشف؟"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(data["known"])
                self.assertIn("5,000", data["answer"])
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
