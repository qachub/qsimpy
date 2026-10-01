import os
import sys
import csv
import random 
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
from qsimpy.utils import Policies
from multiprocessing import Process
from env_creator import qsimpy_env_creator

def run_method(method,paths):
            arrival_range= 180
            env_config = {
            "obs_filter": "rescale_-1_1",
            "reward_filter": None,
            "dataset": "qdataset/modified_dataset.csv",
            "arrival_range":arrival_range,
            "sim_name":method,
            }
            env = qsimpy_env_creator(env_config)
            heuristics = HeuristicSolutions(env, num_iters=100)
            heuristics.run(method)
            # heuristics._plot_results(paths)
class HeuristicSolutions:
    def __init__(self, env , num_iters):
        self.env = env
        self.num_iters = num_iters
        self.results = []
        self.rr_index = 0
        self.greedy_index = 0
        
        self.wrr_list = []
        self.wrr_index = 0
        

    def _initialize_episode_strategies(self):
        """Initializes/resets strategies that require setup at the start of an episode."""
        # Create the weighted list for Weighted Round Robin (WRR) based on CLOPS
        qnodes = self.env.unwrapped.qnodes
        self.wrr_list = []
        # We use a base multiplier to avoid tiny floats and ensure integer repetitions
        clops_values = [node.clops for node in qnodes]
        min_clops = min(c for c in clops_values if c > 0)
        
        for i, node in enumerate(qnodes):
            # The weight is how many times a node's index appears in the list
            weight = int(round(node.clops / min_clops))
            self.wrr_list.extend([i] * weight)
        
        random.shuffle(self.wrr_list) # Shuffle to distribute nodes evenly
        self.wrr_index = 0

    def run(self, control):
        """
        Run the heuristic solutions for the given algorithm (control).
        Args:
            - control (str): The heuristic algorithm to use.
        """
        self.results = []
        self.env.unwrapped.round = 0
        self.env.unwrapped.setup_quantum_resources()

        for iter in range(self.num_iters):
            arr_temp = {"total_completion_time": 0.0, "rescheduling_count": 0.0}
            
            for episode in range(10):
            
                terminated = False

                self.env.reset(seed=22)
                self.rr_index = 0
                self.greedy_index = 0
                
                self._initialize_episode_strategies()

                while not terminated:
                    if control == "greedy":
                        action = Policies.greedy(self.env, self.greedy_index)
                    elif control == "random":
                        action = Policies.random_policy(self.env)
                    elif control == "rr":
                        action = Policies.round_robin(self.env, self.rr_index)
                    elif control == "ge":
                        action = Policies.greedy_error(self.env, self.greedy_index)
                    elif control == "ect":
                        action = Policies.earliest_completion_time(self.env)
                    elif control == "sjf":
                        action = Policies.shortest_job_first(self.env)
                    elif control == "luf":
                        action = Policies.lowest_utilization_first(self.env)
                    elif control == "wrr":
                        action = Policies.weighted_round_robin(self.env, self.wrr_list, self.wrr_index)
                    elif control == "rbn":
                        action = Policies.random_best_n(self.env, n=3)
                    
                    task_to_be_scheduled = self.env.unwrapped.current_qtask
                    obs, reward, terminated, done, info = self.env.step(action)
                    
                    if info['qtask_time'] == -0.1: 
                        self.greedy_index += 1
                    if info['qtask_time'] > 0:
                        self.greedy_index = 0
                        arr_temp["total_completion_time"] +=info['qtask_time']
                        arr_temp["rescheduling_count"] += task_to_be_scheduled.rescheduling_count
                        
                self.env.unwrapped.qsp_env.run()
            
            self.results.append(arr_temp)
            
            print(f"[{control}] progress: {iter + 1}/{self.num_iters}")
                
            if iter == self.num_iters - 1:
                print("process is done!!")



if __name__ == "__main__":
    methods = [
        'ge', 
        # 'greedy',
        # 'random', 
        # 'round_robin', 
        # 'ect', 
        # 'sjf', 
        # 'luf', 
        # 'rbn'
        ]
    paths = [
        {"label": "Random", "path": "./results/heuristics/random.csv", "color": "red"},
        {"label": "Round Robin", "path": "./results/heuristics/round_robin.csv", "color": "blue"},
        {"label": "Greedy (Earliest Available)", "path": "./results/heuristics/greedy.csv", "color": "black"},
        {"label": "Greedy + Error", "path": "./results/heuristics/ge.csv", "color": "green"},
        {"label": "Earliest Completion Time (ECT)", "path": "./results/heuristics/ect.csv", "color": "purple"},
        {"label": "Shortest Job First (SJF)", "path": "./results/heuristics/sjf.csv", "color": "orange"},
        {"label": "Lowest Utilization First (LUF)", "path": "./results/heuristics/luf.csv", "color": "cyan"},
        {"label": "Random Best-3 (RBN)", "path": "./results/heuristics/rbn.csv", "color": "brown"},
        ]
    
    processes = [Process(target=run_method, args=(m,paths)) for m in methods]

    for p in processes:
        p.start()
    for p in processes:
        p.join()
    
    print("All Processes are done!!")