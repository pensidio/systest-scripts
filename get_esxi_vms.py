import ssl
import atexit
from pyVmomi import vim
from pyVmomi import vmodl
from pyVim.connect import SmartConnect, Disconnect

# Configuration for the ESXi Host Login
ESXI_HOST = '10.30.29.66'
ESXI_USER = 'root'          # Replace with your actual ESXi root username
ESXI_PASS = 'Pen1nfra$'      # Replace with your actual ESXi root password

# Static default credentials for the Guests (as per your requested format)
GUEST_USER = 'root'
GUEST_PASS = 'docker'

# Mapping VMware hardware order to specific Linux interface names
# VMware Adapter 1 -> ens160, Adapter 2 -> ens192, etc.
NIC_MAP = ['ens160', 'ens192', 'ens224', 'ens256']

def get_vm_info(vm, host_ip):
    """Extracts and formats information for a single VM."""
    
    # 1. Basic Info
    summary = vm.summary
    config = vm.config
    guest = vm.guest
    
    vm_name = config.name
    
    # Check if tools are running to get the management IP, else use 'N/A'
    mgmt_ip = guest.ipAddress if guest.ipAddress else 'N/A'
    
    # Determine OS Type (Simple check)
    os_type = 'linux' if 'linux' in config.guestId.lower() else 'windows'

    # 2. Extract Network Interface MACs
    # We filter hardware devices to find only Ethernet cards
    net_info = {}
    nic_counter = 0
    
    # specific device types for network cards
    card_types = (vim.vm.device.VirtualEthernetCard)
    
    # Sort devices by key to ensure we process Adapter 1, then Adapter 2, etc.
    devices = sorted(vm.config.hardware.device, key=lambda x: x.key)
    
    for device in devices:
        if isinstance(device, card_types):
            mac = device.macAddress
            
            # Map to the specific 'ens' names if we have them in our list
            if nic_counter < len(NIC_MAP):
                if_name = NIC_MAP[nic_counter]
            else:
                # Fallback for extra adapters
                if_name = f"eth{nic_counter}"
            
            net_info[if_name] = mac
            nic_counter += 1

    # 3. Print Output in the requested YAML-like format
    print(f"{vm_name}:")
    
    # Print Interfaces
    for if_name, mac in net_info.items():
        print(f"    {if_name}: {{mac: {mac}}}")
        
    # Print Metadata
    print(f"    esxi_host: {host_ip}")
    print(f"    os_type: '{os_type}'")
    print(f"    password: '{GUEST_PASS}'")
    print(f"    type: 'VM'")
    print(f"    username: '{GUEST_USER}'")
    print(f"    mgmt_ip: '{mgmt_ip}'")
    print("") # Newline separator

def main():
    # 1. Handle SSL Context (Ignore self-signed cert warnings for internal ESXi)
    context = ssl._create_unverified_context()

    # 2. Connect to ESXi
    service_instance = None
    try:
        service_instance = SmartConnect(host=ESXI_HOST,
                                        user=ESXI_USER,
                                        pwd=ESXI_PASS,
                                        sslContext=context)
        
        # Ensure connection is closed at script end
        atexit.register(Disconnect, service_instance)

        # 3. Traverse to find all VMs
        content = service_instance.RetrieveContent()
        container = content.rootFolder
        view_type = [vim.VirtualMachine]
        recursive = True
        
        container_view = content.viewManager.CreateContainerView(
            container, view_type, recursive
        )
        
        children = container_view.view
        
        # 4. Iterate through all VMs found
        for child in children:
            # Skip templates if necessary, remove this check if you want templates
            if not child.config.template:
                get_vm_info(child, ESXI_HOST)

    except vmodl.MethodFault as e:
        print(f"Caught vmodl fault : {e.msg}")
    except Exception as e:
        print(f"Caught exception : {str(e)}")

if __name__ == "__main__":
    main()
