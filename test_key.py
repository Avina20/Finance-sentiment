import os
from dotenv import load_dotenv
load_dotenv()

# --- Gemini ---
try:
    from google import genai
    client_g = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    resp = client_g.models.generate_content(model="gemini-3.8-flash", contents="Say hi")
    print("Gemini OK:", resp.text.strip())
except Exception as e:
    print("Gemini FAILED:", e)

# --- Anthropic (Claude) ---
try:
    import anthropic
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    msg = client.messages.create(
        model="claude-haiku-5-5",
        max_tokens=10,
        messages=[{"role": "user", "content": "Say hi"}],
    )
    print("Claude OK:", msg.content[0].text.strip())
except Exception as e:
    print("Claude FAILED:", e)
