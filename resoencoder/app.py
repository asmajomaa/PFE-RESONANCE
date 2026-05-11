from flask import Flask, request, jsonify
from flask_cors import CORS
from core.engine import create_resonance_engine
from utils.pdf_ingestor import ingest_lessons_from_directory
import os

app = Flask(__name__)
CORS(app)

# Ensure proper UTF-8 encoding for JSON responses
app.config['JSON_AS_ASCII'] = False

# Initialize Engine
# Using CPU by default for Docker simplicity unless GPU is available and passed through
# Lower threshold to 0.4 for better recall
engine = create_resonance_engine(device='cpu', resonance_threshold=0.4)

LESSONS_DIR = '/app/lessons'

@app.route('/', methods=['GET'])
@app.route('/status', methods=['GET'])
def status():
    return jsonify(engine.get_status())

@app.route('/ingest', methods=['POST'])
def ingest():
    try:
        ingested = ingest_lessons_from_directory(LESSONS_DIR, engine)
        return jsonify({
            'success': True,
            'message': f"Ingested {len(ingested)} files",
            'files': ingested
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/query', methods=['POST'])
def query():
    try:
        # Use get_json with force=True to handle UTF-8 properly
        data = request.get_json(force=True)
        query_text = data.get('query')
        if not query_text:
            return jsonify({'error': 'No query provided'}), 400
        
        results = engine.query(query_text)
        return jsonify({'results': results})
    except Exception as e:
        return jsonify({'error': f'Query failed: {str(e)}'}), 500

@app.route('/debug/save', methods=['POST'])
def save_state():
    try:
        engine.save('/app/saved_state')
        return jsonify({'success': True, 'message': 'State saved'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
