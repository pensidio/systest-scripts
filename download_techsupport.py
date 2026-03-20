import os
import sys
import logging
import urllib3

# Ensure your custom path is set
sys.path.insert(0, '{0}'.format(os.environ.get('PEN_SYSTEST', '')))
import lib.venice_utils as venice_utils

# Setup Logging
logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# --- Configuration ---
VENICE_IP = "10.30.15.167"
#VENICE_IP = "10.30.28.43"
USER = "admin"
PASSWORD = "Systest-1$"
TARGET_TS_NAME = "EP-deleted-51.0.1.11"
DOWNLOAD_DIR = f"./techsupport_{TARGET_TS_NAME}"

def download_techsupport():
    # 1. Initialize Session
    v_robj = venice_utils.VeniceRestSession(log, VENICE_IP, username=USER, password=PASSWORD)
    
    if not os.path.exists(DOWNLOAD_DIR):
        os.makedirs(DOWNLOAD_DIR)
        log.info(f"Created directory: {DOWNLOAD_DIR}")

    # 2. Get the TechSupport List
    log.info(f"Fetching techsupport list from {VENICE_IP}...")
    resource_path = '/configs/monitoring/v1/techsupport'
    ts_data = v_robj.get_object(resource_path)

    # ts_data is a tuple: (status_code, response_body_dict)
    if not isinstance(ts_data, tuple) or len(ts_data) < 2:
        log.error("Unexpected response format from get_object. Expected tuple.")
        return

    items = ts_data[1].get('items', [])
    
    # 3. Find our specific techsupport item by name
    target_item = next((item for item in items if item['meta']['name'] == TARGET_TS_NAME), None)

    if not target_item:
        log.error(f"Could not find techsupport package named: {TARGET_TS_NAME}")
        return

    # 4. Extract URIs from Status for completed nodes/DSCs
    status = target_item.get('status', {})
    uris_to_download = []

    for category in ['ctrlr-node-results', 'dsc-results']:
        results = status.get(category, {})
        for node_name, info in results.items():
            if info.get('status') == 'completed' and 'uri' in info:
                uris_to_download.append(info['uri'])
            else:
                log.warning(f"Skipping {node_name}: Status is {info.get('status', 'unknown')}")

    if not uris_to_download:
        log.error("No completed URIs found to download.")
        return

    log.info(f"Found {len(uris_to_download)} packages. Starting download...")

    # 5. Download Files using the discovered robj.session path
    for uri in uris_to_download:
        filename = uri.split('/')[-1]
        local_path = os.path.join(DOWNLOAD_DIR, filename)
        url = f"https://{VENICE_IP}{uri}"
        
        try:
            log.info(f"Requesting: {filename}")
            # Use the verified session path from Pdb
            response = v_robj.robj.session.get(url, stream=True, verify=False)
            
            if response.status_code == 200:
                with open(local_path, 'wb') as f:
                    # Stream in 1MB chunks for efficiency
                    for chunk in response.iter_content(chunk_size=1024*1024):
                        if chunk:
                            f.write(chunk)
                log.info(f"Successfully saved to: {local_path}")
            else:
                log.error(f"Download failed for {filename}. HTTP Status: {response.status_code}")
                
        except Exception as e:
            log.error(f"Exception during download of {filename}: {e}")

if __name__ == "__main__":
    download_techsupport()
