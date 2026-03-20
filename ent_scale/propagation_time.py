import re
import argparse
import datetime
from dateutil.parser import parse


def calculate_propagation_time(nsp_name, log_file):
    start_time = None
    end_time = None
    count = 0

    with open(log_file, "r") as f:
        for line in f:
            if nsp_name in line:
                timestamp = parse(re.search(r'"ts":"(.*?)"', line).group(1))
                if start_time is None:
                    print("Found the first log line for the given NSP: {}".format(line))
                    start_time = timestamp
                elif (
                    " acked for propagation status on object NetworkSecurityPolicy key"
                    in line
                ):
                    count += 1
                    last_line = line
                    cur_time = timestamp - start_time
                    print("{} {}".format(cur_time.total_seconds(), count))
                    if end_time is None:
                        end_time = timestamp
                    else:
                        end_time = max(end_time, timestamp)

    if start_time and end_time:
        print("Found the last log line for the given NSP: {}".format(last_line))
        print("Found {} propagation status log lines for the given NSP.".format(count))
        propagation_time = end_time - start_time
        return propagation_time.total_seconds()
    else:
        print("Couldn't find the start or end time for the given NSP.")
        return None


def main():
    parser = argparse.ArgumentParser(description="Calculate propagation time of a NSP.")
    parser.add_argument("nsp_name", type=str, help="Name of the NSP")
    args = parser.parse_args()

    log_file = "/var/log/pensando/pen-npm.log"

    propagation_time = calculate_propagation_time(args.nsp_name, log_file)

    if propagation_time is not None:
        print(
            "Propagation time for {} is {} seconds.".format(
                args.nsp_name, propagation_time
            )
        )


if __name__ == "__main__":
    main()
