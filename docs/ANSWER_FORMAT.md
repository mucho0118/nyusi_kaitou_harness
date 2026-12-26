# 解答データ形式

答案は次のJSON形式。大学名・学部・科目・試験日は別の job.json を使い、答案データに記載しない。

```json
{
  "answers": [
    {
      "group": "I. 方程式",
      "number": "(1)",
      "question": "",
      "answer": "$x=2$",
      "explanation": "$2x=4$ の両辺を2で割る。したがって $x=2$。",
      "review_note": ""
    }
  ]
}
```

- group：大問番号・見出し。大問ごとに設問を連続して並べる。
- number：小問や空欄の番号。同じ大問内で重複禁止（異なる大問の同じ番号は可）。
- question：原本照合用、任意。提出PDFには掲載されない。
- answer：最終答案。式・単位・選択肢記号を明記。
- explanation：日本語の解説・途中式（全問必須）。
- review_note：画像が不鮮明、条件不明、答えを再確認できないなど、人による要確認事項。解消するまで確定不可。

数式は `$...$` または `$$...$$` で囲む。JSON中でLaTeXバックスラッシュは二重にする（例：`"answer":"$\\frac{1}{2}$"`）。文書全体のLaTeX、任意コマンド、HTML、表環境や aligned 環境は使わない。複数の途中式は別々の $$...$$ で囲む。PDF生成に失敗したら許可された一般的な数式の形に直し、検証を弱めない。

例題（実際の入試問題ではありません）は examples/answers.json を参照。

## 修正JSON（revision.json）

例：大問Iの(1)だけを変更。指定しないフィールド・他の設問は保持される。

```json
{"changes":[{"group":"I. 方程式","number":"(1)","answer":"$x=3$","explanation":"再計算した結果。","review_note":""}]}
```

- group と number の完全一致で対象を特定する。変更フィールドは question, answer, explanation, review_note のみ。複数の修正は changes の別要素に分ける。
- 修正先が不明、重複、数式・形式が不正の場合は停止し、元データと下書きは維持する。
- 変更に成功すると旧JSONと下書きは案件内の revisions/ に保存され、新たな確認用PDFが作られる。講師の再承認後に修正版を生成する。
