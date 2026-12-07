# PoE2 練功導覽覆蓋層（原型）

《流亡黯道 2》劇情練功用的**唯讀**即時導覽。它只讀取遊戲的 `Client.txt` 記錄檔來判斷你目前在哪個區域，然後用一個置頂、半透明、滑鼠可穿透的小視窗顯示：

- 這個區域要做什麼（主線目標、選做獎勵、下一站）
- 進入城鎮時，這個進度該做的事（交任務、找哪個 NPC、下一個目的地）
- 區域提示（找路線索、頭目、永久獎勵）
- 可選的職業提示層（寶石／技能建議），與共用主線分開

**它不會**對遊戲送出任何按鍵或滑鼠輸入、不讀記憶體、不修改客戶端、不截圖、不連網。

## 安裝與執行（Windows）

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
- 中途開始：`--start-area G2_6` 從泰坦之谷的步驟開始；或進入該區後選「跳到目前區域的步驟」。
- 職業提示：`--class monk`（可用：monk、ranger、sorceress、mercenary、warrior、witch）。

進度、視窗位置與職業選擇會存到 `%APPDATA%\poe2-leveling-overlay\settings.json`。

## 不開遊戲試玩（重播模式）

```bat
python -m poe2_overlay --replay samples\act1-act2-zh-tw.log --speed 60 --class monk
python -m poe2_overlay --replay samples\act1-act2-en.log --headless --interval 0
```

模擬遊戲即時寫入記錄檔（測試真正的監看路徑）：

```bat
python tools\simulate_client_log.py samples\act1-act2-zh-tw.log %TEMP%\Client.txt --speed 60
python -m poe2_overlay --log %TEMP%\Client.txt
```

重播模式使用獨立的設定檔（`replay.json`），不會動到正式進度。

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

## 資料格式

所有內容都在 `data/`，用一般文字編輯器就能修改：

| 檔案 | 內容 |
| --- | --- |
| `data/zones.json` | 區域 ID → 章節、中英文名稱、是否城鎮、區域等級、區域提示、城鎮 NPC |
| `data/route.json` | 依序排列的路線步驟：區域、標題、待辦、選做、下一站 |
| `data/classes/*.json` | 職業提示層：以步驟 ID（如 `a1-05`）或 `area:G1_4` 為鍵 |

同一個城鎮在路線中會出現多次（例如皆伐營地有 8 個步驟），每次顯示該進度該做的事。路線游標只會往前找：一般區域最多往前看 8 步，城鎮只看下一步，避免回城賣東西時跳過步驟。

修改後執行 `python -m poe2_overlay --validate` 檢查資料是否一致。

## 開發

```bash
pip install -r requirements-dev.txt
python -m pytest -q
python tools/make_sample_log.py   # 重新產生 samples/
```

## 目前涵蓋範圍

- 第 1 章：完整主線（28 步）＋主要選做獎勵
- 第 2 章：完整主線（24 步）
- 第 3 章之後：尚未建立
- 職業提示：6 個職業的第 1 章重點（武僧較完整）

路線依 0.5.x 版本整理。**1.0 版於 2026-12-11 上線**（新增第 5、6 章並調整前期內容），上線後需要複查。

資料來源與授權請見 [CREDITS.md](CREDITS.md)。
