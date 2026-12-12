# PoE2 練功導覽覆蓋層

## Windows 安裝與自動更新

1. 從 [GitHub Releases](https://github.com/Herta83Love/Poe2-route/releases/latest/download/PoE2RouteSetup.exe) 下載 **PoE2RouteSetup.exe**（Windows 10/11 x64），雙擊安裝。不必另外裝 Python 或 Git，也不需管理員權限。
2. 若先前用手動安裝版，先從舊版系統匣選「結束」，之後改用新的 **PoE2 Route Overlay** 捷徑。共用的外觀設定與進度會保留。第一次開啟找不到遊戲記錄時，選擇遊戲資料夾下的 `logs\\Client.txt`。
3. 每次更新 `main`，GitHub Actions 通過測試後發布新安裝檔。安裝版啟動後及每 6 小時檢查 GitHub Releases；只接收此專案較新的正式版本，核對 GitHub 提供的 SHA-256，並在你從系統匣結束導航後背景安裝。下一次打開就是新版。可在系統匣取消勾選「自動更新」。
4. 更新不會重啟遊戲、修改遊戲資料、上傳 Client.txt 或重置跑章進度。便攜 ZIP 不自動更新。現有版本未做 Windows Authenticode 簽署，Windows 可能提示未知發行者；只從上述正式連結下載。


《流亡黯道 2》劇情練功用的**唯讀**即時導覽。它只讀取遊戲的 `Client.txt` 記錄檔來判斷你目前在哪個區域，然後用一個置頂、半透明、滑鼠可穿透的小視窗顯示：

- 這個區域要做什麼（主線目標、選做獎勵、下一站）
- 進入城鎮時，這個進度該做的事（交任務、找哪個 NPC、下一個目的地）
- 區域提示（找路線索、頭目、永久獎勵）
- 可選的職業提示層（寶石／技能建議），與共用主線分開
- 區域地圖卡：本區頭目、任務物品位置、地形提示與一張簡單示意圖（**典型佈局參考**，不是本次的實際地圖）

**它不會**對遊戲送出任何按鍵或滑鼠輸入、不讀記憶體、不修改客戶端、不截圖、不連網。

## 下載執行檔（Windows，免安裝 Python）

到 GitHub 的 **Actions → Build Windows exe** 打開最新一次成功的建置，下載 `PoE2LevelingOverlay-windows` artifact，解壓縮後執行 `PoE2LevelingOverlay.exe`。

- 第一次執行如果找不到 `Client.txt`，會跳出視窗讓你選擇檔案（只讀取，不修改）。
- 資料夾裡的 `data\` 是可編輯的路線資料；存在時會優先於 exe 內建的版本，改路線不必重新打包。
- 單一檔案 exe 未經簽章，Windows SmartScreen 可能會警告，選「其他資訊 → 仍要執行」。
- 命令列參數與 Python 版相同，例如 `PoE2LevelingOverlay.exe --unlocked`。

### 自己打包

```bat
pip install -r requirements-build.txt
python tools\build_exe.py
```

輸出在 `dist\PoE2LevelingOverlay\`（exe＋data＋samples＋說明），另有同內容的 `dist\PoE2LevelingOverlay.zip`。打包前會先跑 `--validate`，資料有錯就不會打包。

## 用 Python 執行

需要 Python 3.10 以上。

```bat
pip install -r requirements.txt
python -m poe2_overlay
```

程式會自動尋找常見安裝路徑的 `Client.txt`。找不到時請指定：

```bat
python -m poe2_overlay --log "C:\Program Files (x86)\Grinding Gear Games\Path of Exile 2\logs\Client.txt"
```

Steam 版通常在 `C:\Program Files (x86)\Steam\steamapps\common\Path of Exile 2\logs\Client.txt`。

遊戲請使用「無邊框視窗」模式，獨佔全螢幕時任何覆蓋層都無法顯示在遊戲上方。

### 操作

- 預設為**鎖定**（滑鼠穿透），不會擋到遊戲操作，也不會搶走焦點。
- 系統匣圖示右鍵選單：鎖定／解鎖、上一步／下一步、跳到目前區域的步驟、重設進度、職業提示、透明度、結束。
- 解鎖後可直接拖曳視窗，右鍵也能開同一個選單。
- 啟動時加 `--unlocked` 可以直接以解鎖狀態開啟。
- 中途開始：`--start-area G2_6` 從該區域的第一個步驟開始，`--start-step a4-21` 從指定步驟開始；或進入該區後選「跳到目前區域的步驟」。
- 職業提示：`--class monk`（可用：monk、ranger、sorceress、mercenary、warrior、witch）。
- 區域地圖卡：選單「區域地圖卡（典型佈局參考）」可切換展開／收合／隱藏；解鎖時卡片標題旁的「收合／展開」也能直接點。啟動參數 `--map-card expanded|collapsed|hidden`。

進度、視窗位置與職業選擇會存到 `%APPDATA%\poe2-leveling-overlay\settings.json`。

## 不開遊戲試玩（重播模式）

```bat
python -m poe2_overlay --replay samples\campaign-zh-tw.log --speed 60 --class monk
python -m poe2_overlay --replay samples\campaign-en.log --headless --interval 0
```

模擬遊戲即時寫入記錄檔（測試真正的監看路徑）：

```bat
python tools\simulate_client_log.py samples\campaign-zh-tw.log %TEMP%\Client.txt --speed 60
python -m poe2_overlay --log %TEMP%\Client.txt
```

重播模式使用獨立的設定檔（`replay.json`），不會動到正式進度。

## 區域地圖卡

進入區域時，主線待辦下方會出現該區的參考卡：

- **頭目**：名稱、在哪個區域、通常在佈局中的位置、場地描述（選打頭目會標「選打」）
- **任務物品**：通常的擺放位置或在哪個子區域
- **地形提示**：區域形狀、出口／傳送點通常相對入口的位置
- **示意圖**：方塊＝入口、菱形＝出口、╳ 圓＝頭目、星形＝任務物品、圈＝傳送點、小點＝岔路或地標

PoE2 每次進入區域地形都會重新隨機產生，所以這張卡是**事先手工整理的靜態資料**，描述「通常」的情況，不是本次實際地圖，也不能取代遊戲內小地圖。示意圖的橫軸是「離入口的相對路程」（越右越遠），**不代表東南西北**；上下位置只是用來分開岔路。間歇區域的佈局是固定的，標籤裡才會寫方位。

標「（未驗證）」的內容只有單一攻略文字支持或是推估；沒有標記的內容有遊戲資料（poe2db 區域頁／佈局拓樸、Exile-UI 佈局圖）或兩個以上來源互相印證。每一筆都記錄了來源，見 `data/zone_maps.json` 的 `src` 欄位與 [CREDITS.md](CREDITS.md)。

地圖卡完全離線：不讀記憶體、除了 `Client.txt` 之外不讀任何遊戲檔案、不截圖、不送出任何輸入。

## 如何偵測區域

PoE2 每次載入區域時會寫入：

```
2026/12/07 20:01:30 18090118 6ec9d286 [DEBUG Client 7048] Generating level 1 area "G1_1" with seed 3589583795
2026/12/07 20:01:30 18090200 e6b58de7 [INFO Client 7048] [SCENE] Set Source [The Riverbank]
2026/12/07 20:01:31 18091257 ee8d7ee9 [INFO Client 7048] : You have entered The Riverbank.
```

- 主要依據是 `Generating level ... area "G1_1"` 的**內部區域 ID**，與客戶端語言無關，所以繁體中文客戶端也能用。
- 如果某次沒有這行，才退回用 `Set Source [...]` 或「You have entered」的區域名稱（中英文名稱都有對照表）。
- `: 角色名 (職業) is now level N` 用來顯示角色等級；有隊友加入區域時會避免誤認隊友的升級訊息。

## 市場觀察（實驗版）

系統匣選單可開啟「市場觀察」，匯入本機行情後查看歷史賽季訊號；它不會操作遊戲或交易。[資料格式、行情更新與回測](MARKET.md)

## 資料格式

所有內容都在 `data/`，用一般文字編輯器就能修改：

| 檔案 | 內容 |
| --- | --- |
| `data/zones.json` | 區域 ID → 章節、中英文名稱、是否城鎮、區域等級、區域提示、城鎮 NPC |
| `data/route.json` | 依序排列的路線步驟：區域、標題、待辦、選做、下一站 |
| `data/classes/*.json` | 職業提示層：以步驟 ID（如 `a1-05`）或 `area:G1_4` 為鍵 |
| `data/zone_maps.json` | 區域地圖卡：`bosses`、`quest_items`、`layout_tips`、`diagram`（節點 `kind`：entrance／exit／waypoint／boss／boss_optional／quest／poi，`x`／`y` 為 0–100），每筆都要有 `src` 與 `verified` |

同一個城鎮在路線中會出現多次（例如皆伐營地有 8 個步驟），每次顯示該進度該做的事。路線游標只會往前找：一般區域最多往前看 8 步，城鎮只看下一步，避免回城賣東西時跳過步驟。

修改後執行 `python -m poe2_overlay --validate` 檢查資料是否一致（地圖卡也會檢查：來源鍵、節點種類、座標範圍、入口節點、連線），並列出地圖卡涵蓋率。

外部 `data\` 資料夾裡如果沒有 `zone_maps.json`，會自動使用 exe 內建的版本，舊的自訂資料夾不必補檔案。

## 開發

```bash
pip install -r requirements-dev.txt
python -m pytest -q
python tools/make_sample_log.py   # 重新產生 samples/
```

`.github/workflows/build-windows.yml` 會在 `windows-latest` 上檢查資料、跑測試、打包 exe、用 exe 重播完整劇情做煙霧測試，並上傳 artifact。

## 目前涵蓋範圍

0.5.x 劇情的完整主線，共 138 步、99 個區域：

| 段落 | 步驟 | 區域 |
| --- | --- | --- |
| 第 1 章 | 28 | 河岸 → 奧格姆宅第 |
| 第 2 章 | 24 | 瓦斯提里郊區 → 無畏隊 |
| 第 3 章 | 24 | 風沙沼澤 → 漆黑密室 |
| 第 4 章 | 24 | 金司馬區 → 部族之心 |
| 間歇 I／II／III | 36 | 依建議順序：瓦斯提里 → 庫萊亞山 → 瓦斯提里 → 奧格姆 |
| 終局入口 | 2 | 金司馬區 → 高地神塔庇護所 |

- 每一步都有主線待辦，重要的選做獎勵（天賦點、精魂、抗性、永久增益）列在「選做」。
- 職業提示：6 個職業的第 1 章重點（武僧較完整），目前不再擴充。
- 區域地圖卡：第 1–4 章與間歇所有 91 個非城鎮區域都有卡片，其中 75 張附示意圖；共 68 個頭目、45 個任務物品、150 條地形提示，338 筆中 112 筆標為未驗證（`--validate` 會印出最新數字）。

路線依 0.5.x 版本整理，資料檔有版本欄位。**1.0 版於 2026-12-11 上線**（新增第 5、6 章、間歇會被取代），上線後需要更新。

資料來源與授權請見 [CREDITS.md](CREDITS.md)。
