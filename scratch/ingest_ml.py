import requests

def upload_file():
    url = "http://localhost:8000/upload?content_type=theory"
    file_path = r"c:\Users\ROG\OneDrive\resonance_engin\resonance_engin\data\ml_course\ch01_introduction_to_ml.txt"
    
    with open(file_path, "rb") as f:
        files = {"file": f}
        # In case the backend needs JULES_API_KEY
        headers = {"x-jules-token": "1"} # Just in case
        try:
            print(f"Uploading {file_path} to {url}...")
            response = requests.post(url, files=files, headers=headers)
            print(f"Status Code: {response.status_code}")
            print(f"Response: {response.text}")
        except Exception as e:
            print(f"Error: {e}")

if __name__ == "__main__":
    upload_file()
