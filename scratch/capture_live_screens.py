import asyncio
from pyppeteer import launch
import os

async def main():
    print("Launching browser...")
    # Using --no-sandbox because some environments require it
    browser = await launch(headless=True, args=['--no-sandbox'])
    page = await browser.newPage()
    await page.setViewport({'width': 1280, 'height': 800})
    
    # Ensure artifacts directory exists
    os.makedirs('artifacts', exist_ok=True)
    
    print("Step 1: Capturing Login Page...")
    try:
        await page.goto('http://localhost:3000/login-student', {'waitUntil': 'networkidle0'})
        await asyncio.sleep(3) # Wait for animations
        await page.screenshot({'path': 'artifacts/live_login_page.png'})
        print("✓ Login Page Screenshot Saved to artifacts/live_login_page.png")
    except Exception as e:
        print(f"✗ Failed to capture Login Page: {e}")

    print("Step 2: Performing Login...")
    try:
        await page.type('input[type="email"]', 'student@resonance.dev')
        await page.type('input[type="password"]', 'student123')
        await page.click('button[type="submit"]')
        print("Waiting for dashboard redirect...")
        await asyncio.sleep(8) # Long wait for auth and redirect
        
        await page.screenshot({'path': 'artifacts/live_dashboard.png'})
        print("✓ Dashboard Screenshot Saved to artifacts/live_dashboard.png")
        
        print("Step 3: Capturing Quiz Page...")
        await page.goto('http://localhost:3000/student/quiz?node=0', {'waitUntil': 'networkidle0'})
        await asyncio.sleep(5)
        await page.screenshot({'path': 'artifacts/live_quiz_page.png'})
        print("✓ Quiz Page Screenshot Saved to artifacts/live_quiz_page.png")
        
    except Exception as e:
        print(f"✗ Auth flow failed: {e}")
        # Take an error screenshot
        await page.screenshot({'path': 'artifacts/error_state.png'})
    
    await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
