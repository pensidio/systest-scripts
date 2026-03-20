import os
import sys
import logging
import urllib3
import json
import pprint

# Ensure custom path is set for venice_utils
sys.path.insert(0, '{0}'.format(os.environ.get('PEN_SYSTEST', '')))
import lib.venice_utils as venice_utils

# Setup Logging
logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# --- Request Payload Sample ---
POLICY_PAYLOAD = {
    "kind": "NetworkSecurityPolicy",
    "api-version": "v1",
    "meta": {
        "name": "residue_2",
        "tenant": "default",
        "namespace": "default",
        "generation-id": "7",
        "resource-version": "109670444",
        "uuid": "0629501c-747f-45ae-8099-671a8759c26c",
        "self-link": "/configs/security/v1/tenant/default/networksecuritypolicies/residue_2"
    },
    "spec": {
        "attach-tenant": True,
        "rules": [
            # ... Your provided rules go here ...
            {"apps": ["DHCP", "DNS", "FTP", "HTTP", "ICMP_REPLY", "ICMP_REQUEST", "SSH", "TFTP"], "action": "permit", "from-ip-addresses": ["51.0.2.21", "51.0.2.31", "51.1.2.21", "51.1.2.31", "51.3.1.11", "51.3.100.11", "51.3.101.11", "51.3.102.11", "51.0.1.11"], "to-ip-addresses": ["any"], "name": "rhel_as_server", "disable": True, "id": 1},
            {"proto-ports": [{"protocol": "tcp", "ports": "5201,5301"}, {"protocol": "udp", "ports": "5201,5301"}], "action": "permit", "from-ip-addresses": ["51.0.2.21", "51.0.2.31", "51.1.2.21", "51.1.2.31", "51.3.1.11", "51.3.100.11", "51.3.101.11", "51.3.102.11", "51.0.1.11", "51.0.4.11", "51.1.1.11"], "to-ip-addresses": ["51.0.3.11", "51.1.3.11", "51.3.3.11"], "id": 2},
            # Note: I've truncated the rules for brevity; ensure you paste the full list from your payload
        ],
        "priority": 5000,
        "policy-distribution-targets": ["PDT-1", "ESX-INFRA-8"]
    }
}


# --- Configuration ---
VENICE_IP = "10.30.15.167"
USER = "admin"
PASSWORD = "Systest-1$"

def get_dse_list_from_pdt(v_robj, pdt):
    RESOURCE_PATH = '/configs/cluster/v1/tenant/default/policydistributiontargets'
    response = v_robj.robj.session.get(f"https://{VENICE_IP}{RESOURCE_PATH}", stream=True, verify=False)
    data = response.json()
    
    for item in data['items']:
        if item['meta']['name'] == pdt:
            return item['spec']['dses']

def get_dse_data(v_robj, dse):
    RESOURCE_PATH = f'/configs/cluster/v1/distributedservicecards/{dse}'
    response = v_robj.robj.session.get(f"https://{VENICE_IP}{RESOURCE_PATH}", stream=True, verify=False)
    data = response.json()
    return data['status']
    #expanded_rules = data['status']['expanded-rules-count']
    #boot_time = data['status']['last-boot-time']

def get_expanded_rule_count(v_robj, policy_name):
    RESOURCE_PATH = f"/configs/security/v1/tenant/default/networksecuritypolicies/"
    url = f"https://{VENICE_IP}{RESOURCE_PATH}"
    status_code, response_body = v_robj.get_object(RESOURCE_PATH)
    policy_data = next((item for item in response_body['items'] if item['meta']['name'] == policy_name), None)
    pdts = policy_data['spec']['policy-distribution-targets']
    rules = dict()
    for pdt in pdts:
        dses = get_dse_list_from_pdt(v_robj, pdt)
        import pdb; pdb.set_trace()
        for dse in dses:
            data = get_dse_data(v_robj, dse)
            rules[dse] = data['expanded-rules-count']
    return rules

def sync_policy(policy_name):
    # 1. Initialize Session
    log.info(f"Connecting to Venice at {VENICE_IP}...")
    v_robj = venice_utils.VeniceRestSession(log, VENICE_IP, username=USER, password=PASSWORD)
    
    # Construct full URL
    RESOURCE_PATH = f"/configs/security/v1/tenant/default/networksecuritypolicies/"
    url = f"https://{VENICE_IP}{RESOURCE_PATH}"

    # 2. GET existing policy
    log.info(f"Fetching current policy from: {RESOURCE_PATH}")

    while True:
        rules = get_expanded_rule_count(v_robj, policy_name)
        log.info("Successfully retrieved policy. Preparing to PUT back...")

        status_code, response_body = v_robj.get_object(RESOURCE_PATH)
        import pdb;pdb.set_trace()
        policy_data = next((item for item in response_body['items'] if item['meta']['name'] == policy_name), None)
        policy_data.pop('status', None)
        disabled = policy_data['spec']['rules'][0].get('disable', False)
        policy_data['spec']['rules'][0]['disable'] = not disabled
        print(f"\nUpdating the following rule in {policy_name}\n")
        pprint.pprint(policy_data['spec']['rules'][0])

        # 3. PUT the same object back
        try:
            # Note: 'response_body' is the dictionary containing the full policy JSON
            response = v_robj.robj.session.put(
                f"https://{VENICE_IP}{RESOURCE_PATH}{policy_name}", 
                json=policy_data, 
                verify=False
            )

            if response.status_code == 200:
                log.info("Successfully performed PUT request with existing data.")
            else:
                log.error(f"PUT failed. Status: {response.status_code}")
                log.error(f"Response: {response.text}")

        except Exception as e:
            log.error(f"An error occurred during PUT: {e}")

        new_rules = dict()
        for i in range(10):
            time.sleep(10)
            new_rules = get_expanded_rule_count(v_robj, policy_name)
            for dse in new_rules.keys():
                if new_rules[dse] == rules[dse]:
                    break
        for dse in new_rules.keys():
            new_rules = get_expanded_rule_count(v_robj, policy_name)
            assert new_rules[dse] != rules[dse], f"new_rules should be less than {disabled} old rules,\n{new_rules}\n{rules}"

if __name__ == "__main__":
    for p in ['residue', 'residue3']:
        sync_policy(p)


