#!/bin/bash
# this file contains the functions to bring up, admit and destroy SIMs
TOPOLOGY_FILE='topology/physical/venice_scale_topo.yaml'

# Define the code to execute
ADMIT_SIMS='
function log_exec {
  local cmd="$@"
  echo "Executing: $cmd"
  eval "$cmd"
}
gw=20.$SIM.28.1

for ((i=START; i<=END; i++))
do
  id=$((1000*SIM+i))
  cip=$i
  log_exec echo "$SIM: Adding DSC sim$id to PSM"
  docker cp /tmp/token.txt sim$id:/tmp/token.txt
  log_exec "docker exec -i sim$id bash -c \"ip r add 20.0.0.0/8 via 20.$SIM.28.251\""
  log_exec "docker exec -i sim$id bash -c \"/nic/bin/penctl update dsc --id sim$id --mgmt-ip 20.$SIM.28.$cip/24 -o network -k oob -c 20.0.28.40,20.0.28.41,20.0.28.42 --default-gw 20.$SIM.28.251 -a /tmp/token.txt; echo Done adding SIM$id\" "&
#  docker exec -i sim$id bash -c "/nic/bin/penctl update dsc --id sim$id --mgmt-ip 20.$SIM.28.$cip/24 -o network -k oob -c 20.0.28.40,20.0.28.41,20.0.28.42 --default-gw 20.$SIM.28.1; echo Done adding SIM$id" &
done
wait
'

function increment_mac() {
	# Example usage
	# x="00:11:22:33:44:ff"
	# echo "Initial MAC: $x"
	# x=$(increment_mac "$x")
	# echo "Updated MAC: $x"

    # Convert MAC address to integer
    mac_int=$(printf '%d' 0x${1//:/})

    # Increment integer
    mac_int=$(($mac_int + $2))

    # Convert integer back to MAC address
    printf -v new_mac '%012x' $mac_int
    printf '%s:%s:%s:%s:%s:%s\n' "${new_mac:0:2}" "${new_mac:2:2}" "${new_mac:4:2}" "${new_mac:6:2}" "${new_mac:8:2}" "${new_mac:10:2}"
}



SIM_BRINGUP_CMDS='
function log_exec {
  local cmd="$@"
  echo "Executing: $cmd"
  eval "$cmd"
}
  # construct sim id from SIM number and index
  echo "Got : SIM=$SIM index=$index sysuuid=$sysuuid"
  id=$((1000*SIM+index))
  # container name
  cname="sim$id"
  # container ip
  cip="20.$SIM.28.$index"
  echo "Got : cip=$cip cname=$cname"
  nw_name=pub_net
  mkdir -p $HOME/naples_$cname
  # Loop through the list of containers
  export NAPLES_IMAGE_DIR=$HOME
  export NAPLES_HOME=$HOME/naples_$cname
  export NAPLES_DATA_DIR=$HOME/naples_$cname/data
  if docker ps -a | grep -q $cname; then
        echo "Container $cname already exists. Skipping bringup"
  else
       echo "Container $cname does not exist. Executing bringup"
  		log_exec "sudo -E ./naples_vm_bringup.py --name $cname --skip-image-load --disable-datapath --disable-portmap --sysuuid $sysuuid"
  fi
  log_exec docker network connect --ip $cip $nw_name $cname
  # log_exec docker exec ${cname} bash -c "ip link set eth0 down && sleep 1 && ip link set oob_mnic0 name oob_minc0old && sleep 1 && ip link set eth0 name oob_mnic0 && ip link set oob_mnic0 up"
  log_exec docker exec ${cname} bash -c \"ip link set eth0 down \&\& sleep 1 \&\& ip link set oob_mnic0 name oob_minc0old \&\& sleep 1 \&\& ip link set eth0 name oob_mnic0 \&\& ip link set oob_mnic0 up\"

  log_exec docker exec ${cname} bash -c \"ip link set eth1 mtu 1434\"
  log_exec "docker exec -i sim$id bash -c \"ip r add 20.0.0.0/8 via 20.$SIM.28.251\""
  log_exec "docker exec -i sim$id bash -c \"/nic/bin/penctl update dsc --id sim$id --mgmt-ip $cip/24  -o network -k oob -c 20.0.28.40,20.0.28.41,20.0.28.42 --default-gw 20.$SIM.28.251; echo Done adding SIM$id\""
'

function bring_up_sims() {
  # Start the SSH connection
  (ssh -o ControlMaster=auto -o ControlPath=/tmp/"$SIM"sshcontrolpath -N root@$IP &)

  # Wait for SSH connection to be established
  sleep 2

  local max_parallel=3
  local count=0
  # Bring up the SIMs
  # for ((simIndex=START; i<=END; i++))
  for ((simIndex=START; simIndex<=END; simIndex++))
  do
    id=$((1000*SIM+simIndex))
    echo "$SIM: Bringing up DSC sim$id"
    CODE=$BRINGUP_SIMS
    sysuuid=$(increment_mac "$SYSUUID" $simIndex)
    ssh -o ControlPath=/tmp/"$SIM"sshcontrolpath -T root@$IP "SIM=$SIM index=$simIndex sysuuid=$sysuuid bash -c '$SIM_BRINGUP_CMDS'"&
    # Increment counter
    ((count++))
    # If count reaches max_parallel, reset it and wait for all background processes to complete
        if ((count == max_parallel)); then
            wait    # Wait for all background processes to complete
            count=0
        fi
  done

  # Close the SSH connection
  ssh -o ControlPath=/tmp/"$SIM"sshcontrolpath -O exit root@$IP
}


DESTROY_SIMS='
set -x
# Get the list of containers
SIMS=$(docker ps --format "{{.Names}}" | grep "sim")
# Loop through the list of containers
for sim in $SIMS
do
    # Perform an operation on each container
    echo "Performing operation on container: $sim"
    docker network disconnect pub_net $sim
    docker kill $sim
    # docker rm $sim
    rm -rf $HOME/naples_$sim
done
'

# Define the list of machines and IPs
# Having 100 SIMS
declare -A MACHINES_DICT

MACHINES_DICT=(
  ["sim1"]="10.30.29.21:1:100"
  ["sim2"]="10.30.29.22:1:100"
  ["sim3"]="10.30.29.23:1:100"
  ["sim4"]="10.30.29.24:1:100"
  ["sim5"]="10.30.29.25:1:50"
  ["sim6"]="10.30.29.26:1:50"
  ["sim8"]="10.30.29.28:1:250"
  ["sim9"]="10.30.29.29:1:250"
)

MACHINES=(
  "sim1:10.30.29.21:1:100"
  "sim2:10.30.29.22:1:100"
  "sim3:10.30.29.23:1:100"
  "sim4:10.30.29.24:1:100"
  "sim5:10.30.29.25:1:50"
  "sim6:10.30.29.26:1:50"
  "sim8:10.30.29.28:1:250"
  "sim9:10.30.29.29:1:250"
)

MACHINES2=(
 "sim1:10.30.29.21:1:100"
 "sim9:10.30.29.29:1:250"
)

# Get the value of the choice parameter
ACTION=${ACTION:-"Unknown"}

# Print the value of the choice parameter
echo "Selected action: $ACTION"


: <<'COMMENT'
# Convert the string to an array
IFS=',' read -ra machines_array <<< "$SIMS"
# Now you can process each machine in a loop
for MACHINE in "${SIMS_ARRAY[@]}"; do
    echo "$SIM"
done
COMMENT


# Loop over the machines and execute the code using ssh
for MACHINE in "${MACHINES[@]}"; do
  # Extract the machine name and IP
  IFS=':' read -ra arr <<< "$MACHINE"   # split the string into an array using ":" as the delimiter
  NAME="${arr[0]}"    # first element of the array
  IP="${arr[1]}"    # second element of the array
  START="${arr[2]}"    # third element of the array
  END="${arr[3]}"
  # COUNT=20
  # NAME="${MACHINE%%:*}"
  # COUNT="${MACHINE##*:}"

  # Extract the sim number from the machine name
  SIM="${NAME#sim}"

  # Display a message
  echo "Executing code on $NAME ($IP), sim number $SIM"

  # Execute the code using ssh
  if [ "$ACTION" = "BRINGUP" ]; then
    echo "Bringing up SIM : $SIM..."
	BASE_SYSUUID="00:ae:ce:0$SIM:00:00"
    SYSUUID=$BASE_SYSUUID IP=$IP START=$START END=$END bring_up_sims &


  elif [ "$ACTION" = "ADD_SIMS" ]; then
    echo "Admitting SIMS..."
    CODE=$ADMIT_SIMS
    ssh root@$IP "curl -k -d '{\"username\":\"admin\", \"password\":\"Systest-1$\", \"tenant\":\"default\"}' -c cookie.jar -H \"Content-Type: application/json\" -X POST 'https://10.30.28.43/v1/login'; curl -b cookie.jar -s -k 'https://10.30.28.43/tokenauth/v1/node?Audience=*' | jq -r .Token > /tmp/token.txt"
    ssh root@$IP "SIM=$SIM START=$START END=$END bash -c '$CODE'" &

  elif [ "$ACTION" = "DESTROY_SIMS" ]; then
    echo "Destroying SIMS on $SIM..."
    CODE=$DESTROY_SIMS
    ssh root@$IP "SIM=$SIM START=$START END=$END bash -c '$CODE'" &

  fi

done
wait
# Print a success message
echo "Action $ACTION complete!"

