import ray
from ray import tune, air
from ray.tune.registry import register_env
from ray.rllib.algorithms.ppo import PPOConfig
from ray.rllib.core.rl_module.rl_module import RLModuleSpec

from env_creator import qsimpy_env_creator
from gnn_ppo_rlmodule import GNNPPORLModule

ray.init()

register_env("QSimPyEnv", qsimpy_env_creator)

env_config = {
    "dataset": "qdataset/qsimpyds_1000_sub_26.csv",
}

config = (
    PPOConfig()
    .framework("torch")
    .environment("QSimPyEnv", env_config=env_config)
    .rl_module(
        rl_module_spec=RLModuleSpec(
            module_class=GNNPPORLModule,
        )
    )
    .training(
        lr=3e-4,
        train_batch_size=4000,
        gamma=0.99,
        lambda_=0.95,
        clip_param=0.2,
        vf_clip_param=10.0,
        entropy_coeff=0.01,
    )
    .env_runners(num_env_runners=2)
)

tune.Tuner(
    "PPO",
    param_space=config.to_dict(),
    run_config=air.RunConfig(
        stop={"training_iteration": 100},
        name="PPO_GNN_RLModule_QSimPy",
    ),
).fit()

ray.shutdown()
