function log_exec {
  local cmd="$@"
  echo "Executing: $cmd"
  eval "$cmd"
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
function increment_mac() {
    # Convert MAC address to integer
    mac_int=$(printf '%d' 0x${1//:/})

    # Increment integer
    mac_int=$(($mac_int + $2))

    # Convert integer back to MAC address
    printf -v new_mac '%012x' $mac_int
    printf '%s:%s:%s:%s:%s:%s\n' "${new_mac:0:2}" "${new_mac:2:2}" "${new_mac:4:2}" "${new_mac:6:2}" "${new_mac:8:2}" "${new_mac:10:2}"
}

function bring_up_sims() {
  # Bring up the SIMs
  for ((simIndex=START; simIndex<=END; simIndex++))
  do
    id=$((1000*SIM+simIndex))
    echo "$SIM: Bringing up DSC sim$id"
    CODE=$BRINGUP_SIMS
    sysuuid=$(increment_mac "$SYSUUID" $simIndex)
    echo "sysuuid=$sysuuid"
    # log_exec "ssh root@$IP \"SIM=$SIM index=$simIndex sysuuid=$sysuuid bash -c '$SIM_BRINGUP_CMDS'\""
    ssh root@$IP "SIM=$SIM index=$simIndex sysuuid=$sysuuid bash -c '$SIM_BRINGUP_CMDS'"
  done
}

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
  #log_exec "docker exec -i sim$id bash -c \"/nic/bin/penctl update dsc --id sim$id --mgmt-ip 20.$SIM.28.$cip/24 -o network -k oob -c 20.0.28.40,20.0.28.41,20.0.28.42 --default-gw 20.$SIM.28.251; echo Done adding SIM$id\" "
done
wait
'
declare -A MACHINES_DICT=(
  ["sim1"]="10.30.29.21:1:100"
  ["sim2"]="10.30.29.22:1:100"
  ["sim3"]="10.30.29.23:1:100"
  ["sim4"]="10.30.29.24:1:100"
  ["sim5"]="10.30.29.25:1:50"
  ["sim6"]="10.30.29.26:1:50"
  ["sim8"]="10.30.29.28:1:250"
  # ["sim9"]="10.30.29.29:1:250"
)

declare -A dsc_interface_map

# get the expected DSCs
for machine in "${!MACHINES_DICT[@]}"; do
  # Split the value into an array using IFS (Internal Field Separator)
  IFS=':' read -ra arr <<< "${MACHINES_DICT[$machine]}"
  NAME="$machine"      # key
  IP="${arr[0]}"    # first element of the array
  START="${arr[1]}"   # second element of the array
  END="${arr[2]}"    # third element of the array
  # Extract the sim number from the machine name
  SIM="${NAME#sim}"
  # Get the list of expected dscs for this machine
  for ((i=$START; i<$END; i++)); do
    id=$((1000*SIM+i))
    expected_dscs+=("sim$id")
    dsc_interface_map["sim$id"]=0
  done
done

# echo "expected_dscs=${expected_dscs[@]}"


# Check if there are enough arguments
if [[ $# -lt 1 ]]; then
    echo "Usage: $0 <action> [<sim> <sim>...]"
    exit 1
fi

# Get action as the first command line argument
action=$1

# Remove the first argument from the list
shift

# Get SIMS as the remaining command line arguments
SIM_CONTAINERS=("$@")
URL="https://10.30.28.43/configs/network/v1/networkinterfaces"
COOKIE_JAR="cookie.jar"

# if cookie is not present, login and get the cookie
if [[ ! -f $COOKIE_JAR ]]; then
  echo "Logging in to get the cookie"
  curl -s -k -c $COOKIE_JAR -X POST -d '{"username":"admin", "password":"Systest-1$", "tenant":"default"}' -H "Content-Type: application/json" 'https://10.30.28.43/v1/login' -o /dev/null
fi


if [ "$action" == "get_sims_missing_interfaces" ]; then

      # Run the curl/jq/gawk command and read the output into the SIM_CONTAINERS array
      # read -a SIM_CONTAINERS <<< $(curl -s -b cookie.jar -k https://10.30.28.43/configs/network/v1/networkinterfaces | jq -r '.items[].status."dsc-id"' | gawk '{count[$1]++} END {n = asorti(count, sorted); for (i = 1; i <= n; i++) if (count[sorted[i]] != 5) printf "%s ", sorted[i]}')
      dsc_ids=$(curl -s -b $COOKIE_JAR -k $URL | jq -r '.items[].status."dsc-id"')
      # echo "dsc_ids=$dsc_ids"
      # Populate the associative array with the count of interfaces for each dsc
      for id in $dsc_ids
      do
        ((dsc_interface_map[$id]++))
      done

      # Declare another associative array to store the groups of DSCs by interface count
      declare -A dscs_by_intf_count

      # Loop over each DSC id in the associative array
      for dsc in "${!dsc_interface_map[@]}"; do
        # Get the interface count for this DSC id
        intf_count="${dsc_interface_map[$dsc]}"
        # If this interface count has not been seen before, initialize it with the current DSC id
        if [ -z "${dscs_by_intf_count[$intf_count]}" ]; then
          dscs_by_intf_count["$intf_count"]="$dsc"
        else
          # If this interface count has been seen before, append the current DSC id to the list
          dscs_by_intf_count["$intf_count"]+=" $dsc"
        fi
      done

      # Loop over each interface count in the associative array
      for intf_count in "${!dscs_by_intf_count[@]}"; do
        # Only print groups where the interface count is less than 5
        if [ "$intf_count" -lt 5 ]; then
          # Convert the space-delimited list of DSC ids into an array
          IFS=' ' read -ra dsc_array <<< "${dscs_by_intf_count[$intf_count]}"
          # Sort the array of DSC ids in version number order
          sorted_dscs=($(printf '%s\n' "${dsc_array[@]}" | sort -V))
          # Convert the sorted array of DSC ids back into a space-delimited string
          sorted_dscs_string=$(IFS=' '; echo "${sorted_dscs[*]}")
          # Print the interface count and the sorted list of DSC ids
          echo "Interface count: $intf_count, DSCs: $sorted_dscs_string"
        fi
      done

      # # Find DSCs with no interfaces or less than 5 interfaces
      # # declare -a missing_dscs=()
      # # Declare an associative array to capture missing DSCs
      # declare -A missing_dscs
      # for id in "${!dsc_interface_map[@]}"
      # do
      #   count=${dsc_interface_map[$id]}
      #   if [ "$count" -lt 5 ]
      #   then
      #     # echo "DSC $id has $count interface(s)"
      #     # missing_dscs+=("$id")
      #     missing_dscs[$id]=$count

      #   fi
      # done

      # # Print the DSCs missing interfaces or having less than 5 interfaces along with their counts
      # for dsc in "${!missing_dscs[@]}"; do
      #   echo "DSC: $dsc, interfaces count: ${missing_dscs[$dsc]}"
      # done

      # Print the DSCs missing interfaces or having less than 5 interfaces along with their counts
      # dscs are sorted by their id
      for dsc in $(echo "${!missing_dscs[@]}" | tr ' ' '\n' | sort -V); do
        echo "DSC: $dsc, interfaces count: ${missing_dscs[$dsc]}"
      done

      # echo "SIMS missing interfaces... ${missing_dscs[@]}"
      exit 0
      fi

# if [ "$action" == "restart" ]; then
#     # Run the curl/jq/gawk command and read the output into the SIM_CONTAINERS array
#     read -a SIM_CONTAINERS <<< $(curl -s -b cookie.jar -k https://10.30.28.43/configs/network/v1/networkinterfaces | jq -r '.items[].status."dsc-id"' | gawk '{count[$1]++} END {n = asorti(count, sorted); for (i = 1; i <= n; i++) if (count[sorted[i]] != 5) printf "%s ", sorted[i]}')
#     echo "TO Restart SIMs... ${SIM_CONTAINERS[@]}"
# else
# #   SIM_CONTAINERS=(
# # sim2086 sim2090 sim2098 sim2100 sim4005 sim4012 sim4013 sim4033 sim4076 sim4081 sim5004 sim6003
# # )
# SIM_CONTAINERS=(
# sim1029 sim1037 sim1052 sim1100 sim2036 sim2057 sim2091 sim3025 sim3034 sim3068 sim4065 sim4088 sim5027 sim5029 sim5031 sim5033 sim5034 sim5042 sim6014 sim6016 sim6039 sim6040 sim6046 sim8002 sim8014 sim8017 sim8043 sim8085 sim8228
# )
# fi

# Process each container
  for sim_container in "${SIM_CONTAINERS[@]}"; do
  echo "Processing $sim_container"
    machine_key=${sim_container:0:4}
    echo "machine_key=$machine_key"
    SIM=${sim_container:3:1}
    cid=${sim_container:4}
    # Remove leading zeroes from cid
    cid=$((10#$cid))
    # extract the IP address from the string
    machine_info=${MACHINES_DICT[$machine_key]}
    echo "machine_info=$machine_info"
    IFS=':' read -r -a machine_info_array <<< "$machine_info"
    IP=${machine_info_array[0]}
    echo "Bringing up SIM : $sim_container..."
    echo "IP : $IP"
    echo "SIM : $SIM"
    echo "CID : $cid"

    if [ "$action" == "check_sims" ]; then
    echo "Checking SIMs..."
    log_exec "ssh root@$IP \"docker ps -a | grep $sim_container\""
    if [ $? -ne 0 ]; then
      echo "SIM $sim_container is not running"
    else
      echo "SIM $sim_container is running"
    fi


    elif [ "$action" == "admit_sims" ]; then
    echo "Admitting SIMs..."


    elif [ "$action" == "remove_sims" ]; then
    echo "Removing SIMs..."
    DESTROY_SIMS='
        set -x
        # Get the list of containers
        SIMS=$(docker ps -a --format "{{.Names}}" | grep $cid)
        # Loop through the list of containers
        for sim in $SIMS
        do
            # Perform an operation on each container
            echo "Performing operation on container: $sim"
            docker network disconnect pub_net $sim
            docker kill $sim
            docker rm $sim
            rm -rf $HOME/naples_$sim
        done
    '
    ssh root@$IP "cid=$sim_container bash -c '$DESTROY_SIMS'"
    echo "SIM $sim_container removed"

    elif [ "$action" == "bringup" ]; then
	  BASE_SYSUUID="00:ae:ce:0$SIM:00:00"
    SYSUUID=$BASE_SYSUUID IP=$IP START=$cid END=$cid bring_up_sims

    elif [ "$action" == "admit" ]; then
    echo "Admitting SIMs..."
    CODE=$ADMIT_SIMS
    ssh root@$IP "curl -ks -d '{\"username\":\"admin\", \"password\":\"Systest-1$\", \"tenant\":\"default\"}' -c cookie.jar -H \"Content-Type: application/json\" -X POST 'https://10.30.28.43/v1/login'; curl -b cookie.jar -s -k 'https://10.30.28.43/tokenauth/v1/node?Audience=*' | jq -r .Token > /tmp/token.txt"
    ssh root@$IP "SIM=$SIM START=$cid END=$cid bash -c '$CODE'"

    elif [ "$action" == "check_sim_health" ]; then
    curl -k -d '{"username":"admin", "password":"Systest-1$", "tenant":"default"}' -c cookie.jar -H "Content-Type: application/json" -X POST 'https://10.30.28.43/v1/login'
    curl -b cookie.jar -s -k 'https://10.30.28.43/configs/cluster/v1/distributedservicecards/' | jq -r '.items[].status | select(.\"primary-mac\" == "'$BASE_SYSUUID'") | .health'


    elif [ "$action" == "check" ]; then
    echo "Checking SIMs..."
    echo "$SIM_CONTAINERS don't have all the interfaces up"

    elif [ "$action" == "get_missing_interfaces" ]; then
    echo "Getting missing interfaces for $sim_container..."
      intfs=$(curl -s -b cookie.jar -k https://10.30.28.43/configs/network/v1/networkinterfaces | jq -r ".items[].status | select(.\"dsc-id\" == \"$sim_container\") | .type")
      echo "intfs=$intfs"

    elif [ "$action" == "restart" ]; then
    echo "Restarting $sim_container"
    echo "You can use this command - docker exec -it $sim_container bash -c \"cd /var/log/pensando/ && tail -F *.log | jq -R 'fromjson? | select(type == \\\"object\\\")' | jq '.ts + \\\" \\\" + .module + \\\" \\\" + .msg'\" to monitor the logs"
    ssh root@$IP "docker restart $sim_container"
    echo "Restarted $sim_container"

    elif [ "$action" == "restart_and_wait" ]; then
    intfs=$(curl -s -b cookie.jar -k https://10.30.28.43/configs/network/v1/networkinterfaces | jq -r ".items[].status | select(.\"dsc-id\" == \"$sim_container\") | .type")
    echo "intfs=$intfs"
    # ssh root@$IP "docker restart $sim_container"
    # wait till all the interfaces are up

    intf_count=$(echo "$intfs" | wc -l)

    # while [ $intf_count -ne 5 ]
    # do
      echo "intfs=$intfs"
      echo "Restarting $sim_container"
      ssh root@$IP "docker restart $sim_container"
      counter=0
      while [[ $intf_count -ne 5 && $counter -lt 1 ]]
    do
    counter=$((counter+1))
      echo "Attempt # $counter : Waiting for all interfaces for $sim_container to come up..."

      sleep 1
    intfs=$(curl -s -b cookie.jar -k https://10.30.28.43/configs/network/v1/networkinterfaces | jq -r ".items[].status | select(.\"dsc-id\" == \"$sim_container\") | .type")
      echo "intfs=$intfs"
      intf_count=$(echo "$intfs" | wc -l)
      echo "intf_count=$intf_count"
    done

    if [ $intf_count -ne 5 ]; then
      echo "All interfaces for $sim_container are not up. Giving up and continuing with next..."
      # exit 1
    # done
    else
      echo "All Interfaces for $sim_container are up. Horray !!"

    echo "All Interfaces for $sim_container are up. Horray !!"
    curl -s -b cookie.jar -k https://10.30.28.43/configs/network/v1/networkinterfaces | jq -r ".items[].status | select(.\"dsc-id\" == \"$sim_container\")"
    fi


    elif [ "$action" == "restartall" ]; then
    echo "Restarting all SIMs on $IP..."
    ssh root@$IP "docker restart \$(docker ps -a -q)" &


    elif [ "$action" == "stop" ]; then
    echo "Stopping SIMs..."
    ssh root@$IP "docker stop $sim_container"

    elif [ "$action" == "start" ]; then
    echo "Starting SIMs..."
    ssh root@$IP "docker start $sim_container"

    elif [ "$action" == "delete" ]; then
    echo "Deleting SIMs..."
    ssh root@$IP "docker rm -f $sim_container"

    elif [ "$action" == "deleteall" ]; then
    echo "Deleting all SIMs..."
    ssh root@$IP "docker rm -f $(docker ps -a -q)"

    elif [ "$action" == "cleanup" ]; then
    echo "Cleaning up SIMs..."
    ssh root@$IP "docker rm -f $(docker ps -a -q); docker rmi -f $(docker images -q)"

    elif [ "$action" == "cleanupimages" ]; then
    echo "Cleaning up all SIM images..."
    ssh root@$IP "docker rmi -f $(docker images -q)"

    elif [ "$action" == "cleanupvolumes" ]; then
    echo "Cleaning up all SIM volumes..."
    ssh root@$IP "docker volume rm $(docker volume ls -q)"

    elif [ "$action" == "cleanupcontainers" ]; then
    echo "Cleaning up all SIM containers..."
    ssh root@$IP "docker rm -f $(docker ps -a -q)"

    elif [ "$action" == "cleanupall" ]; then
    echo "Cleaning up all SIMs..."
    ssh root@$IP "docker rm -f $(docker ps -a -q); docker rmi -f $(docker images -q); docker volume rm $(docker volume ls -q)"

    else
    echo "Invalid action $action"
    fi

  done

wait