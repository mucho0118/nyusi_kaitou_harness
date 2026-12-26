# 入試解答作成ハーネス（Git共有版）

## なにができる？
講師が自分のAIで問題を読み取って解答・解説・途中式を作成し、共通のPythonプログラムでLaTeX PDFに変換。プロジェクト自体は外部APIを呼び出さないため、API料金はありません。AIの既存契約・無料枠は各講師のアカウントに依存します。

## 初回の準備
- このリポジトリを講師のPCへ clone する（公開後に管理者からURLを共有）。
- Python 3.9以上、TeX Live（upLaTeX、dvipdfmx、jsclasses、amsmath、amssymb、geometry）を用意。
- 利用を許可されたAI・アカウントを開く。APIキーや従量課金モードではなく、利用可能な既存プラン・無料枠で使う。新しい有料契約はしない。
- テスト：`python3 -m unittest -v`（Windowsでは `python` に読み替え）。

## 講師の使い方
1. 案件を作成する（例は架空）。
   ```bash
   python3 harness.py new example --school "架空大学" --faculty "理学部" --subject "数学" --date 2027-02-15
   ```
2. 入試終了後の利用許可された問題写真を `jobs/example/images/` に置く。氏名・受験番号などの個人情報や非公開情報は取り除いてからAIに渡す。
3. Codex、Claude Codeなどのファイル操作・コマンド実行のできるAIをリポジトリ直下で開き、こう依頼する。
   ```text
   AGENTS.md の指示に従い、jobs/example の問題から解答・解説・途中式を作成し、確認用PDFを生成してください。確定は行わないでください。
   ```
   - Codex: AGENTS.md
   - Claude Code: CLAUDE.mdからAGENTS.md参照
   - Gemini CLI互換の環境: GEMINI.mdからAGENTS.md参照（Gemini CLIはAntigravityへの移行中。利用できるエージェントでAGENTS.mdを読ませること）
   - 画像を直接読める機能が必要。必要に応じて講師が画像をAIの入力に添付する。
4. AIが `answers.json` を作り、`python3 harness.py draft example` を実行。出力された `jobs/example/draft.pdf` を原本と照合する。必要ならAIに修正させ、そのたびに draft を作り直す。
5. 確認できたら、講師本人がターミナルで次を実行し、「確認済み」と入力（AIには実行させない）。
   ```bash
   python3 harness.py final example
   ```
   大学名_学部_科目.pdf と .tex が案件フォルダ内に生成される。未解決事項、解説空欄、入力・画像・確認用PDFの変更がある場合は確定できない。
6. PDFを学校へ送る操作は従来通り講師本人が行う。

## チャット型AIしか使えない講師
AIがローカルファイルやコマンドを扱えない場合は、`python3 app.py` とブラウザの http://127.0.0.1:8765 を利用。共通プロンプト・画像を許可されたAIへ手入力し、返ってきたJSONをブラウザツールへ貼り付ける。確認用PDFを作って照合し、承認後に確定する。チャット型AIの画像アップロード・利用枠は各サービスに依存。

## 動作確認（実物の問題を使わない）
```bash
python3 harness.py new demo --school "架空大学" --faculty "理学部" --subject "数学" --date 2027-02-15
```
examples/answers.json を jobs/demo/answers.json にコピーし、`python3 harness.py draft demo` を実行。PDFを確認してから、講師自身が final を実行できます。

## 管理者へ
Gitにはコードと共通ルールだけを入れる。プライベートリポジトリを推奨。jobs/ は .gitignore で除外。講師が持つ用紙や出力物をリポジトリにアップロードしない。実用化前に過去問1セットで正答率・確認時間を測定し、Windowsの動作を検証する。商用・業務利用と資料の外部AI送信は所属組織と利用規約の許可を確認する。

## 参考：公式のエージェント説明
- Codex AGENTS.md: https://developers.openai.com/cookbook/examples/codex/codex_prompting_guide
- Claude Code プロジェクト指示: https://code.claude.com/docs/en/how-claude-code-works
- Gemini CLI context: https://geminicli.com/docs/cli/gemini-md/
