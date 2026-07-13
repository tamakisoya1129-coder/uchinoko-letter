import os
import sys
import io
import base64

sys.path.append(os.path.join(os.path.dirname(__file__), 'libs'))

env_path = os.path.join(os.path.dirname(__file__), '.env')
if os.path.exists(env_path):
    with open(env_path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                k, v = line.split('=', 1)
                os.environ.setdefault(k.strip(), v.strip())

from flask import Flask, render_template, request, jsonify, send_from_directory
import anthropic

from designs import TEMPLATES, build_image

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 15 * 1024 * 1024  # アップロード上限15MB
client = anthropic.Anthropic()

MAX_NAME_LEN = 12
MAX_TRAITS_LEN = 60
MAX_EPISODE_LEN = 60
MAX_LETTER_LEN = 220


@app.errorhandler(413)
def too_large(e):
    return jsonify({'error': '画像が大きすぎます（15MBまで）。別の写真をお試しください。'}), 413


# ── 簡易レート制限（IP単位・API課金の乱用防止） ──────────────────────
import time
from functools import wraps
from collections import defaultdict

_RATE_LIMIT = int(os.environ.get("RATE_LIMIT", "15"))  # 1分あたりの許容リクエスト数
_RATE_WINDOW = 60
_hits = defaultdict(list)


def rate_limit(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        ip = request.headers.get("X-Forwarded-For", request.remote_addr or "unknown").split(",")[0].strip()
        now = time.time()
        recent = [t for t in _hits[ip] if now - t < _RATE_WINDOW]
        _hits[ip] = recent
        if len(recent) >= _RATE_LIMIT:
            return jsonify({"error": "リクエストが多すぎます。少し待ってから再試行してください。"}), 429
        recent.append(now)
        return view(*args, **kwargs)
    return wrapper


# ── ルーティング ────────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/manifest.webmanifest')
def manifest():
    return send_from_directory(app.static_folder, 'manifest.webmanifest',
                               mimetype='application/manifest+json')


@app.route('/sw.js')
def service_worker():
    # Service Workerはスコープの都合でルート直下から配信する
    resp = send_from_directory(app.static_folder, 'sw.js',
                               mimetype='application/javascript')
    resp.headers['Cache-Control'] = 'no-cache'
    return resp


@app.route('/healthz')
def healthz():
    return jsonify({'status': 'ok'})


@app.route('/generate', methods=['POST'])
@rate_limit
def generate():
    name = request.form.get('name', '').strip()
    traits = request.form.get('traits', '').strip()
    episode = request.form.get('episode', '').strip()
    template = request.form.get('template', 'letter')
    letter_given = request.form.get('letter', '').strip()
    image_file = request.files.get('image')

    if not name:
        return jsonify({'error': 'なまえを入力してください'}), 400
    if len(name) > MAX_NAME_LEN:
        return jsonify({'error': f'なまえは{MAX_NAME_LEN}文字以内にしてください'}), 400
    if len(traits) > MAX_TRAITS_LEN or len(episode) > MAX_EPISODE_LEN:
        return jsonify({'error': '入力が長すぎます'}), 400
    if not image_file:
        return jsonify({'error': '写真をアップロードしてください'}), 400
    if template not in TEMPLATES:
        template = 'letter'

    try:
        # フロントが前回の手紙を送ってきた場合は再生成しない（高速化・API節約）
        if letter_given and len(letter_given) <= MAX_LETTER_LEN:
            letter = letter_given
        else:
            letter = write_letter(name, traits, episode)
        result = build_image(image_file, letter, name, template)
        buf = io.BytesIO()
        result.save(buf, format='JPEG', quality=92)
        return jsonify({'image': base64.b64encode(buf.getvalue()).decode(),
                        'letter': letter})
    except anthropic.APIStatusError:
        return jsonify({'error': 'お手紙サービスが混み合っています。少し待ってから再試行してください。'}), 503
    except anthropic.APIConnectionError:
        return jsonify({'error': 'お手紙サービスに接続できませんでした。時間をおいて再試行してください。'}), 503
    except Exception:
        app.logger.exception('generate failed')
        return jsonify({'error': '画像の生成に失敗しました。別の写真でお試しください。'}), 500


def write_letter(name, traits, episode):
    info = f'なまえ: {name}'
    if traits:
        info += f'\nせいかく・とくちょう: {traits}'
    if episode:
        info += f'\nさいきんのできごと: {episode}'
    msg = client.messages.create(
        model='claude-sonnet-4-6',
        max_tokens=300,
        messages=[{'role': 'user', 'content': (
            'あなたは飼い主のことが大好きなペットです。以下の情報をもとに、'
            'ペットから飼い主への短い手紙を日本語で書いてください。\n\n'
            f'{info}\n\n'
            '条件:\n'
            '- 80〜130文字\n'
            '- ペット本人の一人称視点。あたたかく、すこしユーモラスに\n'
            '- ひらがなを多めに、むずかしい漢字は使わない\n'
            '- 改行は入れず、ひとつづきの文章にする\n'
            '- 最後は「' + name + 'より」で締める\n'
            '- 手紙の本文のみを出力（説明・かぎかっこは不要）'
        )}],
    )
    text = ' '.join(msg.content[0].text.split())
    return text[:MAX_LETTER_LEN]


if __name__ == '__main__':
    debug = os.environ.get('FLASK_DEBUG') == '1'
    app.run(host=os.environ.get('HOST', '127.0.0.1'), port=int(os.environ.get('PORT', 5002)), debug=debug)
