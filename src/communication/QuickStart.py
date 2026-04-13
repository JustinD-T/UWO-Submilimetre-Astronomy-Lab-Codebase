""""
Quickstart program for reading data - wraps other essential programs for a more user-friendly interface.
"""

from StartCommunicationMinimal import *
import os

# DEFAULTS - ADJUST IN CASE OF FILE CHANGES
CONFIG_FOLDER = r'configs\experimental'
DATA_FOLDER = r'data'
TEMP_LOGS_FOLDER = r'temp_logs'


if __name__ == "__main__":

    # Ask user for config file to use
    for i, file in enumerate(os.listdir(CONFIG_FOLDER)):
        if file.endswith(".json"):
            print(f"{i+1}: {file}")

    config_input = input("Enter the number of the config file to use (e.g. 1): ")

    try:
        config_file = os.listdir(CONFIG_FOLDER)[int(config_input)-1]
    except (IndexError, ValueError):
        print("Invalid input. Please enter a valid number corresponding to a config file.")
        exit(1)
    
    config_path = os.path.join(CONFIG_FOLDER, config_file)
    config = load_config(config_path)

    # Initialize communication master with the selected config
    comm_master = CommunicationMaster(config, TEMP_LOGS_FOLDER)
    comm_master.run()
