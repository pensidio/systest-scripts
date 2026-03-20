import requests
import urllib3
import os
import json
from requests_toolbelt.multipart.encoder import MultipartEncoder, MultipartEncoderMonitor

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# --- Config ---
#ver = "1.64.6-E-29"
venice_ip = "10.30.15.167"
#venice_ip = "10.30.28.43"
username = "admin"
password = "Systest-1$"
bundle_name = f"psm_upgrade_bundle_{ver}.tar"
vfile = f'/vol/builds/hourly/{ver}/sw/output/bundle/{bundle_name}'
#vfile = "/local/vinodcy/bundle.tar"

def upload_callback(monitor):
    progress = (monitor.bytes_read / monitor.len) * 100
    print(f"\rUploading: {progress:.2f}% ({monitor.bytes_read // 1048576}MB / {monitor.len // 1048576}MB)", end="")

def clean_existing_image(session, base_url):
    """Checks for and deletes the image if it already exists to avoid 409."""
    # Note: Adjust this URL based on your specific Venice API for listing images
    list_url = f"{base_url}/objstore/v1/images/" 
    
    print(f"Checking for existing image: {bundle_name}...")
    res = session.get(list_url)
    
    if res.ok:
        images = res.json().get('items', [])
        for img in images:
            if img.get('meta', {}).get('name') == bundle_name:
                print(f"Conflict found. Deleting existing image {bundle_name}...")
                del_url = f"{list_url}{bundle_name}"
                session.delete(del_url)
    else:
        print("Could not verify existing images (or list is empty). Proceeding anyway...")

def upload_bundle():
    session = requests.Session()
    session.verify = False 
    base_url = f"https://{venice_ip}:443"

    # 1. Login
    login_res = session.post(f"{base_url}/v1/login", 
                             json={"username": username, "password": password, "tenant": "default"})
    if not login_res.ok:
        print("Login failed."); return

    # 2. Cleanup (The fix for 409)
    clean_existing_image(session, base_url)

    # 3. Upload
    print(f"\nPreparing stream for {vfile}...")
    encoder = MultipartEncoder(fields={'file': (bundle_name, open(vfile, 'rb'), 'application/octet-stream')})
    monitor = MultipartEncoderMonitor(encoder, upload_callback)

    try:
        response = session.post(
            f"{base_url}/objstore/v1/uploads/images/", 
            data=monitor, 
            headers={'Content-Type': monitor.content_type},
            timeout=(60, 3600)
        )
        print(f"\nFinal Server Response: {response.status_code}")
        print(json.dumps(response.json(), indent=2))
    except Exception as e:
        print(f"\nAn error occurred: {e}")

if __name__ == "__main__":
    upload_bundle()
