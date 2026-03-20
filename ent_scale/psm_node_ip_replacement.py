import requests
import time
import json
import argparse


class PSMNodeReplacement:
    def __init__(self, session, base_url):
        self.base_url = base_url
        self.session = session

    def find_failed_node(self):
        print("Checking for failed nodes...")
        # Get nodes
        response = self.session.get(f"{self.base_url}/configs/cluster/v1/nodes")
        nodes = response.json()
        # print("Got nodes as : {}".format(json.dumps(nodes, indent=4)))

        # find failed node
        failed_node = ""
        for node in nodes["items"]:
            print("Processing node: {}".format(node["meta"]["name"]))
            """
            status looks like follows:
            "status": {
                "phase": "joined",
                "quorum": true,
                "conditions": [
                    {
                        "type": "healthy",
                        "status": "true",
                        "last-transition-time": "2023-06-01T07:36:11Z"
                    }
                ]
            }
            """
            if node["status"]["conditions"][0]["status"] == "true":
                print("Node {} is healthy. Skipping...".format(node["meta"]["name"]))
            else:
                failed_node = node["meta"]["name"]
        return failed_node

    def delete_node(self,  failed_node):
        response = self.session.delete(
                f"{self.base_url}/configs/cluster/v1/nodes/{failed_node}")
        return response.status_code == 200

    def update_cluster(self, failed_node, new_node):
        # Get cluster details
        response = self.session.get(f"{self.base_url}/configs/cluster/v1/cluster")
        cluster = response.json()

        # print(
        #     "Got cluster details as: {}".format(json.dumps(cluster, indent=4, sort_keys=True))
        # )
        print("Updating cluster object to use new node...")

        # Update cluster

        for i in range(len(cluster["spec"]["quorum-nodes"])):
            if cluster["spec"]["quorum-nodes"][i] == failed_node:
                cluster["spec"]["quorum-nodes"][i] = new_node

        response = self.session.put(
            f"{self.base_urlbase_url}/configs/cluster/v1/cluster", data=json.dumps(cluster)
        )

        return response.status_code == 200

    def add_new_node(self, new_node):
        # Add new node
        new_node_obj = {
            "kind": "Node",
            "api-version": "v1",
            "meta": {"name": new_node},
            "spec": {},
            "status": {"quorum": True},
        }

        response = session.post(
            f"{self.base_urlbase_url}/configs/cluster/v1/nodes", data=json.dumps(new_node_obj)
        )
        return response.status_code == 200


    def get_cluster_details(self):
        response = self.session.get(f"{self.base_url}/configs/cluster/v1/cluster")
        cluster = response.json()
        return cluster

    def get_node_details(node, self):
        response = self.session.get(f"{self.base_url}/configs/cluster/v1/nodes/{node}")
        node = response.json()
        return node

def main():
    # create parser and add arguments
    parser = argparse.ArgumentParser(description="PSM Node Replacement")
    parser.add_argument("psm_ip", type=str, help="IP address of the PSM")
    parser.add_argument(
        "--failed_node", type=str, help="IP address/host name of the failed node"
    )
    parser.add_argument("--find_failed_node", type=bool, help="Find and delete failed node")
    parser.add_argument(
        "--delete_node",
        type=bool,
        help="Delete failed node. If not set, the script only add the new node",
    )
    parser.add_argument("--new_node", type=str, help="IP address/host name of the new node")

    args = parser.parse_args()

    # Start PSM session
    session = requests.Session()
    session.verify = False
    session.headers = {"Content-Type": "application/json"}

    # Authenticate
    base_url = f"https://{args.psm_ip}:443"
    auth_payload = {"username": "admin", "tenant": "default", "password": "Systest-1$"}

    session.post(f"{base_url}/v1/login", json=auth_payload)

    node_replacement = PSMNodeReplacement(session, base_url)

    failed_node = ""

    if args.failed_node:
        failed_node = args.failed_node
    elif args.find_failed_node:
        failed_node = node_replacement.find_failed_node()

    if failed_node == "":
        print("No failed node found. Exiting...")
        exit(0)

    print(f"Got failed node as : {failed_node}")

    if args.delete_node:
        input("Confirm that above is the failed node and proceed with deletion...")
        ret = node_replacement.delete_node(failed_node)
        if not ret:
            print("Failed to delete node. Exiting...")
            exit(1)
        else:
            print("Node deleted successfully...")


    if args.new_node is None:
        args.new_node = input("Enter new node IP address/Host name: ")

    input("Press Enter to update the cluster".format(args.new_node))

    ret = node_replacement.update_cluster(failed_node, args.new_node)
    if not ret:
        print("Failed to add node. Exiting...")
        exit(1)

    print("Updated cluster object successfully...")

    # Pause for leadership change and recovery
    time.sleep(30)

    print("Polling PSM to check if cluster recovered...")
    # Repeatedly check if API server is up
    while True:
        try:
            response = session.get(f"{base_url}/configs/cluster/v1/nodes")
            if response.status_code == 200:
                break
        except requests.exceptions.RequestException as e:
            print(f"API server not up yet, retrying in 30 seconds... Error: {str(e)}")
            time.sleep(30)

    print(
        f"API server is up. To continue, please ensure that the new node {args.new_node} is up and running."
    )

    input("Press Enter to add node {}".format(args.new_node))
    ret = node_replacement.add_new_node(args.new_node)
    if not ret:
        print("Failed to add node. Exiting...")
        exit(1)

    print("New node added successfully...")


if __name__ == "__main__":
    print("""Welcome to PSM Node IP Replacement Script...
          This script will replace failed PSM node with a new node.
          It'd find the failed node, delete it, and add the new node.
          Before running this script, please ensure that the new node is up and running.""")

    input("Press Enter to continue...")
    main()