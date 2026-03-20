"""
This script contains various operations which can be used to operate and test the PSM from command line.  It can be used to excercise workflows for creating, updating and reteriving PSM objects.

Initial usecase is to test the GS workflow for PSM which consists of following steps:

A. Pre-provisioning:
    1. Create infra policy which would be applicable to all hosts
    2. Pre-register DSC with the PSM

B. Host provisioning:
    1. Power on the physical server - Let the DSC come up and register with the PSM
    2. create PDT but do not associate with the DSC until infra policy is associated with the PDT
    3. Associate infra policy with the PDT
    4. Create host specific security policy and associate with the PDT
    5. Confirm that PSM has got the policy
    7. Now only change the DSC to floware_firewall mode <- this will trigger the infra policy to be pushed to the DSC
    8. Associate DSC with it's PDT -> this will trigger the host specific policy to be pushed to the DSC
    9. Verify correct policy is pushed to the DSC
    10. We are good to go now.

C. Pre-deprovisioning (this is done outside of the script):
    1. The host is removed from the meta orchestrator
    2. All apps are removed from the host

D. Host deprovisioning:
    1. Move DSC to default PDT - now DSC should have only the infra policy
    2. Remove the PDT from the infra policy - now DSC should have no policy and we should be able to delete the PDT
    3. Delete the PDT
    4. Delete the host workload
    5. Delete the host
    7. Delete DSC
    8. Power off the physical server
"""

"""
dsc looks as follows:
[{"kind": "DistributedServiceCard", "api-version": "v1", "meta": {"name": "00ae.cd0b.32e0", "generation-id": "8", "resource-version": "7728628", "uuid": "97d56497-978f-4325-bb62-73664a9e3156", "labels": {"type": "bm"}, "creation-time": "2023-03-29T17:23:24.971095099Z", "mod-time": "2023-05-22T04:09:09.079264227Z", "self-link": "/configs/cluster/v1/distributedservicecards/00ae.cd0b.32e0"}, "spec": {"admit": true, "id": "bm11-ucs-25g-a.pensando.io", "ip-config": {}, "mgmt-mode": "network", "network-mode": "inband", "dscprofile": "useg", "fwlog-policy": {"tenant": "default"}, "enable-secure-boot": false}, "status": {"admission-phase": "admitted", "conditions": [{"type": "healthy", "status": "true", "last-transition-time": "2023-05-22T04:08:49Z"}], "serial-num": "FPN210300B7", "primary-mac": "00ae.cd0b.32e0", "ip-config": {"ip-address": "20.0.29.11/24", "default-gw": "20.0.29.1"}, "system-info": {"bios-info": {"version": "1.28.2-E-4"}, "os-info": {"type": "Linux", "kernel-release": "5.10.28", "processor": "ARMv8"}, "cpu-info": {"speed": "0.83 GHz"}, "memory-info": {"type": "hbm"}, "storage-info": {"devices": [{"serial-num": "0x3b03381f", "type": "MMC", "capacity": "15273600 Bytes", "percent-life-used-A": 10, "percent-life-used-B": 10}]}}, "interfaces": ["lo", "bond0", "oob_mnic0", "inb_mnic0", "inb_mnic1", "int_mnic0"], "DSCVersion": "1.64.0-E-1", "DSCSku": "DSC1-2S25-4H8P-S", "host": "vikram_test", "control-plane-status": {"last-updated-time": "2023-05-22T04:08:49.471452273Z"}, "num-mac-address": 24, "inband-ip-config": {"ip-address": "20.0.29.11/24", "default-gw": "20.0.29.1"}, "secure-booted": false, "alom-present": false, "package-type": "dsc"}}]
"""
import itertools
import sys
from typing import Any, Callable
import requests
import json
import argparse
from netaddr import EUI, mac_unix_expanded
import yaml
import inspect
import copy

try:
    from yaml import CLoader as Loader
except ImportError:
    from yaml import FullLoader as Loader
import urllib3
import re
import os

urllib3.disable_warnings()


# psm_client.py
import requests
import json

import functools
import logging

debug = True

# making sim_host and g_topology_dict global to keep method signatures simple
g_sim_hosts = None
g_topology_dict = None

# Create a custom logger
logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.DEBUG)
# Create handlers
f_handler = logging.FileHandler("psm_client.log")
f_handler.setLevel(logging.DEBUG)
# Create formatters and add it to handlers
f_format = logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
f_handler.setFormatter(f_format)

# Add handlers to the logger
logger.addHandler(f_handler)
logging.getLogger().handlers = []


def debug_requests(response):
    print("=== Request ===")
    print(f"Request URL: {response.url}\n")
    print("Request Headers:")
    for key, value in response.request.headers.items():
        print(f"{key}: {value}")
    if response.request.body:
        print("Body: ", response.request.body)

    print("\n")

    print("=== Response ===")
    print("Response Headers:")
    for key, value in response.headers.items():
        print(f"{key}: {value}")
    print("\n")

    print(f"Response Status Code: {response.status_code}\n")
    if response.text:
        print(
            "Body: ", response.text[:200]
        )  # truncate body to avoid printing huge responses
    # print(f'Response Body: {response.text}\n')


class AddSecurityPolicy:
    def __init__(self, psm_client, policy):
        self.psm_client = psm_client
        self.policy = policy

    def __enter__(self):
        self.psm_client.create_policy(self.policy)

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.psm_client.delete_policy(self.policy)


class LoggingMeta(type):
    def __new__(cls, name: str, bases: tuple, attrs: dict) -> type:
        for attr_name, attr_value in attrs.items():
            if callable(attr_value):
                attrs[attr_name] = cls.wrap_method(attr_name, attr_value)
        return super().__new__(cls, name, bases, attrs)

    @staticmethod
    def wrap_method(name: str, method: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(method)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            if debug:
                logger.debug(
                    f"Method {name} called with args: {args}, kwargs: {kwargs}"
                )
            return method(*args, **kwargs)

        return wrapper


class PsmClient(metaclass=LoggingMeta):
    # class PsmClient:
    def __init__(self, base_url, auth_payload):
        self.base_url = base_url
        self.session = requests.Session()
        self.session.verify = False
        self.session.headers = {"Content-Type": "application/json"}
        self.session.post(f"{self.base_url}/v1/login", json=auth_payload)
        self.dscs = self.get_dscs()
        # self.policies = self.get_policies()
        # self.pdts = self.get_pdts()

    def get(self, uri):  # sourcery skip: raise-specific-error
        return self.session.get(f"{self.base_url}{uri}")

    def post(self, uri, payload):
        return self.session.post(f"{self.base_url}{uri}", json=payload)

    def put(self, uri, payload):
        if isinstance(payload, str):
            return self.session.put(f"{self.base_url}{uri}", data=payload)
        else:
            return self.session.put(f"{self.base_url}{uri}", json=payload)

    def delete(self, uri):
        return self.session.delete(f"{self.base_url}{uri}")

    def _get_items(self, arg0):
        resp = self.get(arg0)
        try:
            dscs = json.loads(resp.text)
        except ValueError:
            print(f"Could not decode response: {resp.text}")
            sys.exit(1)
        logger.info(f"Got {len(dscs['items'])} items")
        return dscs["items"]

    def get_cluster(self, print_response=False):
        resp = self.get("/configs/cluster/v1/cluster")
        if print_response:
            print(resp.text)
        return resp

    def get_dscs(self):
        # dsc_items = self._get_items("/configs/cluster/v1/distributedservicecards")
        # return {item['dsc_id']: item for item in dsc_items}
        return self._get_items("/configs/cluster/v1/distributedservicecards")

    # Update the list of DSCs
    def update_dscs(self):
        self.dscs = self.get_dscs()

    def delete_dsc(self, xdsc):
        ret = self.delete(xdsc["meta"]["self-link"])
        self.dscs = [
            dsc for dsc in self.dscs if xdsc["spec"]["id"] not in dsc["spec"]["id"]
        ]
        return ret

    def check_propagation_status(self, resource_id):
        """
        Checks the propagation status of NSP.
        """
        nsp = self.get(resource_id).json()
        if (
            nsp["spec"]["propagation_status"] == "done"
            and nsp["spec"]["pending_dsc"] == 0
        ):
            return True
        else:
            return False

    def get_dsc_urls(self):
        return [dsc["meta"]["self-link"] for dsc in self.dscs]

    def get_dsc_ids(self):
        for dsc in self.dscs:
            yield dsc["spec"]["id"]

    def get_dsc_by_id(self, dsc_id, print_output=False):
        # return [dsc for dsc in self.dscs if dsc_id in dsc["spec"]["id"] or print("Debug:", dsc)]
        matching_dscs = [dsc for dsc in self.dscs if dsc_id in dsc["spec"]["id"]]
        if print_output:
            print(json.dumps(matching_dscs))
        return matching_dscs

    def get_workloads(self):
        return self._get_items("/configs/workload/v1/workloads")

    def get_wl_by_id(self, workload_id, print_output=False):
        wl = self.get("/configs/workload/v1/workloads/{}".format(workload_id)).json()
        if print_output:
            print(json.dumps(wl))

        return wl

    def change_dsc_profile(self, dsc_id, profile):
        dscs = self.get_dsc_by_id(dsc_id)
        for dsc in dscs:
            dsc_url = dsc["meta"]["self-link"]
            dsc["spec"]["dscprofile"] = profile
            del dsc["status"]
            del dsc["meta"]
            debug_requests(self.put(dsc_url, payload=dsc))

    def find_unhealthy_dscs(self, print_output=False):
        unhealthy_dscs = []
        for dsc in self.dscs:
            # print(f"working on dsc: {dsc}")
            try:
                if dsc["status"]["conditions"][0]["status"] != "true":
                    unhealthy_dscs.append(dsc["spec"]["id"])
            except Exception as e:
                print(f"Exception: {e}")
                unhealthy_dscs.append(dsc["spec"]["id"])
        if print_output:
            print(f"Unhealthy DSCs: {' '.join(unhealthy_dscs)}")

        return unhealthy_dscs

    def admit_dsc(self, dsc):
        return self.put(dsc["spec"]["self-link"], payload={"spec": {"admit": True}})

    def admit_all_dscs(self):
        dscs = self.get_dsc_not_admitted()
        print(f"admitting dscs: {dscs}")
        for dsc in dscs:
            print("admitting dsc: ", dsc)
            self.admit_dsc(dsc)

    def get_dsc_not_admitted(self):
        return [
            dsc for dsc in self.dscs if dsc["status"]["admission-phase"] != "admitted"
        ]

    def delete_dscs_by_id(self, dsc_id):
        for dsc in self.dscs:
            if dsc_id in dsc["spec"]["id"]:
                self.delete_dsc(dsc)

    def pre_register_dsc(self, dsc):
        return self.post("/configs/cluster/v1/distributedservicecards", payload=dsc)

    def create_pdt(self, pdt_name):
        logger.info("Creating PDT {}".format(pdt_name))
        return self.post(
            "/configs/cluster/v1/policydistributiontargets",
            payload={"meta": {"name": pdt_name}, "spec": {"dses": []}},
        )

    def create_pdts(self, pdt_prefix, pdt_count, pdt_start=1):
        pdt_count = int(pdt_count)
        pdt_start = int(pdt_start)
        pdt_names = [
            f"{pdt_prefix}{i}" for i in range(pdt_start, pdt_count + pdt_start)
        ]
        for pdt_name in pdt_names:
            self.create_pdt(pdt_name)

    def add_dsc_to_pdt(self, dsc_id, pdt_name):
        pdt = self.get_pdt_by_name(pdt_name)
        logger.debug("Got PDT {}".format(pdt))
        dscs = self.get_dsc_by_id(dsc_id)
        add_mac = []
        if "dses" not in pdt["spec"]:
            pdt["spec"]["dses"] = []
        for dsc in dscs:
            dsc_mac = dsc["meta"]["name"]
            pdt["spec"]["dses"].append(dsc_mac)
        debug_requests(self.put(pdt["meta"]["self-link"], payload=pdt))
        # return self.put(pdt["meta"]["self-link"], payload=pdt)

    def remove_dsc_from_pdt(self, pdt_name, dsc_id):
        pdt = self.get_pdt_by_name(pdt_name)
        logger.debug("Got PDT {}".format(pdt))
        dscs = self.get_dsc_by_id(dsc_id)
        remov_mac = []
        for dsc in dscs:
            dsc_mac = dsc["meta"]["name"]
            remov_mac.append(dsc_mac)
        pdt["spec"]["dses"] = [
            dsc_mac for dsc_mac in pdt["spec"]["dses"] if dsc_mac not in remov_mac
        ]

        return self.put(pdt["meta"]["self-link"], payload=pdt)

    def get_dscs_by_mgmt_mode(self, mgmt_mode):
        dscs = self.get_dscs()
        for dsc in dscs:
            if dsc["spec"]["mgmt-mode"] == mgmt_mode:
                yield dsc

    def decom_dsc(self, dsc):
        dsc_url = dsc["meta"]["self-link"]
        print(f"going to decom {dsc_url}")
        dsc["spec"]["mgmt-mode"] = "host"
        del dsc["status"]
        del dsc["meta"]
        resp = self.put(dsc_url, payload=dsc)
        # TODO: check if the dsc is decommissioned
        # TODO: error handling
        if resp.status_code != 200:
            print(f"Error decommissioning {dsc_url}")
            print(resp.text)
            return False

    def decom_dsc_by_id(self, dsc_id):
        dscs = self.get_dscs()
        for dsc in dscs:
            if dsc_id in dsc["spec"]["id"]:
                self.decom_dsc(dsc)

    def decom_all_dscs(self):
        dscs = self.get_dscs()
        failed_dscs = []
        for dsc in dscs:
            if "bm" not in dsc["spec"]["id"]:
                ret = self.decom_dsc(dsc)
                if not ret:
                    failed_dscs.append(dsc["spec"]["id"])
        if failed_dscs:
            logger.info(f"Failed to decommission: {failed_dscs}")
            return False
        return True

    def delete_all_dscs(self):
        dscs = self.get_dscs()
        for dsc in dscs:
            if "bm" not in dsc["spec"]["id"]:
                resp = self.delete_dsc(dsc)
                if resp.status_code != 200:
                    dsc_url = dsc["meta"]["self-link"]
                    print(f"Error deleting {dsc_url}")
                    # print(resp.text)

    def get_pdts(self):
        return self._get_items("/configs/cluster/v1/policydistributiontargets")

    def get_pdt_by_name(self, pdt_name):
        pdts = self.get_pdts()
        for pdt in pdts:
            if pdt["meta"]["name"] == pdt_name:
                return pdt

    def get_pdt_names(self):
        pdts = self.get_pdts()
        return [pdt["meta"]["name"] for pdt in pdts]

    def get_pdt_urls(self):
        pdts = self.get_pdts()
        return [pdt["meta"]["self-link"] for pdt in pdts]

    def remove_dscs_from_pdt(self, pdt_name):
        # first remove the dscs from the pdt
        return self.put(
            f"/configs/cluster/v1/policydistributiontargets/{pdt_name}",
            payload={"spec": {"dses": []}},
        )

    def delete_pdt(self, pdt):
        self.delete(pdt["meta"]["self-link"])

    def delete_pdt_by_name(self, pdt_name):
        pdt = self.get_pdt_by_name(pdt_name)
        self.delete_pdt(pdt)

    def remove_dscs_from_pdts(self):
        pdts = self.get_pdts()
        for pdt in pdts:
            if pdt["meta"]["name"] == "default":
                continue
            ret = self.remove_dscs_from_pdt(pdt["meta"]["name"])
            if not ret:
                print(f"Error removing dsc from pdt {pdt['meta']['name']}")
                return False

    def delete_all_pdts(self):
        pdts = self.get_pdts()
        for pdt in pdts:
            self.remove_dscs_from_pdt(pdt)
            self.delete_pdt(pdt)

    # def create_security_policy(self, policy_name, pdt_name=None):
    def create_nsp(
        self,
        policy_name,
        pdt_name=None,
        src_ip=None,
        dst_ip=None,
        proto=None,
        port=None,
        action=None,
        description=None,
    ):
        security_policy_uri = (
            "/configs/security/v1/tenant/default/networksecuritypolicies"
        )

        policy_payload = {
            "meta": {"name": ""},
            "spec": {
                "rules": [],
                "policy-distribution-targets": [],
            },
        }

        policy_payload["meta"]["name"] = policy_name
        rule_payload = {
            "proto-ports": [{"protocol": "any", "ports": ""}],
            "action": "permit",
            "from-ip-addresses": ["any"],
            "to-ip-addresses": ["any"],
            "description": "",
            "name": "",
        }
        policy_payload["spec"]["rules"].append(rule_payload)
        if pdt_name:
            policy_payload["spec"]["policy-distribution-targets"].append(pdt_name)
        if src_ip:
            policy_payload["spec"]["rules"][0]["from-ip-addresses"] = [src_ip]
        if dst_ip:
            policy_payload["spec"]["rules"][0]["to-ip-addresses"] = [dst_ip]
        if proto:
            policy_payload["spec"]["rules"][0]["proto-ports"][0]["protocol"] = proto
        if port:
            policy_payload["spec"]["rules"][0]["proto-ports"][0]["ports"] = port
        if action:
            policy_payload["spec"]["rules"][0]["action"] = action

        debug_requests(self.post(security_policy_uri, payload=policy_payload))

    # def modify_nsp(self, policy_name, pdt_name=None, src_ip=None, dst_ip=None, proto=None, port=None, action=None, description=None):
    def modify_nsp(self, policy_name, params_string):
        nsp_uri = (
            f"/configs/security/v1/tenant/default/networksecuritypolicies/{policy_name}"
        )
        # process params_string
        params = params_string.split()
        pdt_name = None
        src_ip = None
        dst_ip = None
        proto = None
        port = None
        action = None
        description = None
        for param in params:
            if param.startswith("pdt="):
                pdt_name = param.split("=")[1]
            elif param.startswith("src_ip="):
                src_ip = param.split("=")[1]
            elif param.startswith("dst_ip="):
                dst_ip = param.split("=")[1]
            elif param.startswith("proto="):
                proto = param.split("=")[1]
            elif param.startswith("port="):
                port = param.split("=")[1]
            elif param.startswith("action="):
                action = param.split("=")[1]
            elif param.startswith("description="):
                description = param.split("=")[1]

        resp = self.get(nsp_uri)
        nsp = resp.json()
        if not nsp:
            print(f"Error getting nsp {policy_name}")
            return False

        print(f"going to modify {nsp_uri}")
        del nsp["status"]
        del nsp["meta"]

        if pdt_name:
            nsp["spec"]["policy-distribution-targets"] = [pdt_name]
        if src_ip:
            nsp["spec"]["rules"][0]["from-ip-addresses"] = [src_ip]
        if dst_ip:
            nsp["spec"]["rules"][0]["to-ip-addresses"] = [dst_ip]
        if proto:
            nsp["spec"]["rules"][0]["proto-ports"][0]["protocol"] = proto
        if port:
            nsp["spec"]["rules"][0]["proto-ports"][0]["ports"] = port
        if action:
            nsp["spec"]["rules"][0]["action"] = action

        debug_requests(self.put(nsp_uri, payload=nsp))

    def get_security_policies(self, print_output=False):
        nsp_uri = "/configs/security/v1/tenant/default/networksecuritypolicies"
        resp = self.get(nsp_uri)
        if not resp:
            print(f"Error getting security policies")
            return False
        if print_output:
            print(resp.json())
        return resp
        # return self._get_items(
        #     "/configs/security/v1/tenant/default/networksecuritypolicies"
        # )

    def get_dsc_by_id(self, dsc_id, print_output=False):
        # return [dsc for dsc in self.dscs if dsc_id in dsc["spec"]["id"] or print("Debug:", dsc)]
        matching_dscs = [dsc for dsc in self.dscs if dsc_id in dsc["spec"]["id"]]
        if print_output:
            print(json.dumps(matching_dscs))
        return matching_dscs

    def get_security_policy_by_name(self, policy_name, print_output=False):
        security_policy_uri = (
            f"/configs/security/v1/tenant/default/networksecuritypolicies/{policy_name}"
        )
        resp = self.get(security_policy_uri)
        if print_output:
            print(resp.json())
        return resp.json()

    def get_nsp_propagation_status(self, policy_name, print_output=False):
        security_policy_uri = (
            f"/configs/security/v1/tenant/default/networksecuritypolicies/{policy_name}"
        )
        resp = self.get(security_policy_uri)
        if print_output:
            print(resp.json())
        return resp.json()["status"]["propagation-status"]

    def delete_security_policy(self, policy_name):
        security_policy_uri = (
            f"/configs/security/v1/tenant/default/networksecuritypolicies/{policy_name}"
        )
        self.delete(security_policy_uri)

    def attach_security_policy_to_pdt(self, policy_name, pdt_name):
        policy = self.get_security_policy_by_name(policy_name)
        policy["spec"]["policy-distribution-targets"].append(pdt_name)
        self.put(
            f"/configs/security/v1/tenant/default/networksecuritypolicies/{policy_name}",
            payload=policy,
        )

    def remove_pdt_from_security_policy(self, policy_name, pdt_name):
        policy = self.get_security_policy_by_name(policy_name)
        policy["spec"]["policy-distribution-targets"].remove(pdt_name)
        self.put(
            f"/configs/security/v1/tenant/default/networksecuritypolicies/{policy_name}",
            payload=policy,
        )

    def delete_all_security_policies(self):
        policies = self.get_security_policies()
        for policy in policies:
            self.delete_security_policy(policy["meta"]["name"])

    def get_dsc_urls(self):
        dscs = self.get_dscs()
        return [dsc["meta"]["self-link"] for dsc in dscs]

    def create_host(self, dsc_id):
        host_uri = "/configs/cluster/v1/hosts"
        host_payload = {
            "meta": {"name": ""},
            "spec": {"dscs": [{"id": ""}]},  # replace with actual DSC MAC addresses
        }
        host_payload["meta"]["name"] = f"{dsc_id}_host"
        host_payload["spec"]["dscs"][0]["id"] = dsc_id
        resp = self.post(host_uri, payload=host_payload)

    def create_hosts(self):
        dsc_ids = self.get_dsc_ids()
        simdscs = [dsc_id for dsc_id in dsc_ids if "bm" not in dsc_id]
        bmdscs = [dsc_id for dsc_id in dsc_ids if "bm" in dsc_id]
        for dsc_id in bmdscs:
            self.create_host(dsc_id)

    def get_hosts(self):
        return self._get_items("/configs/cluster/v1/hosts")

    # def create_workload(self, host_name, mac_address, micro_seg_vlan, external_vlan, ip_address, dsc_interface, intf_count=1):
    def create_workload(self, host_name, wl, wl_vnic_count=8):
        """Create a workload for a host"""
        # "spec":{"host-name":"host_sim1001","interfaces":[{"mac-address":"aaaa.bbbb.cccc","micro-seg-vlan":2001,"external-vlan":1001,"ip-addresses":["1.1.1.1"],"network":null,"dsc-interfaces":["00ae.ce01.0001"],"vni":null}],"migration-timeout":"3m","dscInterfaces":"00ae.ce01.0001"}}

        workload_uri = "/configs/workload/v1/tenant/default/workloads"
        workload_payload = {
            "meta": {"name": ""},
            "spec": {
                "host-name": "",
                "interfaces": [],
            },
        }
        wl_name = f"{host_name}_wl{wl}"
        host_id = re.search(r"\d+", host_name).group()
        workload_payload["meta"]["name"] = wl_name
        workload_payload["spec"]["host-name"] = host_name

        intf_spec = {
            "mac-address": "",
            "micro-seg-vlan": 0,
            "external-vlan": 0,
        }

        wl_mac_string = "00aa"
        ms_vlan = 1001
        ext_vlan = 2101

        for i in range(wl_vnic_count):
            # increment mac address
            hex_string = "{:02X}{:02X}".format(wl, i + 1)
            mac_address = f"{wl_mac_string}.{host_id}.{hex_string}"
            intf = copy.deepcopy(intf_spec)
            intf["mac-address"] = mac_address
            intf["micro-seg-vlan"] = ms_vlan + i
            intf["external-vlan"] = ext_vlan + i
            # intf["dsc-interfaces"][0] = dsc_interface
            workload_payload["spec"]["interfaces"].append(intf)

        resp = self.post(workload_uri, payload=workload_payload)
        print(resp.text)

    def create_workloads(self):
        hosts = self.get_hosts()
        host_names = [host["meta"]["name"] for host in hosts]
        # host_names = ["host_sim1001"]
        wl_count = 8
        for host_name in host_names:
            for i in range(wl_count):
                self.create_workload(host_name, i + 1)

    def get_dsc_ids(self):
        dscs = self.get_dscs()
        return [dsc["spec"]["id"] for dsc in dscs]

    def get_unadmitted_dscs(self):
        dscs = self.get_dscs()
        return [dsc for dsc in dscs if dsc["status"]["admission-phase"] == "UNADMITTED"]

    def prereg_dsc_host(self, host):
        """
        Pre-register a DSC by creating DSC instances on a PSM controller.

        Args:
            psm_client (obj): client object to interact with PSM API
            host (str): target hostname for pre-registration
            g_topology_dict (dict): topology information for the deployment
        """
        print(f"Preregistering DSCs on {host}")
        num_instances = int(g_topology_dict["DEVICES"][host]["sim_dscs"]["sim_count"])
        base_sysuuid = g_topology_dict["DEVICES"][host]["sim_dscs"]["sysuuid"]

        # cb = PsmCommitBuffer(psm_client, "cbuffer2")
        # response = cb.create()

        for cnt in range(num_instances):
            dsc_mac = increment_mac_address(base_sysuuid, cnt)
            dsc_payload = {
                "meta": {"name": convert_mac_address_dotted_format(dsc_mac)},
                "spec": {"admit": True},
            }
            response = self.pre_register_dsc(dsc_payload)

    def pre_register_sims(self):
        for host in g_sim_hosts:
            print(f"going to prereg {host}")
            self.prereg_dsc_host(host)

    def get_network_interfaces(self):
        return self._get_items("/configs/network/v1/networkinterfaces")

    def get_network_interfaces_by_dsc(self, dsc_id, print_output=False):
        net_intfs = self.get_network_interfaces()
        dsc_intfs = [
            intf["meta"]["name"]
            for intf in net_intfs
            if intf["status"]["dsc-id"] == dsc_id
        ]
        if print_output:
            print(dsc_intfs)
        return dsc_intfs
        # return [intf for intf in net_intfs if intf["status"]["dsc-id"] == dsc_id]

    def get_dscs_with_interfaces(self):
        net_intfs = self.get_network_interfaces()
        # print(net_intfs)
        dsclist = []
        for intf in net_intfs:
            dsc = intf["status"]["dsc-id"]
            if dsc not in dsclist:
                dsclist.append(dsc)
        return dsclist

    def find_missing_dscs(self, intf_check=False):
        if intf_check:
            dsc_ids = self.get_dscs_with_interfaces()
        else:
            dscs = self.get_dscs()
            dsc_ids = [dsc["spec"]["id"] for dsc in dscs]
        missing_dscs = []
        expected_dscs = []

        # first create expected list of dscs
        for host in g_sim_hosts:
            start_sim = int(
                g_topology_dict["DEVICES"][host]["sim_dscs"]["sim_instance_start"]
            )
            sim_count = int(g_topology_dict["DEVICES"][host]["sim_dscs"]["sim_count"])
            expected_dsc = [
                f"sim{id}" for id in range(start_sim, start_sim + sim_count)
            ]
            expected_dscs.extend(list(expected_dsc))

        # print(f'Expected DSCs: {expected_dscs}')
        # sim_list = ['sim8220', 'sim8221', 'sim8222', 'sim8223', 'sim8225', 'sim8236']
        nums = [int(dsc_id.replace("sim", "")) for dsc_id in dsc_ids if "sim" in dsc_id]
        nums = sorted(nums)

        continuous_nums = find_continuous_nums(nums)

        output = []
        for nums in continuous_nums:
            if len(nums) > 1:
                output.append(f"sim{nums[0]}-sim{nums[-1]}")
            else:
                output.append(f"sim{nums[0]}")

        print("Got DSCs:")
        print(",".join(output))
        # now compare expected list with actual list

        extra_dscs = [dsc_id for dsc_id in dsc_ids if dsc_id not in expected_dscs]
        missing_dscs = [dsc_id for dsc_id in expected_dscs if dsc_id not in dsc_ids]
        print(f"Extra DSCs: {extra_dscs}", f"Missing DSCs: {missing_dscs}")

    # Add other REST API functions here as needed


def prereg_sim(psm_client, host):
    pass


def print_response_description(response):
    print(f"Status Code: {response.status_code}")
    print("Headers:")
    for header, value in response.headers.items():
        print(f"  {header}: {value}")
    print("Content:")
    print(response.text)


def increment_mac_address(mac_addr, mac_incr="00:00:00:00:00:01"):
    # take mac address and increment it by mac_incr
    mac = EUI(EUI(mac_addr).value + EUI(mac_incr).value)
    mac.dialect = mac_unix_expanded
    return str(mac)


def convert_mac_address_dotted_format(mac_addr):
    mac = re.sub(":", "", mac_addr)
    return ".".join(mac[i : i + 4] for i in range(0, 12, 4))


def find_continuous_nums(nums):
    continuous_nums = []
    temp_nums = []
    for i in range(len(nums) - 1):
        if nums[i] + 1 == nums[i + 1]:
            temp_nums.append(nums[i])
        else:
            temp_nums.append(nums[i])
            continuous_nums.append(temp_nums)
            temp_nums = []
    temp_nums.append(nums[-1])
    continuous_nums.append(temp_nums)
    return continuous_nums


def exec_op(executor, op):
    operation = getattr(executor, op, None)
    if operation and callable(operation):
        operation()
    else:
        print(f"Unknown operation: {op}")
        sys.exit(1)


def setup_args_parser():
    operations = [
        method
        for method, value in inspect.getmembers(PsmClient, predicate=inspect.isfunction)
    ]
    parser = argparse.ArgumentParser()
    parser.add_argument("--interactive", help="interactive mode", action="store_true")
    parser.add_argument(
        "pos_operation",
        nargs="?",
        help="operation you want to execute",
        choices=operations,
    )
    parser.add_argument(
        "--operation",
        help="operation you want to execute",
        # required=True,
        choices=operations,
    )
    parser.add_argument("--topology_file", help="topology file")
    parser.add_argument("--psm_ip", help="PSM host to operate on")
    parser.add_argument(
        "--sim_dsc_hosts", help="comma separated list of sim hosts to operate on"
    )
    parser.add_argument("--dsc_id", help="DSC ID to operate on")
    parser.add_argument(
        "args", nargs=argparse.REMAINDER, help="Optional arguments for the method"
    )

    return parser


def process_args(args):
    if not args.topology_file:
        args.topology_file = "{0}/topology/physical/venice_scale_topo.yaml".format(
            os.environ["PEN_SYSTEST"]
        )
    if not args.psm_ip:
        args.psm_ip = "10.30.28.43"

    if not args.operation:
        args.operation = args.pos_operation

    if args.sim_dsc_hosts:
        args.sim_dsc_host_list = args.sim_dsc_hosts.split(",")
    else:
        args.sim_dsc_host_list = [
            "sim1",
            "sim2",
            "sim3",
            "sim4",
            "sim5",
            "sim6",
            "sim8",
            "sim9",
        ]
    return args


import readline

history = []


def save_history(line):
    if line.strip():
        history.append(line)


def load_history():
    for line in history:
        readline.add_history(line)


readline.set_startup_hook(load_history)
readline.set_pre_input_hook(save_history)


def main():
    parser = setup_args_parser()
    args = process_args(parser.parse_args())
    global g_topology_dict
    with open(args.topology_file) as f:
        g_topology_dict = yaml.load(f, Loader=Loader)

    base_url = f"https://{args.psm_ip}:443"
    auth_payload = {"username": "admin", "tenant": "default", "password": "Systest-1$"}
    global g_sim_hosts
    g_sim_hosts = args.sim_dsc_host_list or g_topology_dict["DEVICES"].keys()
    # executor = ExecOp(psm_client, g_topology_dict, hosts, args)
    if args.interactive or not args.operation:
        logger.info("Entering interactive mode")
        psm_client = PsmClient(base_url, auth_payload)
        while True:
            try:
                line = input(">>> ")
                save_history(line)
                raw_args = line.split()  # sourcery skip: use-named-expression
                if raw_args:
                    args = process_args(parser.parse_args(raw_args))
                    print(args)
                    operation_to_execute = getattr(psm_client, args.operation)
                    operation_to_execute(*args.args)
                    # execute_operation(args, psm_client, g_topology_dict, hosts)
                else:
                    # if no input provided ask for the agruments again
                    continue
            except KeyboardInterrupt:
                print("Exiting...")
                break
            except (Exception, SystemExit) as e:
                print(f"Error: {e}")
                continue
    else:
        logger.info("Executing operation once")
        logger.info(args)
        psm_client = PsmClient(base_url, auth_payload)
        operation_to_execute = getattr(psm_client, args.operation)
        operation_to_execute(*args.args)
        # execute_operation(args, psm_client, g_topology_dict, hosts)
        # exec_op(executor, args.operation)


if __name__ == "__main__":
    main()
