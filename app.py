"""
RFID計測機器貸出管理システム
MRU-F7100JP対応 Streamlitアプリケーション
"""

import streamlit as st
import socket
import pandas as pd
import datetime
import json
import os
from typing import Optional, Dict, List, Tuple
import threading
import queue
import time

# ページ設定
st.set_page_config(
    page_title="RFID計測機器貸出管理システム",
    page_icon="📡",
    layout="wide"
)

# データファイルパス
EQUIPMENT_DB = "equipment_database.json"
TRANSACTION_LOG = "transaction_log.json"

# MRU-F7100JP通信設定
DEFAULT_READER_IP = "192.168.1.100"
DEFAULT_READER_PORT = 9004

class RFIDReader:
    """MRU-F7100JP RFIDリーダー制御クラス"""
    
    def __init__(self, ip: str, port: int):
        self.ip = ip
        self.port = port
        self.socket = None
        self.connected = False
        self.read_queue = queue.Queue()
        self.reading_thread = None
        self.stop_reading = False
        
    def connect(self) -> bool:
        """リーダーに接続"""
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(5.0)
            self.socket.connect((self.ip, self.port))
            self.connected = True
            return True
        except Exception as e:
            st.error(f"接続エラー: {e}")
            self.connected = False
            return False
    
    def disconnect(self):
        """リーダーから切断"""
        self.stop_reading = True
        if self.reading_thread:
            self.reading_thread.join(timeout=1)
        if self.socket:
            self.socket.close()
        self.connected = False
    
    def send_command(self, command: bytes) -> Optional[bytes]:
        """コマンド送信と応答受信"""
        if not self.connected:
            return None
        try:
            self.socket.send(command)
            response = self.socket.recv(1024)
            return response
        except Exception as e:
            st.error(f"通信エラー: {e}")
            return None
    
    def read_tag_once(self) -> Optional[str]:
        """タグを1回読み取り"""
        # MRU-F7100JPの読み取りコマンド（例）
        # 実際のコマンドは機器のマニュアルに従って調整してください
        read_cmd = b'\x02\x00\x21\x00\x00\x23\x03'
        response = self.send_command(read_cmd)
        
        if response:
            # レスポンス解析（実際のフォーマットに合わせて調整必要）
            # ここでは簡略化した例
            if len(response) > 10:
                tag_id = response[5:21].hex().upper()
                return tag_id
        return None
    
    def start_continuous_reading(self):
        """連続読み取り開始"""
        self.stop_reading = False
        self.reading_thread = threading.Thread(target=self._reading_loop)
        self.reading_thread.start()
    
    def _reading_loop(self):
        """読み取りループ（別スレッド）"""
        while not self.stop_reading:
            tag_id = self.read_tag_once()
            if tag_id:
                self.read_queue.put(tag_id)
            time.sleep(0.5)
    
    def get_read_tags(self) -> List[str]:
        """読み取ったタグを取得"""
        tags = []
        while not self.read_queue.empty():
            tags.append(self.read_queue.get())
        return tags

class EquipmentManager:
    """機器管理クラス"""
    
    def __init__(self):
        self.equipment_db = self.load_equipment_db()
        self.transaction_log = self.load_transaction_log()
    
    def load_equipment_db(self) -> Dict:
        """機器データベース読み込み"""
        if os.path.exists(EQUIPMENT_DB):
            with open(EQUIPMENT_DB, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {}
    
    def save_equipment_db(self):
        """機器データベース保存"""
        with open(EQUIPMENT_DB, 'w', encoding='utf-8') as f:
            json.dump(self.equipment_db, f, ensure_ascii=False, indent=2)
    
    def load_transaction_log(self) -> List:
        """取引ログ読み込み"""
        if os.path.exists(TRANSACTION_LOG):
            with open(TRANSACTION_LOG, 'r', encoding='utf-8') as f:
                return json.load(f)
        return []
    
    def save_transaction_log(self):
        """取引ログ保存"""
        with open(TRANSACTION_LOG, 'w', encoding='utf-8') as f:
            json.dump(self.transaction_log, f, ensure_ascii=False, indent=2)
    
    def register_equipment(self, tag_id: str, info: Dict) -> bool:
        """機器登録"""
        if tag_id not in self.equipment_db:
            self.equipment_db[tag_id] = {
                "name": info["name"],
                "model": info["model"],
                "serial": info["serial"],
                "category": info["category"],
                "status": "available",
                "current_user": None,
                "registered_date": datetime.datetime.now().isoformat(),
                "notes": info.get("notes", "")
            }
            self.save_equipment_db()
            return True
        return False
    
    def checkout_equipment(self, tag_id: str, user_name: str) -> bool:
        """機器貸出"""
        if tag_id in self.equipment_db and self.equipment_db[tag_id]["status"] == "available":
            self.equipment_db[tag_id]["status"] = "checked_out"
            self.equipment_db[tag_id]["current_user"] = user_name
            
            # トランザクションログに記録
            transaction = {
                "timestamp": datetime.datetime.now().isoformat(),
                "type": "checkout",
                "tag_id": tag_id,
                "equipment_name": self.equipment_db[tag_id]["name"],
                "user": user_name
            }
            self.transaction_log.append(transaction)
            
            self.save_equipment_db()
            self.save_transaction_log()
            return True
        return False
    
    def return_equipment(self, tag_id: str) -> bool:
        """機器返却"""
        if tag_id in self.equipment_db and self.equipment_db[tag_id]["status"] == "checked_out":
            user = self.equipment_db[tag_id]["current_user"]
            self.equipment_db[tag_id]["status"] = "available"
            self.equipment_db[tag_id]["current_user"] = None
            
            # トランザクションログに記録
            transaction = {
                "timestamp": datetime.datetime.now().isoformat(),
                "type": "return",
                "tag_id": tag_id,
                "equipment_name": self.equipment_db[tag_id]["name"],
                "user": user
            }
            self.transaction_log.append(transaction)
            
            self.save_equipment_db()
            self.save_transaction_log()
            return True
        return False
    
    def get_equipment_info(self, tag_id: str) -> Optional[Dict]:
        """機器情報取得"""
        return self.equipment_db.get(tag_id)
    
    def get_all_equipment(self) -> pd.DataFrame:
        """全機器情報をDataFrame形式で取得"""
        if not self.equipment_db:
            return pd.DataFrame()
        
        data = []
        for tag_id, info in self.equipment_db.items():
            data.append({
                "タグID": tag_id[:8] + "...",  # 表示用に短縮
                "機器名": info["name"],
                "型番": info["model"],
                "シリアル": info["serial"],
                "カテゴリ": info["category"],
                "状態": "貸出可" if info["status"] == "available" else "貸出中",
                "使用者": info["current_user"] or "-"
            })
        return pd.DataFrame(data)
    
    def get_transaction_history(self, limit: int = 50) -> pd.DataFrame:
        """取引履歴をDataFrame形式で取得"""
        if not self.transaction_log:
            return pd.DataFrame()
        
        recent_logs = self.transaction_log[-limit:]
        data = []
        for log in reversed(recent_logs):
            dt = datetime.datetime.fromisoformat(log["timestamp"])
            data.append({
                "日時": dt.strftime("%Y-%m-%d %H:%M"),
                "種別": "貸出" if log["type"] == "checkout" else "返却",
                "機器名": log["equipment_name"],
                "使用者": log["user"],
                "タグID": log["tag_id"][:8] + "..."
            })
        return pd.DataFrame(data)

# セッション状態の初期化
if "reader" not in st.session_state:
    st.session_state.reader = None
if "manager" not in st.session_state:
    st.session_state.manager = EquipmentManager()
if "last_read_tag" not in st.session_state:
    st.session_state.last_read_tag = None
if "connected" not in st.session_state:
    st.session_state.connected = False

# メインUI
st.title("📡 RFID計測機器貸出管理システム")
st.markdown("### MRU-F7100JP対応")

# サイドバー - RFID接続設定
with st.sidebar:
    st.header("⚙️ RFID接続設定")
    
    reader_ip = st.text_input("リーダーIPアドレス", value=DEFAULT_READER_IP)
    reader_port = st.number_input("ポート番号", value=DEFAULT_READER_PORT, min_value=1, max_value=65535)
    
    col1, col2 = st.columns(2)
    with col1:
        if st.button("接続", disabled=st.session_state.connected):
            reader = RFIDReader(reader_ip, reader_port)
            if reader.connect():
                st.session_state.reader = reader
                st.session_state.connected = True
                st.success("接続成功")
                reader.start_continuous_reading()
            else:
                st.error("接続失敗")
    
    with col2:
        if st.button("切断", disabled=not st.session_state.connected):
            if st.session_state.reader:
                st.session_state.reader.disconnect()
                st.session_state.reader = None
                st.session_state.connected = False
                st.info("切断しました")
    
    # 接続状態表示
    if st.session_state.connected:
        st.success("🟢 接続中")
    else:
        st.info("⚪ 未接続")
    
    st.divider()
    
    # タグ読み取り状態
    st.header("📟 タグ読み取り")
    if st.session_state.connected and st.session_state.reader:
        if st.button("タグ読み取り"):
            tags = st.session_state.reader.get_read_tags()
            if tags:
                st.session_state.last_read_tag = tags[-1]
                st.success(f"タグ検出: {tags[-1][:8]}...")
            else:
                # 単発読み取り試行
                tag = st.session_state.reader.read_tag_once()
                if tag:
                    st.session_state.last_read_tag = tag
                    st.success(f"タグ検出: {tag[:8]}...")
                else:
                    st.warning("タグが検出されませんでした")
    
    if st.session_state.last_read_tag:
        st.info(f"最終読取: {st.session_state.last_read_tag[:8]}...")

# メインコンテンツ - タブ構成
tab1, tab2, tab3, tab4, tab5 = st.tabs(["🏷️ 機器登録", "📤 貸出", "📥 返却", "📊 機器一覧", "📜 履歴"])

# タブ1: 機器登録
with tab1:
    st.header("新規機器登録")
    
    col1, col2 = st.columns(2)
    
    with col1:
        tag_id_input = st.text_input("タグID", value=st.session_state.last_read_tag or "", 
                                     placeholder="RFIDタグを読み取るか、手動入力")
        equipment_name = st.text_input("機器名", placeholder="例: オシロスコープ")
        model_number = st.text_input("型番", placeholder="例: DSO-1234")
    
    with col2:
        serial_number = st.text_input("シリアル番号", placeholder="例: SN123456")
        category = st.selectbox("カテゴリ", ["測定器", "工具", "計測器", "試験機", "その他"])
        notes = st.text_area("備考", placeholder="特記事項があれば入力")
    
    if st.button("機器登録", type="primary"):
        if tag_id_input and equipment_name and model_number and serial_number:
            info = {
                "name": equipment_name,
                "model": model_number,
                "serial": serial_number,
                "category": category,
                "notes": notes
            }
            if st.session_state.manager.register_equipment(tag_id_input, info):
                st.success(f"✅ 機器を登録しました: {equipment_name}")
                st.balloons()
            else:
                st.error("この タグIDは既に登録されています")
        else:
            st.warning("必須項目を全て入力してください")

# タブ2: 貸出
with tab2:
    st.header("機器貸出処理")
    
    col1, col2 = st.columns(2)
    
    with col1:
        checkout_tag = st.text_input("貸出機器タグID", value=st.session_state.last_read_tag or "",
                                     key="checkout_tag", placeholder="RFIDタグを読み取るか、手動入力")
        user_name = st.text_input("使用者名", key="user_name", placeholder="借用者の名前を入力")
    
    with col2:
        if checkout_tag:
            equipment_info = st.session_state.manager.get_equipment_info(checkout_tag)
            if equipment_info:
                st.info(f"機器名: {equipment_info['name']}")
                st.info(f"型番: {equipment_info['model']}")
                if equipment_info['status'] == 'available':
                    st.success("✅ 貸出可能")
                else:
                    st.error(f"❌ 貸出中 (使用者: {equipment_info['current_user']})")
            else:
                st.warning("未登録のタグです")
    
    if st.button("貸出実行", type="primary", key="checkout_btn"):
        if checkout_tag and user_name:
            if st.session_state.manager.checkout_equipment(checkout_tag, user_name):
                st.success(f"✅ 貸出完了: {user_name}様")
                st.balloons()
            else:
                st.error("貸出処理に失敗しました（既に貸出中または未登録）")
        else:
            st.warning("タグIDと使用者名を入力してください")

# タブ3: 返却
with tab3:
    st.header("機器返却処理")
    
    col1, col2 = st.columns(2)
    
    with col1:
        return_tag = st.text_input("返却機器タグID", value=st.session_state.last_read_tag or "",
                                  key="return_tag", placeholder="RFIDタグを読み取るか、手動入力")
    
    with col2:
        if return_tag:
            equipment_info = st.session_state.manager.get_equipment_info(return_tag)
            if equipment_info:
                st.info(f"機器名: {equipment_info['name']}")
                st.info(f"型番: {equipment_info['model']}")
                if equipment_info['status'] == 'checked_out':
                    st.warning(f"貸出中 (使用者: {equipment_info['current_user']})")
                else:
                    st.success("✅ 貸出可能状態")
            else:
                st.warning("未登録のタグです")
    
    if st.button("返却実行", type="primary", key="return_btn"):
        if return_tag:
            if st.session_state.manager.return_equipment(return_tag):
                st.success("✅ 返却完了")
                st.balloons()
            else:
                st.error("返却処理に失敗しました（貸出されていないか未登録）")
        else:
            st.warning("タグIDを入力してください")

# タブ4: 機器一覧
with tab4:
    st.header("登録機器一覧")
    
    # フィルタリング
    col1, col2, col3 = st.columns(3)
    with col1:
        filter_category = st.selectbox("カテゴリフィルタ", ["全て"] + ["測定器", "工具", "計測器", "試験機", "その他"])
    with col2:
        filter_status = st.selectbox("状態フィルタ", ["全て", "貸出可", "貸出中"])
    with col3:
        search_text = st.text_input("検索", placeholder="機器名で検索")
    
    # データ取得と表示
    df = st.session_state.manager.get_all_equipment()
    
    if not df.empty:
        # フィルタ適用
        if filter_category != "全て":
            df = df[df["カテゴリ"] == filter_category]
        if filter_status != "全て":
            df = df[df["状態"] == filter_status]
        if search_text:
            df = df[df["機器名"].str.contains(search_text, case=False, na=False)]
        
        # 統計情報
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("総機器数", len(st.session_state.manager.equipment_db))
        with col2:
            available = sum(1 for e in st.session_state.manager.equipment_db.values() if e["status"] == "available")
            st.metric("貸出可能", available)
        with col3:
            checked_out = sum(1 for e in st.session_state.manager.equipment_db.values() if e["status"] == "checked_out")
            st.metric("貸出中", checked_out)
        with col4:
            availability_rate = (available / len(st.session_state.manager.equipment_db) * 100) if st.session_state.manager.equipment_db else 0
            st.metric("稼働率", f"{100 - availability_rate:.1f}%")
        
        st.divider()
        
        # データテーブル
        st.dataframe(df, use_container_width=True, height=400)
        
        # CSV出力
        csv = df.to_csv(index=False, encoding='utf-8-sig')
        st.download_button(
            label="CSVダウンロード",
            data=csv,
            file_name=f"equipment_list_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
            mime='text/csv'
        )
    else:
        st.info("登録されている機器がありません")

# タブ5: 履歴
with tab5:
    st.header("貸出・返却履歴")
    
    # 履歴表示数
    display_count = st.slider("表示件数", min_value=10, max_value=100, value=50, step=10)
    
    # 履歴データ取得
    history_df = st.session_state.manager.get_transaction_history(limit=display_count)
    
    if not history_df.empty:
        # フィルタ
        col1, col2 = st.columns(2)
        with col1:
            filter_type = st.selectbox("種別フィルタ", ["全て", "貸出", "返却"])
        with col2:
            user_search = st.text_input("使用者検索", placeholder="使用者名で検索")
        
        # フィルタ適用
        if filter_type != "全て":
            history_df = history_df[history_df["種別"] == filter_type]
        if user_search:
            history_df = history_df[history_df["使用者"].str.contains(user_search, case=False, na=False)]
        
        # データテーブル
        st.dataframe(history_df, use_container_width=True, height=400)
        
        # CSV出力
        csv = history_df.to_csv(index=False, encoding='utf-8-sig')
        st.download_button(
            label="履歴CSVダウンロード",
            data=csv,
            file_name=f"transaction_history_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
            mime='text/csv'
        )
    else:
        st.info("取引履歴がありません")

# フッター
st.divider()
st.caption("RFID計測機器貸出管理システム v1.0 - MRU-F7100JP対応")