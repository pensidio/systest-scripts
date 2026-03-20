#!/bin/bash

# Function to display usage
show_usage() {
    echo "Usage: $0 <target_ip> <interface> <packet_count> <wait_time> [expected_responses] [source_port] [dst_port]"
    echo ""
    echo "Required arguments:"
    echo "  target_ip         Target IP address to test"
    echo "  interface         Network interface to use for capture"
    echo "  packet_count      Number of packets to send"
    echo "  wait_time         Time to wait after hping3 finishes (seconds)"
    echo ""
    echo "Optional arguments:"
    echo "  expected_responses Number of expected responses per sent packet (default: 5)"
    echo "  source_port       Source port for hping3 (default: 9999)"
    echo "  dst_port          Destination port for hping3 (default: 50000)"
    echo ""
    echo "Example:"
    echo "  $0 192.168.1.1 eth0 10 2"
    echo "  $0 192.168.1.1 eth0 10 2 3 8888 51000"
}

# Check if minimum required arguments are provided
if [ $# -lt 4 ]; then
    echo "Error: Missing required arguments."
    echo ""
    show_usage
    exit 1
fi

# Configuration - Required arguments
TARGET_IP="$1"
INTERFACE="$2"
PACKET_COUNT="$3"
WAIT="$4"

# Optional arguments with defaults
EXPECTED_RESPONSES="${5:-5}"
SOURCE_PORT="${6:-9999}"
DST_PORT="${7:-50000}"

# Validate arguments
if [ -z "$TARGET_IP" ]; then
    echo "Error: Target IP cannot be empty."
    show_usage
    exit 1
fi

if [ -z "$INTERFACE" ]; then
    echo "Error: Interface cannot be empty."
    show_usage
    exit 1
fi

# Validate numeric arguments
if ! [[ "$PACKET_COUNT" =~ ^[0-9]+$ ]] || [ "$PACKET_COUNT" -le 0 ]; then
    echo "Error: Packet count must be a positive integer."
    show_usage
    exit 1
fi

if ! [[ "$WAIT" =~ ^[0-9]+$ ]] || [ "$WAIT" -le 0 ]; then
    echo "Error: Wait time must be a positive integer."
    show_usage
    exit 1
fi

if ! [[ "$EXPECTED_RESPONSES" =~ ^[0-9]+$ ]] || [ "$EXPECTED_RESPONSES" -le 0 ]; then
    echo "Error: Expected responses must be a positive integer."
    show_usage
    exit 1
fi

if ! [[ "$SOURCE_PORT" =~ ^[0-9]+$ ]] || [ "$SOURCE_PORT" -le 0 ] || [ "$SOURCE_PORT" -gt 65535 ]; then
    echo "Error: Source port must be a valid port number (1-65535)."
    show_usage
    exit 1
fi

if ! [[ "$DST_PORT" =~ ^[0-9]+$ ]] || [ "$DST_PORT" -le 0 ] || [ "$DST_PORT" -gt 65535 ]; then
    echo "Error: Destination port must be a valid port number (1-65535)."
    show_usage
    exit 1
fi

# Check if interface exists
if ! ip link show "$INTERFACE" &>/dev/null; then
    echo "Error: Network interface '$INTERFACE' does not exist."
    exit 1
fi

# Check if required commands are available
for cmd in hping3 tcpdump; do
    if ! command -v "$cmd" &>/dev/null; then
        echo "Error: Required command '$cmd' is not installed."
        exit 1
    fi
done

# Create capture file with timestamp
CAPTURE_FILE="/tmp/hping_capture_$(date +%Y%m%d_%H%M%S).pcap"

echo "Starting packet capture and hping3 test..."
echo "Target: $TARGET_IP"
echo "Interface: $INTERFACE"
echo "Source port: $SOURCE_PORT"
echo "Destination port: $DST_PORT"
echo "Packet count: $PACKET_COUNT"
echo "Expected responses per packet: $EXPECTED_RESPONSES"
echo "Wait time: $WAIT seconds"
echo "Capture file: $CAPTURE_FILE"
echo "================================"

# Start tcpdump in background
echo "Starting tcpdump capture..."
tcpdump -i "$INTERFACE" -w "$CAPTURE_FILE" host "$TARGET_IP" &
TCPDUMP_PID=$!

# Give tcpdump time to start
sleep 1

# Check if tcpdump started successfully
if ! kill -0 $TCPDUMP_PID 2>/dev/null; then
    echo "Error: tcpdump failed to start."
    exit 1
fi

# Run hping3 command
echo "Running hping3 command..."
time hping3 "$TARGET_IP" -2 -p "++$DST_PORT" -s "$SOURCE_PORT" -c "$PACKET_COUNT" -k --faster

# Let tcpdump capture a bit more after hping3 finishes
sleep "$WAIT"

# Stop tcpdump
echo "Stopping packet capture..."
kill $TCPDUMP_PID 2>/dev/null
wait $TCPDUMP_PID 2>/dev/null

# Analyze the capture
echo "================================"
echo "Analyzing captured packets..."

# Count outgoing packets (from source port)
SENT_PACKETS=$(tcpdump -r "$CAPTURE_FILE" -n "src port $SOURCE_PORT" 2>/dev/null | wc -l)

# Count incoming packets (to source port)
RECEIVED_PACKETS=$(tcpdump -r "$CAPTURE_FILE" -n "dst port $SOURCE_PORT" 2>/dev/null | wc -l)

echo "Packets sent: $SENT_PACKETS"
echo "Packets received: $RECEIVED_PACKETS"

# Calculate expected replies
EXPECTED_REPLIES=$((SENT_PACKETS * EXPECTED_RESPONSES))
echo "Expected replies ($EXPECTED_RESPONSES per sent): $EXPECTED_REPLIES"

# Verification
if [ "$RECEIVED_PACKETS" -eq "$EXPECTED_REPLIES" ]; then
    echo "RESULT: ✓ SUCCESS: Each sent packet received exactly $EXPECTED_RESPONSES replies"
    exit 0
else
    echo "RESULT: ✗ MISMATCH: Expected $EXPECTED_REPLIES replies, got $RECEIVED_PACKETS"
    exit 1
fi

# Cleanup
rm -f "$CAPTURE_FILE"
