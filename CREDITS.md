# 資料來源

路線內容是重新以繁體中文撰寫，不是直接複製；以下是整理時參考的來源。

- **Exile-UI**（Lailloken，MIT License）的 PoE2 預設練功路線與區域 ID 表：
  `data/english/[leveltracker] default guide 2.json`、`[leveltracker] areas 2.json`
  https://github.com/Lailloken/Exile-UI
- **poe2db.tw（流亡2編年史）**：區域 ID、繁體中文區域／NPC／頭目名稱、第 1–4 章與間歇攻略文字
  https://poe2db.tw/tw/Act_1 、 https://poe2db.tw/tw/Act_2 、 https://poe2db.tw/tw/Act_3 、 https://poe2db.tw/tw/Act_4 、 https://poe2db.tw/tw/Interlude
- **Mobalytics 0.5 劇情檢查清單**：永久獎勵與選做寶石位置
  https://mobalytics.gg/poe-2/guides/0-5-campaign-checklist-stats-rewards-skillpoints-and-more
- 參考影片（武僧，第 1 章後半＋第 2 章前半）：https://www.youtube.com/watch?v=ZgCDORgDMps
- 職業提示：每個 `data/classes/*.json` 的 `sources` 欄位列出對應的配裝指南。

## 區域地圖卡（`data/zone_maps.json`）

地圖卡的每一筆頭目／任務物品／地形提示／示意圖都有 `src` 欄位，對應下列來源鍵；`verified: false` 的內容在介面上標「（未驗證）」。

| 來源鍵 | 來源 | 用途 |
| --- | --- | --- |
| `poe2db_zone` | poe2db.tw 各區域頁（例：https://poe2db.tw/tw/The_Riverbank ）的 Boss Fights／Connections | 頭目名稱（繁中官方譯名）、所在區域、相連區域 |
| `poe2db_topology` | poe2db.tw 各區域頁的佈局拓樸圖（遊戲資料，每個區域收錄的所有佈局變體） | 計算入口、頭目、出口在各變體中「離入口的相對路程」平均值，作為示意圖的橫軸 |
| `poe2db_guide` | poe2db.tw 第 1–4 章與間歇攻略文字 | 任務物品位置、找路提示（單一來源時標為未驗證） |
| `exileui_guide` | Exile-UI（Lailloken，MIT）`data/english/[leveltracker] default guide 2.json` | 找路提示與方位箭頭 |
| `exileui_layouts` | Exile-UI act-decoder 佈局圖 `img/GUI/act-decoder/zones 2/` | 第 4 章與間歇（poe2db 無拓樸）的佈局；只參考內容，未複製圖檔 |

兩個來源說法不一致時，兩種說法都寫進地形提示並標為未驗證（例：石祭壇在叢林遺跡或荒蕪之地、污垢女王與托爾·谷爾的位置）。

### 參考影片

以下影片在整理時列為參考，但建置環境無法連上 YouTube 取得字幕或畫面，**地圖卡沒有任何一筆以影片為來源**；之後若人工看片核對，可把對應項目改成已驗證並加上來源。

- IamPeter Game Channel《【POE2】武僧拓荒攻略全流程》系列（0.1 版，第 1–3 章＋殘酷難度）：
  EP1 https://www.youtube.com/watch?v=ZNSluXjKI1o 、EP2 https://www.youtube.com/watch?v=ZgCDORgDMps 、
  EP4 https://www.youtube.com/watch?v=EFbeUI61geA 、EP5 https://www.youtube.com/watch?v=LcdCpcISSCk 、
  EP6 https://www.youtube.com/watch?v=GJxKYIId10E 、EP7 https://www.youtube.com/watch?v=y69dOZn5YEQ 、
  EP8 https://www.youtube.com/watch?v=oloYYF_ooxI 、EP9 https://www.youtube.com/watch?v=ri4Pb3w9tXo 、
  EP10 https://www.youtube.com/watch?v=haKEqXFbxyA 、EP11 https://www.youtube.com/watch?v=zLrxHOYZT3s 、
  EP12 https://www.youtube.com/watch?v=-CmqY72vlus 、EP13 https://www.youtube.com/watch?v=L4KYTMM3Txc 、
  EP14 https://www.youtube.com/watch?v=UYQUZAaPCVU 、EP15 https://www.youtube.com/watch?v=sZb4tfsTCf0 、
  EP16 https://www.youtube.com/watch?v=MhEwc8kGd6M （找不到 EP3）
- Spud The King 0.5 完整劇情：https://www.youtube.com/watch?v=6iR6HEL2RqE 、https://www.youtube.com/watch?v=BGox5iBKy88 、
  https://www.youtube.com/watch?v=5xFsMQUcbUE 、https://www.youtube.com/watch?v=9XBOUyjTuvU
- CyclonDefinitiv 第 4 章：https://www.youtube.com/watch?v=Nw_lRFPCbcM
- Masterer Mitch 0.5.5 全間歇：https://www.youtube.com/watch?v=i0aL1SgKQLU
- Raxxanterax 第 1–4 章：https://www.youtube.com/watch?v=fB9wlyjrabI
- havoc616 0.3 第 1–4 章＋間歇：https://www.youtube.com/watch?v=h3a1VHRXy6I

Maxroll 劇情攻略頁（回傳 404）、Mobalytics 與 poe2wiki（回傳 403）在整理時無法讀取，因此也沒有作為地圖卡來源。

《流亡黯道 2》為 Grinding Gear Games 的商標；本專案與 GGG 無關。
