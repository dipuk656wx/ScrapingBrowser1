from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import undetected_chromedriver as uc
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.keys import Keys
import asyncio
import time
import atexit
import signal
from config import Cofiguration
from contextlib import asynccontextmanager

# Semaphore to limit concurrent Chrome instances to 10
_semaphore = asyncio.Semaphore(10)  # Max 10 concurrent Chrome instances


class FetchRequest(BaseModel):
    url: str
    timeout: int = 30  # Default 30 seconds


class FetchResponse(BaseModel):
    success: bool
    html: str | None
    final_url: str | None
    cloudflare_bypassed: bool
    error: str | None


def launch_fresh_chrome():
    """Launch a fresh Chrome driver instance"""
    try:
        print("[*] Launching fresh Chrome driver...")
        
        options = uc.ChromeOptions()
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-gpu")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-software-rasterizer")
        options.add_argument("--disable-plugins")
        options.add_argument("--no-default-browser-check")
        options.add_argument("--no-first-run")
        options.add_argument("--window-size=1920,1080")
        
        driver = uc.Chrome(
            options=options,
            version_main=None,
            use_subprocess=True
        )
        
        driver.set_page_load_timeout(100)
        print("[+] Fresh Chrome driver launched successfully")
        return driver
        
    except Exception as e:
        print(f"[-] Failed to launch Chrome driver: {e}")
        return None


def close_chrome(driver):
    """Close Chrome driver instance"""
    try:
        if driver:
            print("[*] Closing Chrome driver...")
            driver.quit()
            print("[+] Chrome driver closed")
    except Exception as e:
        print(f"[!] Error closing driver: {e}")


def bypass_cloudflare(driver, max_attempts=20):
    """Bypass Cloudflare challenge using Tab+Space technique"""
    print("[*] Checking for Cloudflare challenge...")
    
    attempts = 0
    last_check_time = time.time()
    
    while attempts < max_attempts:
        try:
            current_time = time.time()
            
            if current_time - last_check_time >= 3:
                attempts += 1
                
                page_source = driver.page_source
                
                # Check if Cloudflare challenge is present
                if "Verifying you are human" not in page_source and "Just a moment" not in page_source:
                    print("[+] No Cloudflare challenge detected or already bypassed")
                    return True
                
                print(f"[*] Cloudflare detected - Attempt {attempts}/{max_attempts}: Sending Tab + Space...")
                
                actions = ActionChains(driver)
                actions.send_keys(Keys.TAB).perform()
                time.sleep(0.3)
                actions.send_keys(Keys.SPACE).perform()
                
                time.sleep(2)
                
                # Check if challenge passed
                page_source = driver.page_source
                if "Verifying you are human" not in page_source and "Just a moment" not in page_source:
                    print("[+] Cloudflare challenge bypassed!")
                    return True
                
                last_check_time = current_time
            
            time.sleep(0.5)
            
        except Exception as e:
            print(f"[-] Error during Cloudflare bypass: {e}")
            return False
    
    print(f"[-] Failed to bypass Cloudflare after {max_attempts} attempts")
    return False


async def fetch_url(url: str, timeout: int):
    """Fetch URL using a fresh Chrome instance with Cloudflare bypass"""
    driver = None
    
    try:
        # Launch fresh Chrome driver in thread pool
        driver = await asyncio.to_thread(launch_fresh_chrome)
        
        if driver is None:
            return FetchResponse(
                success=False,
                html=None,
                final_url=None,
                cloudflare_bypassed=False,
                error="Failed to launch Chrome driver"
            )
        
        def _fetch():
            print(f"[*] Navigating to: {url}")
            driver.get(url)
            
            # Initial wait for page load
            time.sleep(3)
            
            # Check for Cloudflare and bypass if needed
            cloudflare_bypassed = False
            page_source = driver.page_source
            
            if "Verifying you are human" in page_source or "Just a moment" in page_source:
                max_attempts = getattr(Cofiguration, 'cloudflare_max_attempts', 20)
                cloudflare_bypassed = bypass_cloudflare(driver, max_attempts)
            
            # Wait for remaining timeout
            start_time = time.time()
            while time.time() - start_time < timeout:
                time.sleep(1)
                # Check if page is still loading
                ready_state = driver.execute_script("return document.readyState")
                if ready_state == "complete":
                    break
            
            # Get final HTML and URL
            final_html = driver.page_source
            final_url = driver.current_url
            
            return final_html, final_url, cloudflare_bypassed
        
        # Execute fetch in thread pool
        html, final_url, cloudflare_bypassed = await asyncio.to_thread(_fetch)
        
        return FetchResponse(
            success=True,
            html=html,
            final_url=final_url,
            cloudflare_bypassed=cloudflare_bypassed,
            error=None
        )
        
    except Exception as e:
        print(f"[-] Error fetching URL: {e}")
        
        return FetchResponse(
            success=False,
            html=None,
            final_url=None,
            cloudflare_bypassed=False,
            error=str(e)
        )
    
    finally:
        # Always close the driver
        if driver:
            await asyncio.to_thread(close_chrome, driver)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events"""
    # Startup
    print("[*] Starting FastAPI server...")
    print("[+] Server ready to accept requests (launching fresh Chrome per request)")
    
    yield
    
    # Shutdown
    print("[*] Shutting down server...")


app = FastAPI(lifespan=lifespan)


@app.post("/fetch", response_model=FetchResponse)
async def fetch_page(request: FetchRequest):
    """
    Fetch a URL with Cloudflare bypass capability
    
    - **url**: The URL to fetch
    - **timeout**: Timeout in seconds (default: 30)
    
    Each request launches a fresh Chrome instance, allowing true parallel processing
    up to 10 concurrent requests.
    """
    async with _semaphore:  # Limit to 10 concurrent Chrome instances
        print(f"[*] Received request for URL: {request.url} (timeout: {request.timeout}s)")
        response = await fetch_url(request.url, request.timeout)
        print(f"[+] Request completed - Success: {response.success}")
        return response


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
