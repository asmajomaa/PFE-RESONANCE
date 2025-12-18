import os
import sys
from flask import Flask, jsonify, request, abort
from pathlib import Path

# Ensure the resoencoder package path is on sys.path so imports like 'core' work
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from flask_cors import CORS
from core.engine import create_resonance_engine

app = Flask(__name__)
CORS(app)

# Create a single global engine instance (lightweight default model)
ENGINE = create_resonance_engine(resonance_dim=128, frequency_bands=32, resonance_threshold=0.5)

@app.route('/', methods=['GET'])
def root():
    return jsonify({'status': 'ok', 'message': 'Resonance Engine API'})

@app.route('/status', methods=['GET'])
def status():
    return jsonify(ENGINE.get_status())

@app.route('/ingest', methods=['POST'])
def ingest():
    data = request.get_json() or {}
    if 'text' not in data:
        abort(400, 'Missing "text" body field')

    text = data['text']
    content_type = data.get('content_type', 'theory')
    metadata = data.get('metadata', {})

    result = ENGINE.process_educational_content(text, content_type, metadata)
    return jsonify(result)

@app.route('/material/<int:node_id>', methods=['GET'])
def get_material(node_id):
    try:
        data = ENGINE.get_material(node_id)
    except Exception as e:
        abort(404, str(e))
    return jsonify(data)

@app.route('/summary/<int:node_id>', methods=['GET'])
def get_summary(node_id):
    num_sentences = int(request.args.get('num', 3))
    try:
        res = ENGINE.generate_summary(node_id, num_sentences=num_sentences)
        return jsonify(res)
    except Exception as e:
        abort(400, str(e))

@app.route('/query', methods=['GET'])
def query():
    q = request.args.get('q')
    if not q:
        abort(400, 'Missing "q" query param')
    top_k = int(request.args.get('top_k', 5))
    threshold = float(request.args.get('threshold', 0.3))
    results = ENGINE.query(q, top_k=top_k, threshold=threshold)
    return jsonify(results)

@app.route('/graph/stats', methods=['GET'])
def graph_stats():
    return jsonify(ENGINE.get_graph_statistics())

@app.route('/save', methods=['POST'])
def save():
    data = request.get_json() or {}
    dir_path = data.get('dir', '/tmp/engine_state')
    ENGINE.save(dir_path)
    return jsonify({'success': True, 'saved_to': dir_path})

@app.route('/demo', methods=['POST'])
def run_demo():
    # Run a demo ingestion flow using the sample demo; returns status
    from demo.run_demo import demo_complete_workflow

    try:
        engine = demo_complete_workflow()
        stats = engine.get_engine_status()
        return jsonify({'success': True, 'metrics': stats})
    except Exception as e:
        abort(500, str(e))

if __name__ == '__main__':
    host = os.environ.get('APP_HOST', '0.0.0.0')
    port = int(os.environ.get('APP_PORT', 8000))
    app.run(host=host, port=port)
