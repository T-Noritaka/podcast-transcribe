from pathlib import Path
from openai import OpenAI

client = OpenAI()

MODEL = "gpt-5.2"   # ← ここ
TRANSCRIPT_PATH = Path("transcript_full.txt")

text = TRANSCRIPT_PATH.read_text(encoding="utf-8")

prompt = f"""以下はポッドキャストの全文書き起こしです。
全文の文脈を配慮して、日本語で自然に要約してください。

【要約ルール】
- 対象読者：スタートアップ経営者／プロダクト責任者／エンタープライズ向けAI事業担当
- 粒度：5〜7分で全体像を把握できるレベル
- 口調：ビジネス向け・簡潔・断定的
- 不要な発言の往復・相槌・自己紹介の細部は削除

【必須構造】
1. エピソードの主題（1〜2行）
2. 事業・プロダクトの位置づけ
3. 技術・モデル上の核心（なぜそれが成立するのか）
4. 人材・組織に関する示唆
5. 全体の要点をまとめた一文（Quote風）

【制約】
- 箇条書きを使う
- 各セクションは3〜5行以内で説明を足す
- 抽象語だけで終わらず、必ず「何をしているか」が分かる表現にする
\"\"\"\n{text}\n\"\"\""""

res = client.responses.create(
    model=MODEL,
    input=prompt,
)

print(res.output_text)
