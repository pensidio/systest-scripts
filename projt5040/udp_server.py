import socket
import time
import threading
import signal
import sys
import argparse
import logging
import os

# Configure logging to a file
logging.basicConfig(
    filename="udp_server.log",
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
log = logging.getLogger(__name__)

# Default values for number of responses and delay
DEFAULT_NUM_RESPONSES = 5
DEFAULT_DELAY = 1  # seconds

# Global variable to control server threads
stop_event = threading.Event()


def handle_client_ipv4(
    addr, port, num_responses=DEFAULT_NUM_RESPONSES, delay=DEFAULT_DELAY
):
    """
    handle_client_ipv4 function listens for UDP packets on the specified port
    and sends a specified number of responses back to the client with a delay.
    It uses the global stop_event to check if the server should stop.
    :param port: Port number to listen on
    :param num_responses: Number of responses to send for each request
    :param delay: Delay in seconds between each response
    :return: None
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((addr, port))
    log.info(f"IPv4 server listening on port {port}")

    while not stop_event.is_set():
        data, addr = sock.recvfrom(1024)
        log.debug(f"Received '{data.decode()}' from {addr} on port {port} (IPv4)")
        response = b"\x01"
        for i in range(num_responses):
            sock.sendto(response, addr)
            time.sleep(delay)
    sock.close()


def handle_client_ipv6(
    addr, port, num_responses=DEFAULT_NUM_RESPONSES, delay=DEFAULT_DELAY
):
    """
    handle_client_ipv6 function listens for UDP packets on the specified port
    and sends a specified number of responses back to the client with a delay.
    It uses the global stop_event to check if the server should stop.
    :param port: Port number to listen on
    :param num_responses: Number of responses to send for each request
    :param delay: Delay in seconds between each response
    :return: None
    """
    sock = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
    sock.bind((addr, port))
    log.info(f"IPv6 server listening on port {port}")

    while not stop_event.is_set():
        data, addr = sock.recvfrom(1024)
        log.debug(f"Received '{data.decode()}' from {addr} on port {port} (IPv6)")
        response = b"\x01"
        for i in range(num_responses):
            sock.sendto(response, addr)
            time.sleep(delay)
    sock.close()


def start_servers(ipv4_addr=None, ipv6_addr=None):
    """
    start_servers function starts the UDP servers for the specified protocols.
    It creates a thread for each port and protocol combination.
    :param ipv4_addr: IPv4 address to bind server on
    :param ipv6_addr: IPv6 address to bind server on
    :return: None
    """
    threads = []
    for port in PORTS:
        if ipv4_addr:
            # Start IPv4 server thread
            thread_ipv4 = threading.Thread(
                target=handle_client_ipv4,
                args=(
                    ipv4_addr,
                    port,
                ),
            )
            thread_ipv4.start()
            threads.append(thread_ipv4)
        if ipv6_addr:
            # Start IPv6 server thread
            thread_ipv6 = threading.Thread(
                target=handle_client_ipv6,
                args=(
                    ipv6_addr,
                    port,
                ),
            )
            thread_ipv6.start()
            threads.append(thread_ipv6)

    # Wait for threads to finish
    for thread in threads:
        thread.join()


def signal_handler(sig, frame):
    """
    signal_handler function handles the Ctrl+C signal to gracefully shut down the servers.
    It sets the stop_event to signal the threads to stop and exits the program.
    :param sig: Signal number
    :param frame: Current stack frame
    :return: None
    """
    log.info("Shutting down servers...")
    print("Shutting down servers...")
    stop_event.set()  # Signal threads to stop
    os._exit(0)  # Terminate the process immediately


if __name__ == "__main__":
    # Register signal handler for Ctrl+C
    signal.signal(signal.SIGINT, signal_handler)

    parser = argparse.ArgumentParser(
        description="Start UDP servers on specified ports and protocols."
    )
    # start port
    parser.add_argument(
        "--start-port",
        type=int,
        default=50000,
        help="Starting port number (default: 50000)",
    )
    # end port
    parser.add_argument(
        "--end-port",
        type=int,
        default=51000,
        help="Ending port number (default: 51000)",
    )
    # ipv4 address to listen on, if not specified server won't come up for ipv4
    parser.add_argument(
        "--ipv4-address",
        type=str,
        default="",
        help="IPv4 address to bind the server (default: empty, no IPv4 server)",
    )
    # ipv6 address to listen on, if not specified server won't come up for ipv6
    parser.add_argument(
        "--ipv6-address",
        type=str,
        default="",
        help="IPv6 address to bind the server (default: empty, no IPv6 server)",
    )
    # number of responses to send for each request
    parser.add_argument(
        "--num-responses",
        type=int,
        default=5,
        help="Number of reply packets to send for each request packet (default: 5)",
    )
    # delay between each packet sent in reply
    parser.add_argument(
        "--delay",
        type=int,
        default=1,
        help="Delay between each packet sent in reply (default: 1s)",
    )
    args = parser.parse_args()

    # Update PORTS based on args
    global PORTS
    PORTS = range(args.start_port, args.end_port)

    log.info("Starting servers...")
    print("Starting servers...")
    start_servers(ipv4_addr=args.ipv4_address, ipv6_addr=args.ipv6_address)
