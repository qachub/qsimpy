import subprocess
import sys

# ==========================================
# DEFINE YOUR PARAMETERS HERE
# ==========================================
SEED = 42
ARRIVAL_RANGE = 100
NUM_CPUS = 5
Heuristic_dir = ""
RL_dir= ""
# ==========================================

def run_script(script_name, args_list):
    print(f"=========================================")
    print(f"Starting: {script_name}")
    print(f"Args: {' '.join(args_list)}")
    print(f"=========================================")
    
    # Combine the python executable, the script name, and its arguments
    command = [sys.executable, script_name] + args_list
    
    try:
        subprocess.run(command, check=True)
        print(f"\nSuccessfully finished: {script_name}\n")
    except subprocess.CalledProcessError as e:
        print(f"\nError: {script_name} failed with exit code {e.returncode}")
        sys.exit(e.returncode)

if __name__ == "__main__":
    # 1. Run the heuristics script
    # Note: If your original train_heuristics.py doesn't accept flags yet,
    # you will need the small argparse block added to its __main__ section.
    heuristics_args = [
        "--arrival-range", str(ARRIVAL_RANGE),
        "--seed", str(SEED)
    ]
    run_script("train_heuristics.py", heuristics_args)
    
    # 2. Run the DQN training script
    dqn_args = [
        "--num-cpus", str(NUM_CPUS),
        "--arrival-range", str(ARRIVAL_RANGE),
        "--seed", str(SEED)
    ]
    run_script("ray_train_dqn.py", dqn_args)
    
    print("All scripts have completed successfully!")