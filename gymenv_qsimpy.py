"""
QSimPy 0.1.0 - Gymnasium Environment
Author: Hoa Nguyen
Sample Gymasium environment for QSimPy with the scenario of 5 IBM QNodes (washington, kolkata, hanoi, perth, lagos) 
and continuous QTasks arrival, generated from a quantum circuit dataset.
"""

import gymnasium as gym
from gymnasium.spaces import Box, Discrete
import numpy as np
from numpy.random import default_rng
from qsimpy import Broker, QTask, TaskStatus, IBMQNode, Dataset, Log
import simpy
import csv
import os


class QSimPyEnv(gym.Env):
    MAX_ROUNDS = 1000  # maximum number of rounds in the QTask dataset

    """
    Gym environment for QSimPy.

    Args:
        config (dict): Configuration parameters for the environment.
        dataset (str): Path to the QTask dataset.
        mode (str): Selection for simulation/emulation mode.

    Attributes:
        n_qtasks (int): Number of qtasks.
        n_qnodes (int): Number of qnodes.
        qtasks (list): List of qtasks.
        qnodes (list): List of qnodes.
        obs_dim (int): Dimension of the observation space.
        observation_space (gym.spaces.Box): Observation space.
        action_space (gym.spaces.Discrete): Action space.
        qtask_dataset (Dataset): QTasks dataset.
        rng (numpy.random.Generator): Random number generator.
        qsp_env (simpy.Environment): QSimPy environment.
        round (int): Current round.
        seed (int): Seed for the random number generator.
    """

    def __init__(
        self,
        dataset=None,
        config=None,
        arrival_range=None,
        sim_name=None,
        mode="simulate",
        
    ):
        """
        Initialize the QSimPyEnv class.

        Args:
            config (dict): Configuration parameters for the environment.
            dataset (str): Path to the dataset.
        """
        
        super().__init__()
        if dataset is None:
            raise ValueError("Dataset is not specified")
        
        self.dataset_path = dataset
        self.arrival_range = arrival_range
        self.sim_name=sim_name
        # OBSERVATION SPACE
        # Each observation is a dict of qtask_attributes and qnode_attributes
        # QTask attrributes = [arrivaltime, qt_qubits, cl]
        # QNode attributes = [qn_qubits, d1cps, next_available_time]
        self.n_qtasks = 25
        self.n_qnodes = 6  # number of qnodes
        self.qtasks = []
        self.qnodes = []
        self.events = []
        self.serviced_qtasks = []
        self.mode = mode
        self.obs_dim = 4 + self.n_qnodes * 3
        self.observation_space = Box(
            low=np.ones((self.obs_dim,), dtype=np.float32) * -np.inf,
            high=np.ones((self.obs_dim,), dtype=np.float32) * np.inf,
            dtype=np.float32,
        )
        # Example max values for each type of observation
        max_time = 10000000  # Max next available time
        max_qubits = 500  # Max number of qubits
        max_layers = 1000000  # Max number of layers in a circuit
        max_clops = 10000  # Max computational load
        max_rescheduling_count = 6  # Max number of rescheduling

        # Assuming the observation consists of [arrival_time, qubit_number, circuit_layers] for tasks
        # and [qubit_number, clops, next_available_time] for each node
        task_obs_low = np.array([0, 0, 0, 0], dtype=np.float32)
        task_obs_high = np.array(
            [max_time, max_qubits, max_layers, max_rescheduling_count], dtype=np.float32
        )
        node_obs_low = np.array([0, 0, -1] * self.n_qnodes, dtype=np.float32)
        node_obs_high = np.array(
            [max_qubits, max_clops, max_time] * self.n_qnodes, dtype=np.float32
        )

        # Combine to form the complete observation space
        obs_low = np.concatenate([task_obs_low, node_obs_low]).astype(np.float32)
        obs_high = np.concatenate([task_obs_high, node_obs_high]).astype(np.float32)

        self.observation_space = Box(low=obs_low, high=obs_high, dtype=np.float32)
        self.current_obs = None

        # ACTION SPACE
        self.action_space = Discrete(self.n_qnodes)

        # Load QTasks dataset
        self.qtask_dataset = Dataset(self.dataset_path)
        self.seed = 22
        self.rng = default_rng(seed=self.seed)
        
        # QSimPy environment
        self.qsp_env = simpy.Environment()
        self.setup_quantum_resources()

        # Round
        self.round = 0
        self.round_robin_index = 0
        self.results = [] 
        
        # Set rescheduling penalty
        self.rescheduling_time = 6

        # Setting up MicroLogging
        self.output_dir = "./results/microLog/"
        os.makedirs(self.output_dir, exist_ok=True)
        self.csv_file = os.path.join(self.output_dir, f"{sim_name}{str(id(self.qsp_env))[-3:]}.csv")
        self.reward_csv = os.path.join(self.output_dir, f"rewards_{sim_name}{str(id(self.qsp_env))[-3:]}.csv")
        with open(self.csv_file, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["Tid",
                            "Round",
                            "Nid",
                            "NQB",
                            "Qbits",
                            "ECL",
                            "d1cps",
                            "i_arr_T",
                            "arr_T",
                            "Wt_T",
                            "St_T",
                            "Exe_T",
                            "Fin_T",
                            "Sys_T",
                            "Reward",
                            "Rescheduled",
                            "Success"])
        
        # Check if evaluation is set
        if config is None:
            config = {}
        self.evaluation = config.get("evaluation", False)
        self.policy = config.get("policy", "UnknownPolicy")

    def __getstate__(self):
        """
        This method prepares the object for serialization (pickling).
        We remove all objects that cannot be pickled.
        """
        state = self.__dict__.copy()
        
        # List of attributes to remove before pickling
        unpicklable_attributes = [
            'qsp_env', 
            'broker', 
            'qnodes', 
            'rng', 
            'qtask_dataset'
        ]
        
        for attr in unpicklable_attributes:
            if attr in state:
                del state[attr]
                
        return state

    def __setstate__(self, state):
        """
        This method restores the object after serialization.
        We re-initialize the objects that we removed in __getstate__.
        """
        self.__dict__.update(state)
        
        # Re-initialize the unpicklable attributes
        self.qtask_dataset = Dataset(self.dataset_path)
        self.rng = default_rng(seed=self.seed)
        self.qsp_env = simpy.Environment()
        self.setup_quantum_resources()

    def _get_obs(self):
        """
        Get the current observation of the environment.

        Returns:
            np.ndarray: The current observation, which includes the observation of the current quantum task and all quantum nodes.
        """
        # Get the current observation of quantum task
        if self.current_qtask is None:
            self.qtask_obs = np.array([0, 0, 0, 0], dtype=np.float32)
        else:
            self.qtask_obs = np.array(
                [
                    self.current_qtask.arrival_time,
                    self.current_qtask.qubit_number,
                    self.current_qtask.circuit_layers,
                    self.current_qtask.rescheduling_count,
                ],
                dtype=np.float32,
            )
        
        # Get the current observation of quantum nodes
        self.qnode_obs = []
        for qnode in self.qnodes:
            qnode_obs = np.array(
                [
                    qnode.qubit_number,
                    qnode.clops,
                    qnode.next_available_time,
                ],
                dtype=np.float32,
            )
            self.qnode_obs.append(qnode_obs)

        # Flatten the qnode observations and concatenate with qtask observations
        qnode_obs_flat = np.concatenate(self.qnode_obs).astype(np.float32)
        self.current_obs = np.concatenate(
            (self.qtask_obs, qnode_obs_flat), dtype=np.float32
        )
        
        return self.current_obs

    def setup_quantum_resources(self):
        # Create a list of 10 IBM QNodes
        qnode_ids = range(self.n_qnodes)
        qnode_names = [
            "sherbrooke",
            "washington",
            "kolkata",
            "hanoi",
            "perth",
            "lagos",
        ]
        self.qnodes = [
            IBMQNode.create_ibmq_node(self.qsp_env, qid, qname)
            for qid, qname in zip(qnode_ids, qnode_names)
        ]

        # Manually assign the name attribute to each node after creation
        for node, name in zip(self.qnodes, qnode_names):
            node.name = name
        
        # Create a Broker
        self.broker = Broker(self.qsp_env, self.qnodes, self.mode)

    def generate_qtasks(self):
        """Generate a list of QTasks from the QTask dataset, following Poisson distribution of arrival time."""
        # QTask IDs
        qtask_ids = list(
            f"{self.round:04d}" + f"{id:02d}" for id in range(self.n_qtasks)
        )

        # Get QTask from the subset of the dataset
        qtasks = self.qtask_dataset.get_subset_data(self.round)
        
        # Option 1: Random arrival time of qtasks (original implementation)
        n_qtasks = len(qtasks)  # number of qtasks
        
        arrival_range=self.arrival_range
        qtask_arrival = self.rng.uniform(
            low=((self.round -1) * arrival_range) + 0.1 , high=(self.round * arrival_range)- 0.1, size=n_qtasks)
        
        
        # Option 2: Get arrival time from the datasets
        # qtask_arrival = [qtask["arrival_time"] for qtask in qtasks.values()]

        qtask_arrival.sort()

        # Extract only the values (dictionaries) from qtasks
        qtask_values = list(qtasks.values())

        self.qtasks = [
            QTask(
                id=tid,
                arrival_time=arrival_time,
                qtask_data=qdata,
            )
            for tid, arrival_time, qdata in zip(qtask_ids, qtask_arrival, qtask_values)
        ]
        
        # # Set the arrival time of the first qtask to 0
        # self.qtasks = sorted(self.qtasks, key=lambda q: q.init_arrival_time)

        # Set current qtask to the first qtask in the list
        if len(self.qtasks) > 0:
            self.current_qtask = self.qtasks.pop(0)
        self.prev_qtask = None

    def submit_task_to_qnode(self, qtask, qnode_id=None):
        
        if qnode_id is None:
            qnode_id = self.round_robin_index % self.n_qnodes
            self.round_robin_index += 1

        # Check for task validity against the chosen node
        qtask, waiting_time, execution_time = self.broker.preprocess_qtask(
            qtask, self.qnodes[qnode_id]
        )

        
        # IMPORTANT : IT FIXES THE TIME AND ORDER AFTER ERROR HAPPEND
        if qtask.status == TaskStatus.ERROR:
            # Handle infeasible scheduling
            qtask.status = TaskStatus.QUEUED
            qtask.QNode = None
            qtask.rescheduling_count += 1
            
            if qtask.rescheduling_count >= 10:
                return -0.1, qtask.rescheduling_count
            
            qtask.arrival_time = self.qsp_env.now + self.rescheduling_time
            
            index = 0
            while (
                index < len(self.qtasks)
                and self.qtasks[index].arrival_time < qtask.arrival_time
            ):
                index += 1
            self.qtasks.insert(index, qtask)
            
            try:
                self.qsp_env.run(until=self.qsp_env.now + self.rescheduling_time)
            except Exception as e:
                print(f"SimPy stalled inside sumbit_task_to_qnode() trying to increase rescheduling_time_penalty at time={self.qsp_env.now}: {e}")
                terminated = True
            
            return -0.1, qtask.rescheduling_count
        
        # if qtask.rescheduling_count > 6 :
        #     # Drop it or count as failed
        #     return -0.1, qtask.rescheduling_count
        
        # If valid, schedule the task
        qtask_execution = self.broker.submit_qtask_to_qnode(
            qtask, self.qnodes[qnode_id]
        )
        self.qsp_env.process(qtask_execution)
        
        
        # Calculate all timing info BEFORE running the simulation
        start_time = qtask.arrival_time + waiting_time
        qtask.start_running_time = start_time
        completion_time = start_time + execution_time
        
        # This is the total time from the task's very first arrival to its completion.
        # We assume qtask.init_arrival_time was set when the QTask was created.
        total_time_in_system = completion_time - qtask.init_arrival_time
        # (Optional) The delay_time is this, if needed for other logging:
        # delay_time = start_time - qtask.init_arrival_time
        
        
        self.results.append({
            'qtask_id': qtask.id,
            'qnode_id': qnode_id,
            'waiting_time': waiting_time,
            'execution_time': execution_time,
            'rescheduling_count': qtask.rescheduling_count,
        })
        
        self.serviced_qtasks.append(qtask)
        

        return total_time_in_system, qtask.rescheduling_count

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        if seed is not None:
            self.seed = seed
        # Re-initialize the entire simulation environment
        self.round+=1
        # self.qsp_env = simpy.Environment()
        # self.rng = default_rng(seed=self.seed)
        # self.setup_quantum_resources()
        # self.results = []
        self.serviced_qtasks = [] 
        
        self.generate_qtasks()

        
        # Advance simulation time to the first task's arrival time
        if self.current_qtask is not None and self.qsp_env.now < self.current_qtask.arrival_time:
            try:
                self.qsp_env.run(until=self.current_qtask.arrival_time)
            except Exception as e:
                print(f"[ENV.reset()]SimPy stalled advancing to first task arrival: {e}")
        
        
        # if self.current_qtask is not None and self.qsp_env.now > self.current_qtask.arrival_time:
        #     try:
        #         self.qsp_env.run(until=self.current_qtask.arrival_time)
        #     except Exception as e:
        #         print(f"Simpy stalled backing up to next task arrival: {e}")
        
        self.current_obs = self._get_obs().astype(np.float32)
        info = {}
        return self.current_obs, info

    def collect_results(self):
        Log.print_simulation_results(self.qnodes)
        """Collect and summarize results from the QTask executions."""
        total_qtasks = len(self.results)
        total_waiting_time = sum(result['waiting_time'] for result in self.results)
        total_execution_time = sum(result['execution_time'] for result in self.results)
        total_rescheduling_count = sum(result['rescheduling_count'] for result in self.results)

        if total_qtasks > 0:
            avg_waiting_time = total_waiting_time / total_qtasks
            avg_execution_time = total_execution_time / total_qtasks
            avg_rescheduling_count = total_rescheduling_count / total_qtasks
        else:
            avg_waiting_time = avg_execution_time = avg_rescheduling_count = 0

        summary = {
            'total_qtasks': total_qtasks,
            'total_waiting_time': total_waiting_time,
            'total_execution_time': total_execution_time,
            'avg_waiting_time': avg_waiting_time,
            'avg_execution_time': avg_execution_time,
            'avg_rescheduling_count': avg_rescheduling_count,
        }
        return summary

    def step(self, action):
        
        if self.round == 200:
            # winsound.Beep(1000, 200)
            pass
        
        scheduled_qtask = self.current_qtask
        
        # Submit the current qtask to the selected qnode and run the simulation
        # The returned `time_reward` is the total time the task spent in the system
        total_time_in_system, _ = self.submit_task_to_qnode(
            self.current_qtask, action
        )
        
        # we are no longer waiting for the actual SimPy event to complete right now.
        # (submit_task_to_qnode calculates start_time = arrival + waiting)
        predicted_finish_time = scheduled_qtask.start_running_time + scheduled_qtask.execution_time
        scheduled_qtask.finish_time = predicted_finish_time

        execution_time = scheduled_qtask.execution_time
        node_qubits = scheduled_qtask.qnode.qubit_number
        task_qubits = scheduled_qtask.qubit_number
        print(f"tid= {scheduled_qtask.id} predicted finish time = {predicted_finish_time}")

        # Instead of running to completion, we check if there are more tasks pending.
        if len(self.qtasks) > 0:
            # Peek at the next task's arrival time
            next_arrival = self.qtasks[0].arrival_time
            
            # Run simulation ONLY until the next task arrives. 
            # This allows background tasks (on QNodes) to progress in parallel
            # but pauses exactly when the Agent needs to make the next decision.
            if next_arrival > self.qsp_env.now and next_arrival<=predicted_finish_time:
                try:
                    self.qsp_env.run(until=next_arrival)
                except Exception as e:
                    print(f"inside env.step() SimPy stalled advancing to next arrival: {e}")
                    terminated = True
        else:
            # If no tasks are left, WE CAN run to completion (or just a bit longer)
            # to ensure the final tasks finish processing.
            try:
                self.qsp_env.run()

            except Exception as e:
                print(f"inside env.step() SimPy stalled finishing remaining tasks: {e}")

        
        # A reward of -0.1 indicates a penalty for an invalid action
        if total_time_in_system == -0.1:
            reward = -3.0 # Penalty for selecting small nodes.
        else:
            print(f"execution time exploiting in reward :: {execution_time}")
            # The objective is to MINIMIZE Turnaround time, so the reward should be inverse
            # Add a small epsilon to avoid division by zero
            efficiency_reward = execution_time / (total_time_in_system + 1e-6)
            
            fit_reward = 0
            if task_qubits <= 7:
                if node_qubits == 7:
                    fit_reward = 2.0  # Perfect Fit: Bonus
                elif node_qubits == 27:
                    fit_reward = -2.5 # Wastage: Penalty (using medium for small)
                elif node_qubits == 127:
                    fit_reward = -4.5 # Small tasks on big nodes fully forbidden
                
            elif 7 < task_qubits <= 27:
                if node_qubits == 27:
                    fit_reward = 2.0  # Perfect Fit
                elif node_qubits == 127:
                    fit_reward = -4.5 # Wastage: Penalty
                # (task_qubits > node_qubits is already handled by the -10 penalty above)
                
            elif task_qubits > 27:
                # Can only run on 127-qubit node
                if node_qubits == 127:
                    fit_reward = 2.0
            
            reward = (1.5 * efficiency_reward) + fit_reward

        # Micro Logging
        system_time = scheduled_qtask.finish_time - scheduled_qtask.init_arrival_time
        waiting_time= system_time - scheduled_qtask.execution_time
        with open(self.csv_file, "a", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([scheduled_qtask.id,
                    int(scheduled_qtask.id)//100,
                    scheduled_qtask.qnode.id,
                    scheduled_qtask.qnode.qubit_number,
                    scheduled_qtask.qubit_number,
                    scheduled_qtask.get_circuit_layers()*scheduled_qtask.shots,
                    int(scheduled_qtask.qnode.d1cps),
                    round(scheduled_qtask.init_arrival_time,2),
                    round(scheduled_qtask.arrival_time,2),
                    max(0,round(waiting_time,2)),
                    round(scheduled_qtask.start_running_time,2),
                    round(execution_time,2),
                    round(scheduled_qtask.finish_time,2),
                    round(system_time,2),
                    round(reward,2),
                    scheduled_qtask.rescheduling_count,
                    total_time_in_system!= -0.1 ])

        # Get the next observation
        if len(self.qtasks) > 0:
            self.current_qtask = self.qtasks.pop(0)
            # Advance simulation time to the arrival of the next task if needed
            if self.qsp_env.now < self.current_qtask.arrival_time:
                self.qsp_env.run(until=self.current_qtask.arrival_time)
            terminated = False
        else:
            self.current_qtask = None
            terminated = True
        
        if self.round > self.MAX_ROUNDS or len(self.serviced_qtasks) >= self.n_qtasks:
            terminated = True

        self.current_obs = self._get_obs()
        
        info = {"scheduled_qtask_id": scheduled_qtask.id,
                "round_number":self.round,
                "qtask_time": total_time_in_system,
                }
        
        # print(f"\033[31m {info} \033[0m")
        # print(f"[Round {self.round}] QTasks left: {len(self.qtasks)}")
        
        return self.current_obs, reward, terminated, False, info

    def close(self):
        # If the evaluation is set, run the environment and export the results
        if self.evaluation:
            Log.log = True
            try:
                self.qsp_env.run()
            except Exception as e:
                print(f"SimPy stalled inside close() at time={self.qsp_env.now}: {e}")
                terminated = True
            self.qsp_env.run()
            Log.print_simulation_results(self.qnodes)
            self.collect_results()
            # Log.export_simulation_results(self.qnodes, output_file=self.policy)
        pass
