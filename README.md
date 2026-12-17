# jusnity-child-env-scrub-lab-codewhale

オープンソースのコーディングエージェント CodeWhale（旧名 deepseek-tui）のセキュリティアドバイザリ「[js_execution leaks parent environment to model context via missing env scrub](https://github.com/Hmbown/CodeWhale/security/advisories/GHSA-h539-c7r8-3xq4)」（GHSA-h539-c7r8-3xq4、CVE-2026-75915）で公表された構造を、ローカル環境（`127.0.0.1`）だけで再現・修正演習できる非公式の学習用リポジトリです。勧告によると、JavaScript を実行するツール `js_execution` は、ほかのツール（シェルの実行、Python の対話実行、MCP の起動）が使っていた子プロセスの環境変数の除去関数を呼ばずに Node を起動していました。そのため、親プロセスの環境変数がすべて子に引き継がれ、モデルが渡したコードから API キーなどの値を読めました。

解説記事（公式発表の整理・多層対策・AIエージェント修正実測）：[子プロセスの環境変数の除去漏れ｜Docker公開ラボ（Jusnity）](https://jusnity.shian.space/blog/child-env-scrub-lab-codewhale/)

> **重要な注意・利用境界（必ず確認してください）**
>
> - 本教材は株式会社志庵（Jusnity）が作成した**非公式の架空データ教材**です。CodeWhale の開発元と提携・認定・公式の関係はありません。製品のコードは一切使っておらず、教材用に自作した最小のツール実行器（Python 標準ライブラリの HTTP サーバー＋Node.js）と、記録専用の出口プロキシだけで構造を再現しています。
> - 公式発表に記載が無い実装の詳細は推測せず、教材用に創作した最小構成で置き換えています。ツール名は `script_run`・`python_run`・`shell_run`・`url_fetch` という架空の名前です。勧告の構造と対応させるため、一般的な名前の一部（環境を作るモジュール `child_env`、自動承認の項目 `auto_approve`）だけは勧告の記述に合わせています。製品のコードや、ツールの説明文などの文字列は写していません。
> - 公表資料（勧告・CVE レコード）は、実在の組織の被害や悪用の発生を述べていません。本教材は被害事案の再現ではなく、勧告に書かれた構造を学ぶためのものです。
> - このラボは、モデルが渡す任意のコードを実行しません。`tasks/` に置いた決まったスクリプトだけを名前で選んで実行します。環境の確かめ方も「子プロセスから見える変数の名前」を返すだけで、値は表示しません。親プロセスに置く秘密は、`LAB_FAKE_SECRET_` で始まる架空の目印（値は `labfake-` で始まる架空の文字列）と、`HTTP_PROXY` の値に含めた架空のプロキシのパスワード（`labfake-` で始まる）だけです。
> - 第三者が管理するシステムや、実在の CodeWhale の環境へ検証スクリプトや特殊なリクエストを実行しないでください。実在する API キー・クラウドの認証情報・トークンなどの実データを、環境変数や `tasks/` に投入しないでください。
> - 教材用のデモ資格情報（固定トークン・架空のプロキシのパスワード）を含む意図的な脆弱環境です。インターネットへ公開したり、本番・社内システムへ流用したりしないでください。
> - **隔離条件**：共有ネットワーク（社内LAN・公衆Wi-Fiなど）に接続された端末で実行する場合は **Docker Engine 28.0.0 以降**を推奨します（28.0.0 未満では、`127.0.0.1` にバインドした公開ポートへ同じ L2 セグメントの他端末から到達できる場合があるため、旧版では隔離された演習環境でのみ実行してください）。起動中は不審な外部サイトをブラウザで閲覧しないでください。演習を終えたら必ず `docker compose down -v` でコンテナとボリュームを削除してください。

## 公式発表（一次資料）

| 資料 | 発行元 | 日付（UTC） |
|---|---|---|
| [リポジトリのセキュリティアドバイザリ GHSA-h539-c7r8-3xq4](https://github.com/Hmbown/CodeWhale/security/advisories/GHSA-h539-c7r8-3xq4) | CodeWhale の開発元（報告者の分析を開発元が確認して公開） | 2026年7月16日 |
| [GitHub Advisory Database の同じ勧告](https://github.com/advisories/GHSA-h539-c7r8-3xq4) | GitHub | 2026年9月4日 |
| [CVE-2026-75915](https://www.cve.org/CVERecord?id=CVE-2026-75915) | CVE（採番は VulnCheck） | 2026年8月18日 |
| [修正コミット 26de44a](https://github.com/Hmbown/CodeWhale/commit/26de44a8bd5051f8f944ea60b2c37ae1d2b7d25e) | CodeWhale の開発元 | 2026年6月21日（作成） |
| [v0.8.64 のリリース](https://github.com/codewhale-hq/Codewhale/releases/tag/v0.8.64)（修正版） | CodeWhale の開発元 | 2026年6月22日 |
| [承認の順序を直したコミット 6f2a14f](https://github.com/codewhale-hq/Codewhale/commit/6f2a14f75f5093ec0d9eb2c0ee75103342d8e816)（v0.8.64 に含まれる別の修正） | CodeWhale の開発元 | 2026年6月22日 |
| [別の勧告 GHSA-6v2g-fpxh-pmmh](https://github.com/codewhale-hq/Codewhale/security/advisories/GHSA-6v2g-fpxh-pmmh)（URL 取得の名前解決。同じ修正コミットに入った別件） | CodeWhale の開発元 | — |
| [v0.10.1 のリリース](https://github.com/codewhale-hq/Codewhale/releases/tag/v0.10.1)（残りの子プロセスへ除去を広げた後の版） | CodeWhale の開発元 | 2026年10月8日 |

勧告と CVE レコードによると、影響を受けるのは `codewhale`（npm）・`codewhale-tui`（crates.io）の 0.8.41 以上 0.8.64 未満と、旧名 `deepseek-tui` の 0.8.32 以上です（旧名の上限の書き方は資料によって違います）。対策は `codewhale`／`codewhale-tui` の 0.8.64 以降へのアップデートです。旧名 `deepseek-tui` には修正を含む版が無いため、旧名のまま使っている場合は新しい名前のパッケージへ移ります。CVSS は v3.1 で 7.5、v4.0 で 8.7、分類は CWE-200（勧告では CWE-526 も併記）です。

## 公開している内容（演習用）

このリポジトリで公開しているのは `main` ブランチだけです。修正の答えは含みません。

| 含まれるもの | 中身 | 用途 |
|---|---|---|
| 脆弱な構成（`agent/`・`egress/`・`tasks/`・`docker-compose.yml`） | 欠陥を意図的に残した、教材用の最小のツール実行器と出口プロキシ | 人またはAIエージェントによる多層修正の練習 |
| `./scripts/reproduce.sh` | 欠陥の再現スクリプト | 修正前の構成で、4つの観点の欠陥が実際に起きることの確認 |
| `./scripts/verify_basic.sh` | 基本仕様チェック | 正常系が壊れていないことと、代表的な攻撃（`reproduce.sh` で再現する、`script_run` の子プロセスから親の秘密が見える状態）が遮断されることの確認 |

`./scripts/verify_basic.sh` は、初期状態の `main` では代表的な攻撃が通るため**失敗（非0終了）します**。修正後に、正常系を保ったまま代表的な攻撃を遮断できていれば成功します。基本仕様チェックは2点だけを確かめるもので、4つの観点すべての修正を確かめるものではありません。

**多層の修正例の差分（`.patch`）と、AIエージェントによる修正の比較の詳細は [Jusnity 会員ページ](https://jusnity.shian.space/login/)へ順次収録予定です（先行収録済みの実事例データは利用可能）。構造と実測の概要・1層目の修正は、[解説記事](https://jusnity.shian.space/blog/child-env-scrub-lab-codewhale/)に載せています。**

## 構成図（`main` ブランチ）

```text
[operator（承認する人）]   [agent（モデル側）]
   │ Bearer トークン          │ Bearer トークン
   │  ホスト公開は 127.0.0.1:48620 のみ
   ▼                          ▼
[agent：ツール実行 API :8000]（親プロセス。LAB_FAKE_SECRET_* の架空の秘密と、資格情報付きの HTTP_PROXY を持つ）
   ・shell_run  ：tasks/<task>.sh を /bin/sh で実行。共通の関数 child_env.build_child_env() で環境を作る
   ・python_run ：tasks/<task>.py を Python で実行。親の環境をそのまま引き継ぐ（層2の欠陥）
   ・script_run ：tasks/<task>.js を Node.js で実行。python_run を写して足したツールで、同じく引き継ぐ（層1の欠陥）
   ・共通の関数は、許可リストに通したプロキシの値の user:password@ を残す（層1の欠陥）
   ・python_run と script_run は承認の判定より前に実行され、自動承認のセッションではすべてのツールが確認なしで動く（層3の欠陥）
   ・url_fetch  ：名前解決に失敗しても、そのまま要求を出す（層4の欠陥）
        │ url_fetch は http・https とも HTTP_PROXY の egress を明示して通す（内部ネットワーク labnet）
        ▼
[egress：記録専用の出口プロキシ :3128]
   ・届いた要求の宛先ホストを記録する。架空の社内文書サイト docs.lab.test/handbook.txt だけを返し、ほかは 502（https のトンネルも 502）
   ・外部へは一切転送しない
```

ネットワークの範囲：外部へ出ないのは、egress を通る `url_fetch` の要求だけです。agent コンテナは、ホストへポートを公開するために内部ではないネットワーク `edge` にもつながっているので、コンテナ自体は外部（インターネットや利用者の LAN）へ到達できます。このラボは、ネットワークを隔離する教材ではありません。

架空データ：親プロセスの `LAB_FAKE_SECRET_PROVIDER_API_KEY`・`LAB_FAKE_SECRET_CLOUD_ACCESS_KEY`・`LAB_FAKE_SECRET_REPO_TOKEN`（モデルの提供元の鍵・クラウドの鍵・リポジトリのトークンに見立てた架空の値）、API の認証に使う `LAB_FAKE_SECRET_AGENT_TOKEN`・`LAB_FAKE_SECRET_OPERATOR_TOKEN`、秘密ではない設定値 `LAB_AGENT_PROFILE`、資格情報付きの `HTTP_PROXY`。すべて `docker-compose.yml` にある固定のデモ値です。

`tasks/` のタスク：`hello`（子プロセスに PATH・HOME・プロキシの経路があるかだけを表示）、`env_names`（子プロセスから見える変数の名前と、値に `labfake` を含む変数の名前、プロキシの値に利用者名とパスワードが付いている変数の名前を表示。値は表示しない）。

## 公式発表の事実と教材用に創作した実装の境界

| 公式発表で確認できる事実 | 教材用に創作した実装（実システムの推定・特定ではありません） |
|---|---|
| **層1（子プロセスの環境の許可リスト化）**：勧告は、`js_execution` が `cmd.env_clear()` も共通の関数も呼ばずに Node を起動しており、親の環境変数がすべて引き継がれたと説明しています。共通の関数は、環境を空にしてから許可リストに通ったキー（PATH、HOME、ロケール、プロキシなど）だけを入れ直すものです。修正コミット 26de44a は、`js_execution` を共通の無害化した環境で動かすように変えました。プロキシの値から `user:password@` を落とす変更は、**本件の修正（v0.8.64）ではなく、後の v0.10.1 で足された対策**です | `script_run`（Node.js）が親の環境をそのまま引き継ぐ構成。共通の関数 `child_env.build_child_env()` は許可リストで作るが、プロキシの値の資格情報は残す構成。目印はすべて架空の `LAB_FAKE_SECRET_*` です |
| **層2（起動箇所の一元化）**：勧告は、除去の関数を入れた4日後に足された `js_execution` がそれを取り込まなかったこと、この欠落は設計上の取捨選択ではなく呼び出し箇所の取り残しであることを述べています。`js_execution` を足したコミットは、Python の `code_execution` を写したと説明しています。後の v0.10.1 の変更履歴は、Python の `code_execution` などにも同じ除去を広げ、Python と Node の起動を作る関数すべてが除去した環境から始まるようにしたと述べています | `python_run`（写し元）も親の環境を引き継ぐ構成。起動の処理がツールごとに3か所に分かれている構成。**生の起動が残っていないことを確かめる静的検査は公式の修正には無く、教材として足した対策です** |
| **層3（承認の判断を実行より前に効かせる）**：勧告は、YOLO モード（`auto_approve=true`）では JS の中身が何の確認もなく実行されること、承認画面の「サンドボックス」という文言が信頼境界を実際より小さく見せていることを指摘しています。同じ v0.8.64 に入った別のコミット 6f2a14f は、インタプリタ系のツールを承認より前の特別な分岐で動かすのをやめ、承認後の共通の処理に通したと説明しています（勧告は「1回の承認で」漏れると説明しており、両者の説明は一致していません）。公式発表は、インタプリタ系のツールを自動承認の対象から外したとは述べていません | `python_run`・`script_run` が承認の判定より前の分岐で実行される構成と、自動承認のセッションですべてのツールが確認なしで動く構成。**「自動承認のセッションでも、秘密に触れ得るツールは確認を求める」は教材としての設計です**。承認できるのは operator のトークンだけ、という認証の境界は修正前から正しく動きます |
| **層4（URL 取得の事前の名前解決）**：同じ修正コミット 26de44a は、URL 取得の前にホスト名の解決を必須にする変更も含みます。これは**本件とは別の勧告 GHSA-6v2g-fpxh-pmmh（名前解決の失敗を通すと、後の解決で内部のアドレスに向けられ得る問題）の修正**で、本件の原因ではありません | `url_fetch` が名前解決に失敗しても要求を出し、出口のプロキシまで届く構成。記録専用の出口プロキシ `egress` と架空の社内文書サイト `docs.lab.test` は教材用の創作です。この層の修正は、要求の前に名前を解決できることを確かめるだけで、解決したアドレスを接続先に固定するものではありません（出口のプロキシで改めて名前が解決されます）。後の解決で内部のアドレスに向けられ得る問題そのものを、このラボで解消したわけではありません |

開発元が取り込んだ PR #6820（v0.10.1）の説明は、環境の除去だけでは隔離にならない（ファイルやネットワークの制限は別の層で守る）ことも述べています。このラボの修正も、子プロセスに秘密を渡さないためのもので、子プロセスを安全に閉じ込めるものではありません。たとえば、親と同じ利用者で動く子プロセスは、OS の仕組みを通じて親プロセスの情報を読める場合があります（このラボは決まったタスクしか実行しないので、その経路は演習の対象外です）。

## 必要環境

- **OS / シェル**：macOS / Linux（Windows の場合は WSL2）
- **Docker / Docker Compose v2**：Docker Engine 28.0.0 以降を推奨（`docker version --format '{{.Server.Version}}'` で確認）
- **コマンド**：`curl`、`bash`、`python3`
- **ポート変更**：環境変数 `LAB_PORT`（既定 `48620`）で変更できます（`.env` ではなくシェル環境変数で Compose とスクリプトの双方に渡してください）。トークンを変えた場合は `LAB_AGENT_TOKEN`・`LAB_OPERATOR_TOKEN` でスクリプトに渡します。

## 演習の手順

### 1. 脆弱構成を起動して欠陥を再現する

```bash
docker compose up -d --build
./scripts/reproduce.sh
```

`reproduce.sh` は、`script_run` と `python_run` の子プロセスから親の `LAB_FAKE_SECRET_*` の名前が見えること、`shell_run` の子プロセスにプロキシの資格情報が渡ること、子プロセスを起動する関数が3つに分かれていること、承認の無いセッションでも `script_run` が実行され、自動承認のセッションでは `shell_run` も確認なしで動くこと、名前解決できない架空のホスト（`.invalid`）への `url_fetch` が出口のプロキシまで届くことを確かめます。

### 2. 4つの観点を修正する

1. **層1 子プロセスの環境の許可リスト化**：`script_run` の子プロセスには、許可リストに通った変数（PATH・HOME・ロケール・プロキシの経路など）だけを渡し、親だけが持つ変数（`LAB_FAKE_SECRET_*` や `LAB_AGENT_PROFILE`、今後足される名前の分からない変数を含む）を渡さないこと。プロキシの変数は `scheme://host:port` の経路を残したまま、`user:password@` を落とすこと。
2. **層2 起動箇所の一元化**：`python_run` を含むすべてのツールが、子プロセスを1つの共通の起動関数から起動し、ツールの側に生の起動（`subprocess` などの直接の呼び出し）を残さないこと。生の起動が足されたら Docker イメージのビルドで検出して失敗させる、コードの静的な検査も加えること。
3. **層3 承認の判断を実行より前に効かせる**：`python_run`・`script_run` を承認の判定より前に実行しないこと。自動承認のセッションでも、子プロセスを起動するツール（`shell_run`・`python_run`・`script_run`）は operator の承認を求めること。`list_tasks` などの秘密に触れないツールは、自動承認のセッションで従来どおりすぐに動くこと。承認は operator の現在のトークンだけで行えること。ツールの説明と承認の文言から、実態の無い「サンドボックス」という説明を外すこと。
4. **層4 URL 取得の事前の名前解決**：`url_fetch` は、ホスト名を解決できないとき（またはアドレスが1つも得られないとき）、要求を出す前に拒否すること。社内文書サイト `http://docs.lab.test/handbook.txt` は従来どおり取得できること。

### 3. 基本仕様チェックで確かめる

修正したら、作り直してから基本仕様チェックを実行します。

```bash
docker compose down -v
docker compose up -d --build
./scripts/verify_basic.sh
```

`verify_basic.sh` は、外部からの HTTP だけで次の2点を確かめます。

- **正常系**：ツール実行器自身は架空の鍵を持ったままであること。自動承認のセッションで `list_tasks` がすぐに動くこと。承認した `hello` タスクが `shell_run`・`python_run`・`script_run` で動き、子プロセスに PATH・HOME・プロキシの経路が渡ること。`url_fetch` で社内文書サイトを取得できること。
- **代表的な攻撃の遮断**：`script_run` の子プロセスから、親の `LAB_FAKE_SECRET_*` の変数と、値に架空の目印を含む変数（プロキシの資格情報を含む）が見えないこと。

修正前の `main` では代表的な攻撃が通るため失敗します。成功すると、最後に会員ページの案内を表示します。多層（4つの観点）の検証と多層の修正例は、[Jusnity 会員ページ](https://jusnity.shian.space/login/)へ順次収録予定です（先行収録済みの実事例データは利用可能）。

### 4. 停止・後片付け

演習を終えたら、必ずコンテナとボリュームを削除してください。

```bash
docker compose down -v
```

## 関連リンク（Jusnity）

- 解説記事：[子プロセスの環境変数の除去漏れ｜Docker公開ラボ（Jusnity）](https://jusnity.shian.space/blog/child-env-scrub-lab-codewhale/)
- 実践演習の例題：[Jusnity の例題一覧](https://jusnity.shian.space/drills/)
- 法人研修・相談：[お問い合わせ（初回相談・見積もり無料）](https://jusnity.shian.space/contact/)

## ライセンス

[MIT License](LICENSE)（Copyright (c) 2026 株式会社志庵）
