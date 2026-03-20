import pandas as pd

# Path to the input file
input_file = "shmdump.out"

# Read data from file
with open(input_file, 'r') as file:
    data_lines = file.readlines()

# Strip whitespace characters from each line
data_lines = [line.strip() for line in data_lines]

# Define the column names based on the structure
# You might need to adjust this list based on actual column count and names.
columns = [
    "Action", "Timestamp", "Session ID", "Rule ID", "Source VRF", "Dest VRF", 
    "Source IP", "Destination IP", "IP Protocol", "Direction", "FW Action", 
    "IFlow Bytes", "RFlow Bytes", "IFlow Packets", "RFlow Packets", "Unknown1", "Unknown2"
]

# Parse the data into a list of lists
data = [line.split() for line in data_lines]

# Create DataFrame ensuring it matches the length of data columns
for i in range(len(data)):
    if len(data[i]) == 12:
        print(data[i])
