import ray
from ray import tune, air
from ray.tune.registry import register_env
from env_creator import qsimpy_env_creator
from ray.rllib.algorithms.ppo import PPOConfig
import os
from ray.tune import RunConfig

if __name__ == "__main__":
    register_env("QSimPyEnv", qsimpy_env_creator)

    config = (
        PPOConfig()
        .framework("torch")
        .environment(
            env="QSimPyEnv",
            env_config={
                "obs_filter": "rescale_-1_1",
                "reward_filter": None,
                "dataset": "qdataset/modified_dataset.csv",
            },
        )
        .training(gamma=0.9, lr=0.01)
        .env_runners(num_env_runners=2)
    )

    stopping_criteria = {
        "training_iteration": 150,
        "timesteps_total": 100000,
    }

    current_directory = os.getcwd()
    result_directory = os.path.join(current_directory, "results")
    storage_path = f"file:///{result_directory}"

    tune.Tuner(
        "PPO",
        run_config=air.RunConfig(
            stop=stopping_criteria,
            checkpoint_config=air.CheckpointConfig(checkpoint_frequency=100),
            storage_path=storage_path,
            name="PPO_QCE_1000",
        ),
        param_space=config.to_dict(),
    ).fit()