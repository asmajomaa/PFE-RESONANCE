import os
import requests
from bs4 import BeautifulSoup
import re
import urllib.parse

# Define the courses and their base URLs
COURSES = {
    "CS50x": "https://cs50.harvard.edu/x/2024/weeks/",
    "CS50P": "https://cs50.harvard.edu/python/2022/weeks/",
    "CS50AI": "https://cs50.harvard.edu/ai/2024/weeks/",
    "CS50Web": "https://cs50.harvard.edu/web/2020/weeks/",
    "CS50SQL": "https://cs50.harvard.edu/sql/2024/weeks/",
    "CS50Cyber": "https://cs50.harvard.edu/cybersecurity/2023/weeks/"
}

DOWNLOAD_DIR = os.path.abspath("harvard_pdfs")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

def download_file(url, folder):
    if not url:
        return
    filename = os.path.basename(urllib.parse.urlparse(url).path)
    if not filename.endswith(".pdf"):
        return
    
    filepath = os.path.join(folder, filename)
    if os.path.exists(filepath):
        print(f"Skipping {filename}, already exists.")
        return

    print(f"Downloading {url}...")
    try:
        response = requests.get(url, stream=True, timeout=10)
        if response.status_code == 200:
            with open(filepath, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
            print(f"Saved to {filepath}")
        else:
            print(f"Failed to download {url}: Status {response.status_code}")
    except Exception as e:
        print(f"Error downloading {url}: {e}")

def scrape_course(course_name, base_url):
    print(f"\n--- Scrapping {course_name} ---")
    course_dir = os.path.join(DOWNLOAD_DIR, course_name)
    os.makedirs(course_dir, exist_ok=True)

    try:
        response = requests.get(base_url, timeout=10)
        if response.status_code != 200:
            print(f"Could not reach {base_url}")
            return
        
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # Find all week links
        week_links = []
        for a in soup.find_all('a', href=True):
            href = a['href']
            full_url = urllib.parse.urljoin(base_url, href)
            
            # Check if the joined URL is a subpage of the current weeks page
            # e.g., https://cs50.harvard.edu/x/2024/weeks/0/
            if full_url.startswith(base_url) and full_url != base_url:
                if full_url not in week_links:
                    week_links.append(full_url)

        print(f"Found {len(week_links)} week pages.")

        for week_url in week_links:
            print(f"Processing week: {week_url}")
            week_resp = requests.get(week_url, timeout=10)
            if week_resp.status_code != 200:
                continue
            
            week_soup = BeautifulSoup(week_resp.text, 'html.parser')
            # Find all links in the week page
            for a in week_soup.find_all('a', href=True):
                href = a['href']
                full_url = urllib.parse.urljoin(week_url, href)
                
                # Download PDF if found
                if full_url.lower().endswith(".pdf") or ("cdn.cs50.net" in full_url and ".pdf" in full_url):
                    download_file(full_url, course_dir)
                    
    except Exception as e:
        print(f"Error processing {course_name}: {e}")

if __name__ == "__main__":
    for name, url in COURSES.items():
        scrape_course(name, url)
    print("\nAll done!")
