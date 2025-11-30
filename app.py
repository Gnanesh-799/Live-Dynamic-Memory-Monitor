from flask import Flask, jsonify, render_template
from flask_cors import CORS
import psutil
import os
from pympler import summary, muppy, tracker
import gc
import threading
import time

app = Flask(__name__, 
    static_url_path='',
    static_folder='static',
    template_folder='templates')
CORS(app)

# Global variables
memory_history = []
monitoring = False
tr = tracker.SummaryTracker()
baseline_snapshot = None
leak_threshold = 1.1  # 10% increase threshold

def get_process_memory():
    process = psutil.Process(os.getpid())
    return {
        'rss': process.memory_info().rss / 1024 / 1024,  # RSS in MB
        'vms': process.memory_info().vms / 1024 / 1024,  # VMS in MB
        'percent': process.memory_percent(),
        'timestamp': time.time()
    }

def detect_memory_leaks(current_snapshot, baseline):
    if not baseline:
        return []
    
    leaks = []
    for type_name, count, size in current_snapshot:
        # Find matching type in baseline
        baseline_item = next((item for item in baseline if item[0] == type_name), None)
        if baseline_item:
            count_increase = count / baseline_item[1] if baseline_item[1] > 0 else 1
            size_increase = size / baseline_item[2] if baseline_item[2] > 0 else 1
            
            if count_increase > leak_threshold or size_increase > leak_threshold:
                leaks.append({
                    'type': str(type_name),
                    'count_increase': f"{(count_increase - 1) * 100:.1f}%",
                    'size_increase': f"{(size_increase - 1) * 100:.1f}%",
                    'current_count': count,
                    'current_size': size
                })
    
    return sorted(leaks, key=lambda x: float(x['count_increase'].rstrip('%')), reverse=True)

def monitor_memory():
    global monitoring, memory_history
    while monitoring:
        memory_info = get_process_memory()
        memory_history.append(memory_info)
        if len(memory_history) > 100:
            memory_history.pop(0)
        time.sleep(1)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/start-monitoring', methods=['POST'])
def start_monitoring():
    global monitoring, baseline_snapshot
    if not monitoring:
        monitoring = True
        # Take baseline snapshot
        baseline_snapshot = summary.summarize(muppy.get_objects())
        thread = threading.Thread(target=monitor_memory)
        thread.daemon = True
        thread.start()
    return jsonify({'status': 'success', 'message': 'Monitoring started'})

@app.route('/api/stop-monitoring', methods=['POST'])
def stop_monitoring():
    global monitoring
    monitoring = False
    return jsonify({'status': 'success', 'message': 'Monitoring stopped'})

@app.route('/api/memory-stats')
def memory_stats():
    return jsonify({
        'history': memory_history,
        'current': get_process_memory(),
        'system': {
            'total': psutil.virtual_memory().total / 1024 / 1024,
            'available': psutil.virtual_memory().available / 1024 / 1024,
            'percent': psutil.virtual_memory().percent
        }
    })

@app.route('/api/memory-objects')
def memory_objects():
    current_snapshot = summary.summarize(muppy.get_objects())
    potential_leaks = detect_memory_leaks(current_snapshot, baseline_snapshot)
    
    return jsonify({
        'summary': [{'type': str(item[0]), 'count': item[1], 'size': item[2]} for item in current_snapshot],
        'potential_leaks': potential_leaks
    })

@app.route('/api/gc-collect', methods=['POST'])
def gc_collect():
    collected = gc.collect()
    return jsonify({
        'collected': collected,
        'message': f'Garbage collector collected {collected} objects'
    })

if __name__ == '__main__':
    app.run(debug=True, port=5000) 