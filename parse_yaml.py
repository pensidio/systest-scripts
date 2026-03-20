import yaml
import pandas as pd

def yaml_to_excel(yaml_file, output_excel):
    with open(yaml_file, 'r') as f:
        # Load all documents in the YAML file
        docs = yaml.safe_load_all(f)
        all_rules = []

        for doc in docs:
            if not doc or 'spec' not in doc or 'rule' not in doc['spec']:
                continue
            
            policy_id = doc['spec']['keyorhandle']['policykeyorhandle']['securitypolicykey']['securitypolicyid']
            
            for rule in doc['spec']['rule']:
                # Extracting basic fields
                rule_data = {
                    'Policy ID': policy_id,
                    'Rule ID': rule.get('ruleid'),
                    'Protocol': rule['match'].get('protocol'),
                    'Action': rule['action'].get('secaction')
                }

                # Extract Source IP Ranges (combining multiple if present)
                src_ips = []
                for addr in rule['match'].get('srcaddress', []):
                    ipv4 = addr['formats']['address']['address']['range']['range']['ipv4range']
                    src_ips.append(f"{ipv4['lowipaddr']['v4orv6']['v4addr']}-{ipv4['highipaddr']['v4orv6']['v4addr']}")
                rule_data['Source IP Ranges'] = ", ".join(src_ips)

                # Extract Destination IP Ranges
                dst_ips = []
                for addr in rule['match'].get('dstaddress', []):
                    ipv4 = addr['formats']['address']['address']['range']['range']['ipv4range']
                    dst_ips.append(f"{ipv4['lowipaddr']['v4orv6']['v4addr']}-{ipv4['highipaddr']['v4orv6']['v4addr']}")
                rule_data['Dest IP Ranges'] = ", ".join(dst_ips)

                # Extract Port Info if available
                app_match = rule['match'].get('appmatch', {}).get('app', {}).get('portinfo', {})
                if app_match:
                    dst_ports = [f"{p['portlow']}-{p['porthigh']}" for p in app_match.get('dstportrange', [])]
                    rule_data['Dest Ports'] = ", ".join(dst_ports)
                
                all_rules.append(rule_data)

    # Create DataFrame and Export
    df = pd.DataFrame(all_rules)
    df.to_excel(output_excel, index=False)
    print(f"Successfully converted {yaml_file} to {output_excel}")

# Run conversion
yaml_to_excel('policy.yaml', 'security_policy.xlsx')
