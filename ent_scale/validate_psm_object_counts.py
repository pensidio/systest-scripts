"""
This script is used to store and validate the counts of different types of resources on PSM
It uses the PSM REST API to count the resources and stores the counts in a local file. The counts can be validated against a stored snapshot.
It expects the PSM's IP address, and the desired action (store or validate) as command line arguments. The PSM credentials are taken from environment variables.
"""

import argparse
import json
import os
import requests
from datetime import datetime
import sys
import csv
# sys.path.insert(0, "{0}".format(os.environ["PEN_SYSTEST"]))
# from lib.venice_spec_mapping import uri_mapping

import urllib3
urllib3.disable_warnings()


import functools

def log_function_data(func):
    """
    This decorator logs argument values and the return value every time a function is called.
    """
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        # Print function name and arguments
        print(f"Calling {func.__name__} with positional arguments {args} and keyword arguments {kwargs}")

        # Call the function and store the result
        result = func(*args, **kwargs)

        # Print the return value
        print(f"{func.__name__} returned {result}")

        return result

    return wrapper

# The IP address of the PSM. This will be set after parsing the command line arguments.
PSM_IP = None

# A requests session which will be used to make the API calls.
session = requests.Session()

# The types of resources and their corresponding URIs on the PSM.

# placeholders = {
#     "tenant": "default",
#     "api_version": "v1",
# }
# # RESOURCES = {k: f"configs/{v}" % placeholders for k, v in uri_mapping.items()}
# # RESOURCES.pop("login", None)  # login is not a resource"
# # RESOURCES.pop("fwlog", None)

objects = ["DistributedServiceCard", "Host", "Workload", "NetworkSecurityPolicy", "PolicyDistributionTarget", "Alert",  "NetworkInterface",  "App", "Network"]

def create_uri_mapping(file_path):
    """Reads a CSV file containing object URI mappings and returns a dictionary."""
    uri_mapping = {}
    with open(file_path, 'r') as f:
        reader = csv.DictReader(f, delimiter='\t')
        for row in reader:
            uri_mapping[row['Object']] = row['URI']
    return uri_mapping

uri_mapping = create_uri_mapping("psm_obj_uri_mapping.txt")
RESOURCES = {k:v for k, v in uri_mapping.items() if k in objects}

print("RESOURCES: {0}".format(RESOURCES))
def authenticate():
    """
    Authenticates with the PSM using the username and password provided as environment variables.
    The access token received from the PSM is added to the session headers for subsequent API calls.
    """
    # username = os.getenv("PSM_USERNAME")
    # password = os.getenv("PSM_PASSWORD")
    # if not username or not password:
    #     raise ValueError(
    #         "Both PSM_USERNAME and PSM_PASSWORD environment variables must be set."
    #     )

    # response = session.post(
    #     f"http://{PSM_IP}/api/v1/login",
    #     json={"username": username, "password": password},
    # )
    base_url = f"https://{PSM_IP}:443"
    auth_payload = {"username": "admin", "tenant": "default", "password": "Systest-1$"}
    session.verify = False
    session.headers = {"Content-Type": "application/json"}
    response = session.post(f"{base_url}/v1/login", json=auth_payload)

# @log_function_data
def count_resource(resource_uri):
    """
    Counts the number of instances of a resource on the PSM.
    :param resource_uri: The URI of the resource on the PSM.
    :return: The count of the resource.
    """
    params = {
            'from': 1,
            'max-results': 1,
        }
    try:
        print("Getting total-count for resource: {0}".format(resource_uri))

        """
        first try pagination URI otherwise we get following error with large number of objects

        {
            "kind": "",
            "result": {},
            "message": [
                "rpc error: code = ResourceExhausted desc = grpc: trying to send message larger than max (113700257 vs. 52428800)"
            ],
            "code": 413
        }
        """
        response = session.get(f"http://{PSM_IP}/{resource_uri}", params=params)
        print("response: {0}".format(response))
        # handle error if pagination is not supported
        if response.status_code == 404:
            print("Pagination is not supported for resource: {0}".format(resource_uri))
        response.raise_for_status()

    except Exception as e:
        return False
        # response = session.get(f"http://{PSM_IP}/{resource_uri}")

    try:
        data = response.json()
    except ValueError:
        print(f"Could not decode response: {response.text}")
        sys.exit(1)

    # if total-count is available in response, use it directly
    if 'list-meta' in data and 'total-count' in data['list-meta']:
        return data['list-meta']['total-count']
    else:
        print("total-count is not available in response for resource: {0}".format(resource_uri))
        return False


def get_resource_counts():
    """
    Counts the number of instances of all resources on the PSM.
    :return: A dictionary containing the counts of all resources.
    """
    counts = {}
    for resource, uri in RESOURCES.items():
        resource_count = count_resource(uri)
        if resource_count:
            counts[resource] = {"count": resource_count, "uri": uri}
    return counts

def store_resource_counts(snapshot_name=None):
    """
    Stores the counts of all resources to a local file.
    :param snapshot_name: The name of the snapshot. If not provided, current date and time will be used.
    """
    counts = {}
    for resource, uri in RESOURCES.items():
        resource_count = count_resource(uri)
        if resource_count:
            counts[resource] = {"count": resource_count, "uri": uri}

    snapshot_name = (
        snapshot_name or f'snapshot_{datetime.now().strftime("%Y%m%d_%H%M%S")}'
    )
    try:
        with open("resource_counts.json", "r") as f:
            data = json.load(f)
    except FileNotFoundError:
        data = {}

    data[snapshot_name] = counts

    with open("resource_counts.json", "w") as f:
        json.dump(data, f)

    print(f"Saved snapshot: {snapshot_name}")

def validate_resource_counts(snapshot_name=None):
    """
    Validates the current counts of resources against a stored snapshot.
    :param snapshot_name: The name of the snapshot. If not provided, the latest snapshot will be used.
    """
    with open("resource_counts.json", "r") as f:
        data = json.load(f)

    if snapshot_name is None:
        snapshot_name = max(data.keys())

    stored_counts = data[snapshot_name]
    current_counts = {}
    for resource, data in stored_counts.items():
        current_counts[resource] = {
            "count": count_resource(data["uri"]),
            "uri": data["uri"],
        }

    if stored_counts == current_counts:
        print("Validation passed: resource counts match.")
    else:
        print("Validation failed: resource counts do not match.")
        print(f"Stored counts: {stored_counts}")
        print(f"Current counts: {current_counts}")

def reset_snapshot_file():
    """
    Resets the snapshot file to an empty state.
    """
    with open('resource_counts.json', 'w') as f:
        json.dump({}, f)

    print('Reset snapshot file.')

def print_snapshot_file():
    """
    Pretty prints the current snapshot file.
    """
    with open('resource_counts.json', 'r') as f:
        data = json.load(f)

    print(json.dumps(data, indent=4))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Resource Counts Collector/Validator")
    parser.add_argument("-ip", "--psm_ip", help="IP address of the PSM")
    parser.add_argument("-a", "--action", choices=["store", "validate","print","reset"], default="store", help="Action to perform")
    parser.add_argument(
        "-s",
        "--snapshot",
        help="Snapshot name. If not given, current date and time will be used.",
    )
    args = parser.parse_args()
    if not args.psm_ip:
        args.psm_ip = "10.30.28.43"

    PSM_IP = args.psm_ip

    if args.action == "store":
        authenticate()
        store_resource_counts(args.snapshot)
    elif args.action == "validate":
        authenticate()
        validate_resource_counts(args.snapshot)
    elif args.action == 'reset':
        reset_snapshot_file()
    elif args.action == 'print':
        authenticate()
        print(json.dumps(get_resource_counts(), indent=4))
