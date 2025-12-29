from openai import OpenAI

def summarize_transcript(transcript: str) -> str:
    client = OpenAI()
    messages = [
        {"role": "system", "content": "あなたは日本語の要約が得意なアシスタントです。事実を保ち、簡潔にまとめます。"},
        {"role": "user", "content": f"以下を日本語で要約してください。\n\n---\n{transcript}\n---\n\n出力形式:\n- 3行サマリ\n- 箇条書き（要点5〜10）\n- 次に取るべきアクション（あれば）"}
    ]
    r = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=messages,
        temperature=0.2,
    )
    return r.choices[0].message.content
