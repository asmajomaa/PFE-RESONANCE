from presidio_analyzer import AnalyzerEngine
try:
    analyzer = AnalyzerEngine()
    print("Analyzer initialized successfully")
except Exception as e:
    print(f"Analyzer initialization failed: {e}")
