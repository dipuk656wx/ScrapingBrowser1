# FastAPI Chrome Server

A FastAPI server that manages a persistent Chrome instance to fetch web pages with automatic Cloudflare bypass capability. Handles up to 10 concurrent requests.

## Features

- **Fresh Chrome per Request**: Each request launches its own Chrome instance for complete isolation
- **True Parallel Processing**: Up to 10 concurrent Chrome instances for simultaneous requests
- **Cloudflare Bypass**: Automatic detection and bypass using Tab+Space technique
- **Timeout Handling**: Returns partial content if page doesn't fully load within timeout
- **Simple API**: Single POST endpoint for fetching pages

## Requirements

```bash
pip install fastapi uvicorn undetected-chromedriver selenium pydantic
```

## Configuration

Edit `config.py` to configure Cloudflare bypass behavior:

```python
class Cofiguration:
    cloudflare_max_attempts = 20  # Maximum attempts to bypass Cloudflare
```

## Running the Server

With display server (xvfb):
```bash
xvfb-run -a python3 fastapi_chrome_server.py
```

Or if display is already set:
```bash
python3 fastapi_chrome_server.py
```

Server will start on `http://0.0.0.0:8000`

## API Usage

### Endpoint

**POST** `/fetch`

### Request Body

```json
{
  "url": "https://example.com",
  "timeout": 30
}
```

Parameters:
- `url` (required): The URL to fetch
- `timeout` (optional): Timeout in seconds (default: 30)

### Response

```json
{
  "success": true,
  "html": "<!DOCTYPE html>...",
  "final_url": "https://example.com",
  "cloudflare_bypassed": false,
  "error": null
}
```

Fields:
- `success`: Whether the fetch was successful
- `html`: HTML content of the page (or partial content on timeout)
- `final_url`: Final URL after redirects
- `cloudflare_bypassed`: Whether Cloudflare challenge was detected and bypassed
- `error`: Error message if any

## Example Usage

### Using cURL

```bash
curl -X POST "http://localhost:8000/fetch" \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com", "timeout": 20}'
```

### Using Python

```python
import requests

response = requests.post(
    "http://localhost:8000/fetch",
    json={"url": "https://example.com", "timeout": 30}
)

result = response.json()
print(f"Success: {result['success']}")
print(f"HTML length: {len(result['html'])}")
```

### Using Test Client

```bash
python3 test_client.py
```

## How It Works

1. **Request Received**: Acquires semaphore slot (max 10 concurrent Chrome instances)
2. **Launch Chrome**: Launches a fresh, dedicated Chrome instance for this request
3. **Navigate**: Loads the requested URL
4. **Cloudflare Check**: Detects and bypasses Cloudflare challenge if present
5. **Wait**: Waits for page to load or timeout
6. **Extract**: Gets HTML content and final URL
7. **Cleanup**: Closes the Chrome instance immediately
8. **Response**: Returns result to client

## Concurrency

- Maximum 10 concurrent Chrome instances via `asyncio.Semaphore`
- Each request gets its own isolated Chrome process
- True parallel processing—all requests run simultaneously
- Chrome instances are automatically cleaned up after each request
- No state sharing between requests

## Error Handling

- If page doesn't load completely within timeout, returns partial HTML
- If Chrome fails to initialize, server starts but requests will fail
- If tab closing fails, error is logged but doesn't affect response
- All tabs are isolated to prevent interference between concurrent requests

## Cloudflare Bypass

The server automatically detects Cloudflare challenges by checking for:
- "Verifying you are human"
- "Just a moment"

If detected, it uses the Tab+Space technique:
1. Sends TAB key
2. Waits 0.3 seconds
3. Sends SPACE key
4. Checks if challenge is bypassed
5. Repeats up to `cloudflare_max_attempts` times (configurable)

## Stopping the Server

Press `Ctrl+C` to gracefully shutdown. The server will:
1. Stop accepting new requests
2. Wait for ongoing requests to complete (all Chrome instances shut down)
3. Exit cleanly
