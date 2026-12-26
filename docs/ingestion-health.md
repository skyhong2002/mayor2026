# 抓取排程與來源健康

> 本文記錄封存前的機制。排程已停止，請依[唯讀檢查](../deploy/github-pages.md)確認封存狀態，無須啟動抓取或重建映像。

本機制參考 [Chumei](https://github.com/skyhong2002/chumei) 的
`scripts/source_status.py` 和 `scripts/ig_schedule.py`（參考版本 `2d1777d`）：
逐來源保存最近結果、失敗次數與下次到期時間，讓抓取與狀態頁共用同一份事實。

## 排程

封存前的主排程為臺灣時間每天 00、06、12、18 時。

- Instagram：依最近貼文間隔和沉寂時間選擇 12、24、48、72、168 小時頻率；每輪預設最多 12 個，較早到期者優先。`MAYOR_INSTAGRAM_BATCH_SIZE` 可調整上限，仍遵守原有節流、退避與預算。沒有日期的空回應先在 24 小時後再確認。來源不因久未發文自動停用。
- Instagram 401／429：該輪停止其餘 IG 請求，共用冷卻 24 小時；連續受限延長至 48、72 小時。到期自動重試，成功清除冷卻。Threads、X、Podcast 可繼續執行。
- 來源失敗：下次重試依連續失敗次數延後 6、12、24、48、72 小時，成功重設。RSS、YouTube、官網讀取同一份重試狀態。
- Facebook：維持既有月預算與批次計費方式。`--check` 同時回傳 `interval_hours`、`next_eligible_at`、`budget_exhausted`；配速等待屬正常，真正額度耗盡才標為受限制。整批失敗也會退避；回傳結果遺漏某來源時不宣稱該來源抓取成功。
- `--full-refresh` 只略過 IG 一般抓取間隔，仍遵守批次上限、失敗退避與共用冷卻。

Instagram 目前由 `instagram_public_fetcher.py` 使用免登入公開查詢，受全主機共用冷卻與請求間隔保護；
失敗來源可改用本專案 Apify 後備與月預算，詳細設定見 README。Threads、X 維持 RSSHub。
Facebook 與 Instagram 共用本專案 Apify 預算，但不使用其他專案的多人額度池。

### 舊版抓取映像

在 sky-server 更新或還原 `mayor2026-pipeline.service` 時，一併安裝 Dockerfile 與 systemd 補充設定：

```sh
sudo install -m 0644 deploy/sky-server/Dockerfile.pipeline /srv/mayor2026/Dockerfile.pipeline
sudo install -D -m 0644 deploy/sky-server/mayor2026-pipeline.service.d/10-build-image.conf \
  /etc/systemd/system/mayor2026-pipeline.service.d/10-build-image.conf
sudo systemctl daemon-reload
systemctl cat mayor2026-pipeline.service
```

每輪抓取啟動前，systemd 檢查本機的 `w1-mayor2026-pipeline:py314`。若映像遭清理，就先用 Dockerfile 重建再抓取。映像建置只讀取 Dockerfile，無需把正式資料目錄傳入 Docker。

## 寫入與重疊保護

`run_pipeline.py` 以持續存在的 `state/run_pipeline.lock` 搭配 `flock` 持有排他鎖。
活著的工作不會因執行時間超過四小時被接管；程序結束後作業系統會自動釋放鎖。
執行中的 pipeline 子程序會繼承鎖，避免 controller 意外結束時下一輪與尚在寫入的階段重疊。
`--lock-stale-minutes` 保留相容性，但不再強制接管活鎖。`--no-lock` 只供隔離測試使用。
鎖檔不應手動刪除；刪除會使不同程序鎖住不同 inode。首次更新應在舊版 pipeline 與其子程序均已結束時進行，
升級後亦會尊重舊版鎖內仍存活的 PID。

各 JSONL 的讀取、去重追加、缺欄補值與分類寫回共用持續存在的 `.jsonl.lock` sidecar。
新批次相同 ID 只保留第一筆；追加不重寫既有位元組，也不移除歷史重複列。
補值維持只填空欄的既有例外；分類寫回只合併衍生欄位，保留推論期間新追加的貼文及來源 metadata。
這些鎖適用同機本地檔案系統，不是跨主機協調。直接手改或從資料分支覆寫 JSONL 不屬於鎖定追加流程；
資料 restore 與手動維護仍應等待所有抓取程序結束。

## 狀態與資料

`state/social_fetch_state.json` 以檔案鎖和原子替換保存；保留既有 RSSHub 狀態，不需要清空。每次實際成功收錄後才記成功，零筆也會記錄筆數，讓「沒有內容」與「請求失敗」分開判斷。錯誤文字遮蔽 token、cookie 等欄位。

`/status/` 保留既有統計、元件卡片、平台表與錯誤紀錄的資訊；頁面由 `scripts/render/status.py` 讀取 `/api/status.json` 產生。
逐來源紀錄由 `/api/status.json` v2 提供：

- 最近嘗試、最近成功、回傳筆數、抓取方式。
- 下次可執行時間與下一個六小時排程時間；時間是估計，仍受批次上限和浮動預算影響。
- 現行錯誤與連續失敗次数；成功後解除，不以超過 24 小時作為恢復依據。
- 最近七天的錯誤歷史，已成功恢復的事件有標示。
- 完整來源資料，包含可抓取、需注意、停用／僅連結狀態。2026-09 全站重製依 Chumei 狀態頁在 `/status/` 加入逐來源表與前端狀態／平台篩選、搜尋，原有四個區塊（統計、元件卡片、平台表、錯誤紀錄）的資訊全部保留。
- 抓取狀態和最新內容時間分開。舊 inbox 的時間標為「歷史收錄」，不冒充已知的排程執行時間。

API 來源資料包含 watchlist 中既有停用列，但不自動重啟。停用列保留既有查證紀錄，不能據此假定該帳號現在仍無效。賴瑞隆 OEN 募款頁以 `NO_FEED_REASON` 明確列為僅連結，不再計入文章抓取覆蓋。

封存前，主排程逾期門檻為 8 小時（6 小時週期加 2 小時寬限）。封存後不再適用。
公開頁是靜態快照，`overall` 只反映 `generatedAt` 當時的狀態。

### 擷取的 pipeline 執行紀錄

`site/api/pipeline-runtime.json` v1 是執行程序在來源目錄寫入的狀態；公開的
`/api/pipeline-runtime.json` 是發布時複製的歷史紀錄，不會在該輪完成後持續更新。
`/status/` 的執行紀錄更早在產生頁面時擷取，因此 HTML 與 JSON 的步驟、心跳可能不同。
`currentStep`、`heartbeatAt`、步驟結果與狀態都應解讀為各自擷取時的事實。
公開副本的 `running` 不代表目前仍有程序執行，也不能因紀錄變舊就改判為完成。

整輪狀態會保持 `running`，直到所有要求的資料與網站發布程序成功返回，才在來源目錄寫入最終 `ok`。
本機發布會先複製網站再切換 `current`，所以成功發布的快照仍可能記錄發布步驟正在執行；
後續失敗也不會回寫已啟用的快照。若切換後的清理或另一個發布目標失敗，來源狀態會是 `failed`，
但目前連結可能已切換。GitHub Pages 發布程序成功返回也不等於遠端託管部署已完成。
保留原始失敗、延後與選用步驟失敗紀錄，不為了讓歷史快照顯示完成而重寫發布內容。

## 驗證

```sh
python3 -m unittest discover -s tests -v
```

公開站請依[封存狀態與驗證](../deploy/github-pages.md)進行唯讀檢查。保留原有錯誤與成功時間，不執行抓取或發布。
