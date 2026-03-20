import pandas as pd
import re

def parse_shm_log(file_path, output_excel):
    data = []
    
    with open(file_path, 'r') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            
            # Use regex to find key:value pairs
            # This handles cases like 'ipProt:IPPROTO_TCP'
            pairs = re.findall(r'(\w+):([\w_.-]+)', line)
            
            if pairs:
                # Convert list of tuples into a dictionary for the row
                row_dict = {k: v for k, v in pairs}
                data.append(row_dict)

    # Create DataFrame
    df = pd.DataFrame(data)

    # Convert numeric columns where possible for better Excel usability
    for col in df.columns:
        df[col] = pd.to_numeric(df[col], errors='ignore')

    # Save to Excel
    df.to_excel(output_excel, index=False)
    print(f"Successfully converted {file_path} to {output_excel}")

# Usage
parse_shm_log('shmdump.out', 'network_logs.xlsx')
