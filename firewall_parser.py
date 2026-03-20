import json
import re
import time
import os
from prettytable import PrettyTable

# Path to your log file
LOG_FILE = "/var/log/remote-all.log"
#LOG_FILE = "firewall.log"

def tail_f(filename):
    if not os.path.exists(filename):
        print(f"Waiting for {filename} to be created...")
        while not os.path.exists(filename):
            time.sleep(1)
    
    with open(filename, "r") as f:
        f.seek(0, os.SEEK_END)
        while True:
            line = f.readline()
            if not line:
                time.sleep(0.1)
                continue
            yield line

def process_logs():
    columns = ["Time", "Source IP", "Src Port", "Dest IP", "Dest Port", "Proto", "Action", "State", "Session id", "Delete reason", "direction"]
    print(f"Monitoring {LOG_FILE}... Press Ctrl+C to stop.\n")

    for line in tail_f(LOG_FILE):
        line = line.strip()
        if not line:
            continue

        try:
            # Improved regex: find the first '[' and the last ']'
            #match = re.search(r'(\[.*\])', line)
            match = line.split()
            if not match:
                continue
            list_of_flows = match[-1][2:-2]    
            flow_list = list_of_flows.strip().split('},{')
            for flow in flow_list:
                flow = '{' + flow + '}'
                entry = json.loads(flow)
            
                table = PrettyTable()
                table.field_names = columns
                table.add_row([
                            entry.get("time", "").split("T")[-1].replace("Z", ""),
                            entry.get("srcaddr", "N/A"),
                            entry.get("srcport", "N/A"),
                            entry.get("destaddr", "N/A"),
                            entry.get("destport", "N/A"),
                            entry.get("protocol", "N/A"),
                            entry.get("action", "N/A"),
                            entry.get("session-state", "N/A"),
                            entry.get("session-id", "N/A"),
                            entry.get("delete-reason", "N/A"),
                            entry.get("direction", "N/A")
                ])
                print(match[:4])
                print("\n")
                print(table)
                print("\n")

            
        except Exception as e:
            print(f"Debug Info - Line content: {line}...")
            print(f"Error: {e}")

if __name__ == "__main__":
    try:
        process_logs()
    except KeyboardInterrupt:
        print("\nStopping log monitor.")
