"""Market window reads a user-selected local CSV only."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QDialog, QFileDialog, QLabel, QInputDialog, QMessageBox, QPushButton, QVBoxLayout, QPlainTextEdit

from .public_stash import from_tab, load_public_csv
from .holdings import load_holdings, suggest
from .market import Market, load_csv


class MarketWindow(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("PoE2 市場觀察")
        self.resize(730, 420)
        self.path = None
        self.stash_path = None
        self.public_scope = None
        self.signature = None
        self.alerted = set()
        self.new_summary = None
        box = QVBoxLayout(self)
        caption = QLabel("歷史訊號不是保證。只讀取本機 CSV，不會操作交易。")
        box.addWidget(caption)
        button = QPushButton("選擇行情 CSV")
        button.clicked.connect(self.choose)
        box.addWidget(button)
        stash_button = QPushButton('選擇持倉 CSV（選用）')
        stash_button.clicked.connect(self.choose_stash)
        box.addWidget(stash_button)
        public_button = QPushButton('匯入公開倉庫分頁')
        public_button.clicked.connect(self.choose_public)
        box.addWidget(public_button)
        self.body = QPlainTextEdit()
        self.body.setReadOnly(True)
        box.addWidget(self.body)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(15_000)

    def choose(self):
        name, _ = QFileDialog.getOpenFileName(self, "選擇市場行情", "", "CSV (*.csv)")
        if name:
            self.path = Path(name)
            self.signature = None
            self.refresh()

    def choose_stash(self):
        name, _ = QFileDialog.getOpenFileName(self, '選擇本機持倉', '', 'CSV (*.csv)')
        if name:
            self.stash_path = Path(name)
            self.public_scope = None
            self.signature = None
            self.refresh()

    def choose_public(self):
        if self.path is None:
            QMessageBox.information(self, '公開倉庫', '請先選擇市場行情 CSV。')
            return
        name, _ = QFileDialog.getOpenFileName(self, '選擇公開倉庫匯出檔', '', 'CSV (*.csv)')
        if not name:
            return
        path = Path(name)
        try:
            rows = load_public_csv(path)
            quotes = Market(load_csv(self.path)).latest()
            scopes = sorted({(q.league, q.unit) for q in quotes})
            if not scopes:
                raise ValueError('行情檔沒有可用報價。')
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, '無法匯入', str(exc))
            return
        labels = [f'{i+1}. {league} / {unit}' for i, (league, unit) in enumerate(scopes)]
        chosen, ok = QInputDialog.getItem(self, '確認匯出檔的賽季', '行情賽季 / 基準幣', labels, 0, False)
        if not ok:
            return
        tab, ok = QInputDialog.getItem(self, '選擇公開分頁', '只使用這個分頁的項目',
                                       sorted({row.tab for row in rows}), 0, False)
        if not ok:
            return
        self.stash_path = path
        self.public_scope = (*scopes[labels.index(chosen)], tab)
        self.signature = None
        self.refresh()

    def refresh(self):
        if self.path is None:
            return
        now = datetime.now(timezone.utc)
        try:
            info = self.path.stat()
            stash_info = None
            if self.stash_path:
                try:
                    stat = self.stash_path.stat()
                    stash_info = (stat.st_size, stat.st_mtime_ns)
                except OSError:
                    pass
            key = (info.st_size, info.st_mtime_ns, stash_info, int(now.timestamp()) // 60)
            if key == self.signature:
                return
            market = Market(load_csv(self.path))
        except (OSError, ValueError) as exc:
            self.body.setPlainText(f"無法讀取行情：{exc}")
            return
        output = []
        first_trades = []
        quotes = market.latest(now)
        newest = max((q.start for q in quotes), default=None)
        for q in quotes:
            if q.start != newest:
                continue
            side, n, votes, mid = market.signal(q)
            stale = now - q.observed > timedelta(hours=2)
            if stale:
                side = "行情過期・不提醒"
            timestamp = q.observed.astimezone().strftime("%m/%d %H:%M %Z")
            output.append(f"{q.league} D{q.day}  {q.item}  {q.price:g} {q.unit}  ·  {side}"
                          f"\n　　報價 {timestamp}；歷史方向命中 {votes if votes else '—'}/{n}；"
                          f"兩日變化中位數 {f'{mid:+.1%}' if mid is not None else '—'}")
            alert_id = (q.league, q.day, q.item, q.unit, side)
            if not stale and side.startswith(("偏低", "偏高")) and alert_id not in self.alerted:
                first_trades.append(f"{q.item}：{side}")
                self.alerted.add(alert_id)
        if self.stash_path is not None:
            try:
                if self.public_scope:
                    league, unit, tab = self.public_scope
                    ids = [q.item for q in quotes if (q.league, q.unit) == (league, unit)]
                    rows = load_public_csv(self.stash_path)
                    if not any(row.tab == tab for row in rows):
                        raise ValueError('匯出檔未包含先前指定的公開分頁。')
                    stash, skipped = from_tab(rows, tab, league, unit, ids)
                    notes = f'公開分頁：{tab}。只用預估賣出所得，不假設你另有現金。'
                    if skipped:
                        notes += '\n未能安全對照行情或數量，已略過：' + '、'.join(skipped[:8])
                        if len(skipped) > 8:
                            notes += f'（共 {len(skipped)} 項）'
                    report = notes + '\n' + suggest(market, stash, now)
                else:
                    report = suggest(market, load_holdings(self.stash_path), now)
                output.insert(0, report + '\n持倉為匯入快照，交易後請重新匯出。')
            except (OSError, ValueError) as exc:
                output.insert(0, f'持倉檔無法讀取：{exc}')
        self.body.setPlainText("\n\n".join(output) or "沒有可用的報價。")
        if first_trades and self.new_summary:
            self.new_summary("；".join(first_trades[:3]))
        self.signature = key
