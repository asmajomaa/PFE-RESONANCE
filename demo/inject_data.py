
import requests
import os
import sys
import io

# Force UTF-8 for Windows console
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

def upload_test_data():
    url = "http://localhost:8000/upload"
    files = [
        ("file", ("linear_regression.txt", "Linear regression is a linear approach for modelling the relationship between a scalar response and one or more explanatory variables. In the case of one explanatory variable it is called simple linear regression.")),
        ("file", ("gradient_descent.txt", "Gradient descent is a first-order iterative optimization algorithm for finding a local minimum of a differentiable function. To find a local minimum of a function using gradient descent, one takes steps proportional to the negative of the gradient.")),
        ("file", ("ml_intro.txt", "Machine learning is the study of computer algorithms that improve automatically through experience and by the use of data. It is seen as a part of artificial intelligence."))
    ]
    
    print("🚀 Uploading test sources to Resonance Engine...")
    for field, (name, content) in files:
        response = requests.post(url, files={field: (name, content)}, data={"content_type": "theory"})
        if response.status_code == 200:
            print(f"✅ Uploaded: {name}")
        else:
            print(f"❌ Failed: {name} - {response.text}")

if __name__ == "__main__":
    upload_test_data()
