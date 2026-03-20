#!/bin/bash
: '
This script monitors the memory usage of the PSM specific process on the given nodes using ps_mem.py.
The output is written to a CSV file for each node with a timestamp, allowing tracking of memory usage over time.
'

# Check if any argument (node IPs) is passed
if [ $# -eq 0 ]; then
    echo "No arguments supplied. Please provide the PSM node IPs."
    exit 1
fi

# List of nodes
NODES="$@"

# User to connect as
USER="root"

# Output file for the stats
OUTPUT_FILE="cpu_memory_usage_$(date +%s).txt"

# SSH Connection Persistence
SSH_OPTIONS="-o ControlMaster=auto -o ControlPersist=60s -o ControlPath=~/.ssh/ssh-%r@%h:%p"

# PSM processes to monitor
PROCESSES=("vtsa" "vos" "turret" "tsm" "tpm" "spyglass" "rollout" "orchhub" "ntp" "pen-npm" "evtsproxy" "evtsmgr" "epc" "elastic" "citadel" "apiserver" "apigw" "alertmgr" "pen-epc")

# Convert processes to a comma-separated string
PROCESS_LIST=$(printf " %s" "${PROCESSES[@]}")
PROCESS_LIST=${PROCESS_LIST:1}

echo "Monitoring memory usage of the following processes: $PROCESS_LIST"

# Check and add headers to the CSV file if it doesn't exist
if [ ! -f $OUTPUT_FILE ]; then
  echo "timestamp,node,process,mem_usage" > $OUTPUT_FILE
fi

# Array to hold child process PIDs
PIDS=()

# Function to kill child processes when script is terminated
kill_jobs() {
  for PID in "${PIDS[@]}"; do
    kill $PID
  done
}

# Trap SIGINT and SIGTERM signals and call kill_jobs function
trap kill_jobs SIGINT SIGTERM

for NODE in ${NODES[@]}; do
  echo "Connecting to $NODE"
  while true; do
    TIMESTAMP=$(date +%Y-%m-%d:%H:%M:%S)
    # ssh $SSH_OPTIONS $USER@$NODE "python /root/ps_mem.py -p \$(pidof $PROCESS_LIST | tr ' ' ',')" | awk -v ts="$TIMESTAMP" '{print node" : "ts" "$0}' >> $OUTPUT_FILE
    ssh $SSH_OPTIONS $USER@$NODE "top -b -n 1 -p \$(pidof $PROCESS_LIST | tr ' ' ',')" | awk -v ts="$TIMESTAMP" -v node="$NODE" '{print node" : "ts" "$0}' >> $OUTPUT_FILE

    sleep 5
  done &
  PIDS+=("$!")
done

wait
