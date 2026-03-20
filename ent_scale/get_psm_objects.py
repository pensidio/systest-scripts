import requests
import os
import csv
import json
import logging
import argparse
import urllib3
# Suppress warnings due to unverified HTTPS requests
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Initialize logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create the parser
parser = argparse.ArgumentParser(description='Get PSM objects')

# Define arguments
parser.add_argument('--psm_ip', type=str, default='10.30.28.43',
                    help='IP address of the PSM')
parser.add_argument('--output_dir', type=str, default='psm_objects',
                    help='Directory to save output files')

# Parse the arguments
args = parser.parse_args()

# Define login details
login_data = {
    "username": "admin",
    "tenant": "default",
    "password": "Systest-1$"
}

# Create the output directory if it does not exist
os.makedirs(args.output_dir, exist_ok=True)

# Start a session
with requests.Session() as session:
    session.post(f"https://{args.psm_ip}/v1/login", json=login_data, verify=False)

    # Read the psm_obj_uri_mapping.txt file line by line
    with open('psm_obj_uri_mapping.txt', 'r') as file:
        csv_reader = csv.reader(file, delimiter='\t')
        next(csv_reader)  # skip header

        for row in csv_reader:
            object, uri = row
            try:
                response = session.get(f"https://{args.psm_ip}{uri}", verify=False)
                response.raise_for_status()
            except requests.HTTPError as err:
                logger.error(f"HTTP request failed for {object} with error: {err}")
                continue

            # Save response to a file in the output directory
            try:
                with open(f"{args.output_dir}/{object}.json", 'w') as output_file:
                    json.dump(response.json(), output_file, indent=4)
            except Exception as err:
                logger.error(f"Failed to write to file for {object} with error: {err}")
