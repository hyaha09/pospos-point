from flask import Flask, request, jsonify, render_template
import requests
import json
import os
import re
import urllib3
import time
from dotenv import load_dotenv # .env読み込み用

# .envファイルから設定を読み込む
load_dotenv()

# Mac特有のSSLエラー回避
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

app = Flask(__name__)

# APIキーを環境変数から取得
API_KEY = os.getenv("GROQ_API_KEY")

def search_coordinates(place_name):
    # (座標検索のロジックは変更なし)
    print(f"📍 座標検索中: {place_name}...")
    url = "https://nominatim.openstreetmap.org/search"
    search_query = f"{place_name} 鳥取県鳥取市"
    params = {'q': search_query, 'format': 'json', 'limit': 1, 'addressdetails': 0}
    headers = {'User-Agent': 'PosposPointApp/1.0'}
    try:
        response = requests.get(url, params=params, headers=headers)
        data = response.json()
        if data and len(data) > 0:
            return float(data[0]['lat']), float(data[0]['lon'])
        else:
            return None, None
    except Exception:
        return None, None

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/ask_ai', methods=['POST'])
def ask_ai():
    print("--- AI(Groq)への問い合わせ開始 ---")
    data = request.json
    poster_type = data.get('type_text', 'ポスター')
    
    # キーのチェック
    if not API_KEY or "gsk_" not in API_KEY:
        print("エラー: .envファイルに GROQ_API_KEY が設定されていません")
        return jsonify({"error": "APIキー設定エラー: .envファイルを確認してください"}), 500

    prompt_text = f"""
    あなたはGISと都市計画の専門家です。
    鳥取県鳥取市において、「{poster_type}」を掲示するのに最適な場所を3つ提案してください。
    条件:
    1. 「駅」「公園」ではなく、「鳥取駅」「久松公園」のように【具体的な正式名称】を答えること。
    2. 選んだ理由を簡潔に添えること。
    3. 出力は必ず以下のJSON形式のみにすること。
    [ {{"name": "正式な施設名", "reason": "理由"}} ]
    """

    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = { "Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json" }
    payload = { "model": "llama-3.3-70b-versatile", "messages": [{"role": "user", "content": prompt_text}], "temperature": 0.3 }

    try:
        response = requests.post(url, headers=headers, json=payload, verify=False)
        response_data = response.json()

        if 'error' in response_data:
            return jsonify({"error": f"AIエラー: {response_data['error'].get('message', '')}"}), 500

        if 'choices' in response_data and len(response_data['choices']) > 0:
            ai_text = response_data['choices'][0]['message']['content']
            match = re.search(r'\[.*\]', ai_text, re.DOTALL)
            if match:
                places = json.loads(match.group(0))
                locations_data = []
                for place in places:
                    name = place.get('name', '場所名不明')
                    reason = place.get('reason', '理由不明')
                    lat, lng = search_coordinates(name)
                    
                    if lat and lng:
                        locations_data.append({"lat": lat, "lng": lng, "title": f"<b>{name}</b><br>{reason}"})
                    else:
                        locations_data.append({"lat": 35.501, "lng": 134.228, "title": f"<b>{name}</b><br>(位置不明) {reason}"})
                    time.sleep(1.0)
                return jsonify({"reply": "AI分析完了", "locations": locations_data})
            else:
                return jsonify({"error": "AIの回答形式エラー"}), 500
        return jsonify({"error": "AI応答なし"}), 500
    except Exception as e:
        print(f"エラー: {e}")
        return jsonify({"error": "内部エラー"}), 500

if __name__ == '__main__':
    print("\n★ Groq (安全版) 起動しました！ ★\n")
    app.run(debug=True, port=5001)
