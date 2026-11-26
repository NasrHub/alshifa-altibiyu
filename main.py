"""تشغيل وكيل الذكاء الاصطناعي لمركز الشفاء الطبي من الطرفية."""

from faq_agent import FAQAgent
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

def main() -> None:
    agent = FAQAgent()
    print("وكيل مركز الشفاء الطبي (AI Agent — يجيب من ملف الأسئلة فقط)")
    if agent.mode == "llm" and agent.llm_config is not None:
        print(f"الوضع: نموذج لغوي متصل ({agent.llm_config.model})")
    else:
        print("الوضع: محلي مقيد بملف الأسئلة (لتفعيل النموذج اللغوي أضف مفتاح API في ملف .env)")
    print("اكتب سؤالك بالعربية، أو اكتب «جديد» لمسح المحادثة، أو «خروج» لإنهاء البرنامج.\n")

    while True:
        query = input("أنت: ").strip()
        if query in {"خروج", "exit", "quit"}:
            print("الوكيل: شكرًا لتواصلك مع مركز الشفاء الطبي.")
            break
        if query in {"جديد", "reset", "clear"}:
            agent.reset()
            print("الوكيل: تم مسح المحادثة السابقة.\n")
            continue

        try:
            result = agent.ask(query)
        except RuntimeError as exc:
            print(f"الوكيل: تعذر الاتصال بالنموذج اللغوي ({exc}).\n")
            continue

        print(f"الوكيل: {result['answer']}")
        tools_info = ", ".join(result["tools_used"]) if result["tools_used"] else "بدون"
        print(f"[الوضع: {result['mode']} | الأدوات: {tools_info} | درجة الثقة: {result['confidence']}]\n")


if __name__ == "__main__":
    main()
