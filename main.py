import streamlit as st
import pandas as pd
import socket
import threading
import time
from datetime import datetime

# --- アプリケーション設定 ---
APP_TITLE = "計測機器 貸出管理システム (リアルタイム表示版)"
READER_DEFAULT_IP = "192.168.1.1"  # MRU-F7100JPのIPアドレス
READER_DEFAULT_PORT = 10001        # MRU-F7100JPのポート番号
ASSET_MASTER_FILE = "assets.csv"

# --- RFIDリーダーのコマンド (仮) ---
# ご注意：実際のMRU-F7100JPのコマンド仕様書を確認し、正しいコマンドに書き換えてください。
CMD_START_READ = b'\x02sRI0\x03' # タグの連続読み取り開始コマンドの例
CMD_STOP_READ = b'\x02sRS\x03'  # 読み取り停止コマンドの例

st.set_page_config(page_title=APP_TITLE, layout="wide")
st.title(f"🛰️ {APP_TITLE}")

# --- セッション管理 ---
if 'sock' not in st.session_state:
    st.session_state.sock = None
    st.session_state.is_reading = False
    st.session_state.read_epcs = set()
    st.session_state.reader_thread = None

# --- データ管理 ---
@st.cache_data(ttl=5) # 5秒間キャッシュ
def load_data():
    """資産マスタCSVを読み込む"""
    try:
        df = pd.read_csv(ASSET_MASTER_FILE)
        return df
    except FileNotFoundError:
        st.error(f"{ASSET_MASTER_FILE} が見つかりません。")
        return pd.DataFrame(columns=['epc', 'asset_name', 'status', 'user', 'timestamp'])

def save_data(df):
    """資産マスタCSVに保存する"""
    df.to_csv(ASSET_MASTER_FILE, index=False)
    st.cache_data.clear()

# --- RFIDリーダー制御 (前回のコードから変更なし) ---
def reader_thread_func(sock):
    """ソケットからデータを受信し続けるスレッド"""
    while st.session_state.is_reading:
        try:
            sock.settimeout(1.0)
            data = sock.recv(1024)
            if data:
                try:
                    decoded_data = data.decode('utf-8').strip()
                    if "EPC:" in decoded_data:
                         epc = decoded_data.split(":")[-1]
                         st.session_state.read_epcs.add(epc)
                except UnicodeDecodeError:
                    pass
        except socket.timeout:
            continue
        except Exception as e:
            # st.error(f"リーダーとの通信中にエラーが発生しました: {e}")
            st.session_state.is_reading = False
            break

def connect_reader(host, port):
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.connect((host, port))
        st.session_state.sock = sock
        st.success(f"{host}:{port} に接続しました。")
        return True
    except Exception as e:
        st.error(f"接続に失敗しました: {e}")
        st.session_state.sock = None
        return False

def disconnect_reader():
    if st.session_state.is_reading:
        stop_reading()
    if st.session_state.sock:
        st.session_state.sock.close()
    st.session_state.sock = None
    st.session_state.is_reading = False
    st.session_state.read_epcs = set()
    st.info("切断しました。")


def start_reading():
    if st.session_state.sock and not st.session_state.is_reading:
        st.session_state.read_epcs = set()
        st.session_state.is_reading = True
        st.session_state.sock.sendall(CMD_START_READ)
        st.session_state.reader_thread = threading.Thread(target=reader_thread_func, args=(st.session_state.sock,))
        st.session_state.reader_thread.start()
        st.info("タグの読み取りを開始しました。")

def stop_reading():
    if st.session_state.sock and st.session_state.is_reading:
        st.session_state.is_reading = False
        st.session_state.sock.sendall(CMD_STOP_READ)
        if st.session_state.reader_thread:
            st.session_state.reader_thread.join(timeout=1)
        st.warning("タグの読み取りを停止しました。")


# --- UI描画 ---

# サイドバー (前回のコードから変更なし)
with st.sidebar:
    st.header("RFIDリーダー設定")
    host = st.text_input("IPアドレス", READER_DEFAULT_IP)
    port = st.number_input("ポート番号", 1, 65535, READER_DEFAULT_PORT)

    if st.session_state.sock is None:
        if st.button("接続", type="primary"):
            connect_reader(host, port)
    else:
        if st.button("切断"):
            disconnect_reader()

# --- メイン画面 ---

# 1. 現在の管理状態を可視化 (最上部に表示)
st.header("📊 計測機器 管理状態一覧")
assets_df = load_data()

def highlight_status(row):
    """ステータスに応じて行を色付けする関数"""
    status = row['status']
    if status == '貸出中':
        return ['background-color: #FFDDC1'] * len(row) # 薄いオレンジ
    elif status == '在庫':
        return ['background-color: #D4EDDA'] * len(row) # 薄いグリーン
    return [''] * len(row)

if assets_df.empty:
    st.info("資産マスタ (assets.csv) に機器情報が登録されていません。")
else:
    # 'epc'列を非表示にして表示
    st.dataframe(
        assets_df.drop(columns=['epc']).style.apply(highlight_status, axis=1),
        use_container_width=True
    )
st.divider()

# 2. RFID操作と貸出・返却処理
col1, col2 = st.columns(2)

with col1:
    st.header("📠 RFIDタグ読み取り")
    if st.session_state.sock:
        if not st.session_state.is_reading:
            if st.button("読み取り開始", type="primary"):
                start_reading()
                st.rerun()
        else:
            if st.button("読み取り停止"):
                stop_reading()
                st.rerun()

    st.subheader("読み取り結果")
    if not st.session_state.read_epcs:
        st.info("タグをリーダーにかざしてください...")
    else:
        found_assets = assets_df[assets_df['epc'].isin(list(st.session_state.read_epcs))]
        st.dataframe(found_assets.drop(columns=['epc']), use_container_width=True)


with col2:
    st.header("✍️ 貸出・返却処理")

    if not st.session_state.read_epcs:
        st.warning("処理対象のタグを読み取ってください。")
    else:
        # 読み取ったEPCの中から、まだ処理されていないものだけを候補とする
        # (貸出/返却直後にリストから消すため)
        available_epcs = [epc for epc in st.session_state.read_epcs if not assets_df[assets_df['epc'] == epc].empty]
        
        if not available_epcs:
            st.info("処理可能な機器がありません。")
        else:
            target_epc = st.radio(
                "処理対象の機器を選択してください:",
                available_epcs,
                format_func=lambda epc: assets_df.loc[assets_df['epc'] == epc, 'asset_name'].iloc[0]
            )

            if target_epc:
                target_asset_series = assets_df[assets_df['epc'] == target_epc].iloc[0]
                st.markdown(f"**選択中の機器:** `{target_asset_series['asset_name']}`")
                st.markdown(f"**現在の状態:** `{target_asset_series['status']}`")

                # --- 貸出処理 ---
                if target_asset_series['status'] == '在庫':
                    with st.form("checkout_form"):
                        user_name = st.text_input("貸出担当者名")
                        submitted = st.form_submit_button("この機器を貸し出す", type="primary")
                        if submitted and user_name:
                            assets_df.loc[assets_df['epc'] == target_epc, 'status'] = '貸出中'
                            assets_df.loc[assets_df['epc'] == target_epc, 'user'] = user_name
                            assets_df.loc[assets_df['epc'] == target_epc, 'timestamp'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                            save_data(assets_df)
                            st.success(f"**{target_asset_series['asset_name']}** を **{user_name}** さんに貸し出しました。")
                            # 処理が完了したEPCを読み取りリストから削除
                            st.session_state.read_epcs.remove(target_epc)
                            time.sleep(1) # メッセージ表示のための短い待機
                            st.rerun() # ★★★ 画面を再描画して状態一覧を更新

                # --- 返却処理 ---
                elif target_asset_series['status'] == '貸出中':
                    st.info(f"この機器は現在 **{target_asset_series['user']}** さんが貸出中です。")
                    if st.button("この機器を返却する"):
                        assets_df.loc[assets_df['epc'] == target_epc, 'status'] = '在庫'
                        assets_df.loc[assets_df['epc'] == target_epc, 'user'] = ''
                        assets_df.loc[assets_df['epc'] == target_epc, 'timestamp'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                        save_data(assets_df)
                        st.success(f"**{target_asset_series['asset_name']}** が返却されました。")
                        # 処理が完了したEPCを読み取りリストから削除
                        st.session_state.read_epcs.remove(target_epc)
                        time.sleep(1) # メッセージ表示のための短い待機
                        st.rerun() # ★★★ 画面を再描画して状態一覧を更新

# 読み取り中は定期的に画面を再描画
if st.session_state.is_reading:
    time.sleep(1)
    st.rerun()