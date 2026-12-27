# mayor2026 - Workspace Rules

## 新增或修改監看帳號（`data/sources/watchlist_accounts.csv`）

1. **穩定 ID**：`account_id` 是抓取狀態、頭貼快取、貼文 `source_id` 的 join key；`candidate_id`
   決定候選人頁 URL（`/<city>/<candidate_id>/`、`/source/<candidate_id>/`）。不要因排序或插入列重編。
2. **信心欄位必填**：每列都要有 `account_role`（campaign/personal/incumbent/party/affiliated）與
   `verification`（first_party/cross_ref/unverified），佐證寫進 `evidence` 欄。查證過程記錄在
   `data/sources/candidate-accounts-research-*.md`。
3. **停用而非刪除**：帳號失效時把 `active` 設為 false，保留該列作為歷史紀錄。

## RSSHub 路由（rss.observe.tw）

- Instagram 一律用 V2 web-API 路由 `/instagram/2/user/:key`（實例只配置 IG_COOKIE；V1 私有 API
  路由需要帳密、基於帳號安全刻意停用）。
- Threads 是 `/threads/:user`，不是 `/threads/user/:user`。
- 抓取失敗時先看 `state/social_fetch_state.json` 的 `last_error` 或 `/status/` 頁——
  rsshub_fetcher 會解析 RSSHub 錯誤頁裡的真正錯誤訊息（如 ConfigNotFoundError），不要只看 503。

## 建置與驗證

1. 離線驗證：`python3 -m unittest discover -s tests -v`。`run_pipeline.py --skip-watch` 仍會同步資料分支、補做 AI 分類與回寫資料，不是唯讀 dry run；不要對正式資料使用 `--no-lock`。
2. 驗證：pipeline 會自動跑 `check_source_coverage.py` 與 `validate_public_outputs.py`；
   驗證失敗不得發佈。
3. 執行狀態看 `site/api/pipeline-runtime.json` 或 `/status/` 頁。

## 封存與部署

- 正式站已封存，由 Cloudflare Pages 提供靜態檔案。抓取與發布排程已停止。
- 驗證方式見[封存狀態與驗證](../deploy/github-pages.md)。不要為驗證啟用排程、執行管線或發布至 `gh-pages`。
- `main` 保存原始碼與人工維護來源。生成的頁面、API、RSS 及 sitemap 不提交至 `main`。

## 資料保存原則

`data/feeds/social_feed_inbox.jsonl` 與 `social_candidates.jsonl` 由獨立的 `data` 分支保存——候選人刪文
本身就是需要留存的紀錄。只能 append，不要改寫歷史列。
