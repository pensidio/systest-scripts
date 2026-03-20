"""
This script checks the count of network interfaces for each DSC registered on PSM and reports the DSC's not having all the 5 interfaces expected.
Usage:
    python3 check_dsc_interfaces.py <psm_ip>
"""
import requests
import json
import argparse
import urllib3
# Suppress warnings due to unverified HTTPS requests
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

def get_dsc_interface_count(psm_ip):
    s = requests.session()

    # Login request
    data = {"username": "admin", "tenant": "default", "password": "Systest-1$"}
    # auth_payload = {"username": "admin", "password": "Systest-1$"}
    s.headers = {"Content-Type": "application/json"}
    # self.session.post(f"{self.base_url}/v1/login", json=auth_payload)
    url = f"https://{psm_ip}/v1/login"
    r = s.post(url, data=json.dumps(data), verify=False)

    if r.status_code != 200:
        print(f"Failed to login to PSM at {psm_ip}, please check your credentials")
        return

    # Get all DSCs and initialize interface count to 0
    url = f"https://{psm_ip}/configs/cluster/v1/distributedservicecards"
    r = s.get(url, verify=False)
    dscs = r.json()['items']
    dsc_interface_count = {}
    for dsc in dscs:
        dsc_interface_count[dsc['spec']['id']] = 0

    # Count interfaces for each DSC
    url = f"https://{psm_ip}/configs/network/v1/networkinterfaces"
    r = s.get(url, verify=False)
    interfaces = r.json()['items']
    for interface in interfaces:
        dsc_interface_count[interface['status']['dsc-id']] += 1

    # Print DSCs with less than 5 interfaces
    for dsc, count in dsc_interface_count.items():
        if count < 5:
            print(f"{dsc} has {count} interface(s)")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Check DSC interface count.')
    parser.add_argument('psm_ip', help='The IP address of PSM')
    args = parser.parse_args()

    get_dsc_interface_count(args.psm_ip)
