import os
import csv
import ray
import argparse
import pandas as pd
from ray.tune import RunConfig
from ray import tune, air, train
from ray.tune.registry import register_env
from env_creator import qsimpy_env_creator
from ray.rllib.algorithms.dqn import DQNConfig
from ray.tune.analysis import ExperimentAnalysis
from ray.rllib.utils.framework import try_import_tf
from ray.rllib.algorithms.callbacks import DefaultCallbacks
from ray.rllib.utils.replay_buffers import PrioritizedEpisodeReplayBuffer

os.environ["RAY_TRAIN_V2_ENABLED"] = "1"

script_dir = os.path.dirname(os.path.abspath(__file__))

relative_data_path = "qdataset/modified_dataset.csv"

absolute_dataset_path = os.path.join(script_dir, relative_data_path)

tf1, tf, tfv = try_import_tf()
parser = argparse.ArgumentParser()

parser.add_argument("--num-cpus", type=int, default=4)

parser.add_argument(
    "--framework",
    choices=["tf", "tf2", "torch"],
    default="torch",
    help="The DL framework specifier.",
)

parser.add_argument(
    "--stop-iters", type=int, default=95,help="Number of iterations to train."
)
parser.add_argument(
    "--env-steps-sampled", type=int, default=100000, help="Number of timesteps to train."
)
if __name__ == "__main__":
    args = parser.parse_args()

    ray.init(num_cpus=args.num_cpus or None)

    register_env("QSimPyEnv", qsimpy_env_creator)
    
    replay_config = {
        "type": "PrioritizedEpisodeReplayBuffer",
        "capacity": 60000,
        "alpha": 0.5, 
        "beta": 0.5,  
        "eps": 3e-6,   
    }
    
    arrival_time_range = 180
    env_config ={"obs_filter": "rescale_-1_1",
                    "reward_filter": None,
                    "dataset": absolute_dataset_path,
                    "arrival_range":arrival_time_range,
                    "sim_name":"dqn"}
    
    config = (
        DQNConfig()
        .framework(framework=args.framework)
        .environment(env="QSimPyEnv",env_config=env_config,)
        .training(
            lr=tune.grid_search([1e-3]),
            train_batch_size=tune.grid_search([128]),
            replay_buffer_config=replay_config,
            num_atoms=tune.grid_search([10]),
            n_step=tune.grid_search([5]),
            noisy=True,
            v_min=-10.0,
            v_max=10.0,
        )
        # .callbacks(TotalCompletionCallback)
        .evaluation(
        evaluation_interval=1,
        evaluation_duration=10,  # The new parameter for number of rounds
        evaluation_duration_unit="episodes", # Specify the unit
        evaluation_config={"explore": False},)
        .env_runners(num_env_runners=args.num_cpus-1)
    )
    
    stop_config = {
        # "env_steps_sampled": args.env_steps_sampled,
        "training_iteration": args.stop_iters,
    }
    
    # Get the absolute path of the current directory
    current_directory = os.getcwd()

    # Append the "result" folder to the current directory path
    result_directory = os.path.join(current_directory, "results")

    # Create the storage_path with the "file://" scheme
    storage_path = f"file:///{result_directory}"

    results = tune.Tuner(
        "DQN",
        run_config=air.RunConfig(
            stop=stop_config,
            # Save checkpoints every 10 iterations.
            checkpoint_config=train.CheckpointConfig(checkpoint_frequency=10),
            storage_path=storage_path, 
            name="DQN_QCE_1000"
        ),
        param_space=config.to_dict(),
    ).fit()

    eval_data = []
    try:
        # print(results.get_dataframe())
        results.get_dataframe().to_csv("results.csv",index=False)
    except :
        print("error happend")
    ray.shutdown()
