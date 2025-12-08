from flask import Flask, request, jsonify, render_template
import requests
import json
import os
import re
import urllib3
import time
from dotenv import load_dotenv # 環境変数を読み込むためのライブラリ

# .envファイルからAPIキーなどの設定を読み込む
load_dotenv()

# Mac特有の通信エラー(SSL)を無視する設定
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

app = Flask(__name__)

# ==========================================
# ★修正ポイント: APIキーを直接書かず、環境変数から読み込みます
# これならGitHubに上げても安全です
# ==========================================
API_KEY = os.getenv("GROQ_API_KEY")

# ---------------------------------------------------------
# 場所の名前から、正確な緯度経度を検索する関数 (Geocoding)
# ---------------------------------------------------------
def search_coordinates(place_name):
    print(f"📍 座標検索中: {place_name}...")
    # OpenStreetMapの検索APIを使用（無料かつ高精度）
    url = "https://nominatim.openstreetmap.org/search"
    
    # 「鳥取県鳥取市」を検索キーワードに含め、検索精度を最大化
    search_query = f"{place_name} 鳥取県鳥取市"
    
    params = {
        'q': search_query,
        'format': 'json',
        'limit': 1,
        'addressdetails': 0
    }
    # 検索サーバーの負荷を減らすためのユーザーエージェント設定（必須）
    headers = {'User-Agent': 'PosposPointApp/1.0'}
    
    try:
        response = requests.get(url, params=params, headers=headers)
        data = response.json()
        
        if data and len(data) > 0:
            lat = float(data[0]['lat'])
            lon = float(data[0]['lon'])
            print(f"   -> 見つかりました: {lat}, {lon}")
            return lat, lon
        else:
            print("   -> 見つかりませんでした（デフォルト位置を使います）")
            return None, None
            
    except Exception as e:
        print(f"   -> 検索エラー: {e}")
        return None, None

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/ask_ai', methods=['POST'])
def ask_ai():
    print("--- AI(Groq)への問い合わせ開始 ---")
    data = request.json
    poster_type = data.get('type_text', 'ポスター')
    
    # APIキーが読み込めているかチェック
    if not API_KEY or "gsk_" not in API_KEY:
        print("エラー: .envファイルに GROQ_API_KEY が設定されていません")
        return jsonify({"error": "APIキーの設定エラー: .envファイルを確認してください"}), 500

    # プロンプト変更：AIには「正式な施設名」と「理由」だけを考えさせる
    prompt_text = f"""
    あなたはGISと都市計画の専門家です。
    鳥取県鳥取市において、「{poster_type}」を掲示するのに最適な場所を3つ提案してください。
    
    条件:
    1. 「駅」「公園」ではなく、「鳥取駅」「久松公園」のように【具体的な正式名称】を答えること。
    2. 選んだ理由を簡潔に添えること。
    3. 出力は必ず以下のJSON形式のみにすること。緯度経度は含めないこと。
    
    [
        {{"name": "正式な施設名", "reason": "理由"}}
    ]
    """

    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }
    # 最新モデルを指定
    payload = {
        "model": "llama-3.3-70b-versatile", 
        "messages": [{"role": "user", "content": prompt_text}],
        "temperature": 0.3 
    }

    try:
        # 1. AIに場所を提案させる
        response = requests.post(url, headers=headers, json=payload, verify=False)
        response_data = response.json()

        if 'error' in response_data:
            msg = response_data['error'].get('message', '')
            return jsonify({"error": f"AIエラー: {msg}"}), 500

        # 2. AIの回答から場所リストを取り出す
        locations_data = []
        if 'choices' in response_data and len(response_data['choices']) > 0:
            ai_text = response_data['choices'][0]['message']['content']
            
            # JSON抽出
            match = re.search(r'\[.*\]', ai_text, re.DOTALL)
            if match:
                places = json.loads(match.group(0))
                
                # 3. 各場所について、正確な座標を地図検索システムに問い合わせる
                for place in places:
                    name = place.get('name', '場所名不明')
                    reason = place.get('reason', '理由不明')
                    
                    lat, lng = search_coordinates(name)
                    
                    if lat and lng:
                        locations_data.append({
                            "lat": lat,
                            "lng": lng,
                            "title": f"<b>{name}</b><br>{reason}"
                        })
                    else:
                        # 見つからなかった場合は鳥取駅周辺に少しずらして配置
                        locations_data.append({
                            "lat": 35.501 + (len(locations_data) * 0.002), 
                            "lng": 134.228 + (len(locations_data) * 0.002),
                            "title": f"<b>{name}</b><br><span style='color:red;'>[座標検索失敗]</span> {reason}"
                        })
                    
                    # 検索サーバーに負荷をかけないよう少し待つ
                    time.sleep(1.0) 

                return jsonify({"reply": f"AIが分析し、正確な位置を特定しました。", "locations": locations_data})
            else:
                return jsonify({"error": "AIの回答形式が不正でした。場所を「名前」と「理由」だけにしてください。"}), 500

        return jsonify({"error": "AIからの応答が空でした"}), 500

    except Exception as e:
        print(f"システムエラー: {e}")
        return jsonify({"error": f"内部エラー: {e}"}), 500

if __name__ == '__main__':
    print("\n\n==============================================\n")
    print("★ Groq + 正確な位置検索 + 安全モード が起動しました！ ★")
    print("\n==============================================\n")
    app.run(debug=True, port=5001)
