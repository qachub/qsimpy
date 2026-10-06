# policies.py
import random
import numpy as np
from qsimpy import TaskStatus

def greedy(env, greedy_index):
    qnodes = env.unwrapped.qnodes
    greedy_strategy = sorted(qnodes, key=lambda x: x.next_available_time)
    safe_index = min(greedy_index, len(greedy_strategy) - 1)
    return qnodes.index(greedy_strategy[safe_index])

def random_policy(env):
    return env.action_space.sample()

def round_robin(env, rr_index):
    return rr_index % env.unwrapped.n_qnodes

def greedy_error(env, greedy_index, g_error="Readout_assignment_error"):
    qnodes = env.unwrapped.qnodes
    greedy_strategy = sorted(qnodes, key=lambda x: (x.next_available_time, x.error[g_error]))
    safe_index = min(greedy_index, len(greedy_strategy) - 1)
    return qnodes.index(greedy_strategy[safe_index])

def earliest_completion_time(env):
    qtask = env.unwrapped.current_qtask
    qnodes = env.unwrapped.qnodes
    broker = env.unwrapped.broker
    completion_times = []
    for node in qnodes:
        processed_task, waiting_time, execution_time = broker.preprocess_qtask(qtask, node)
        if processed_task.status == TaskStatus.ERROR:
            completion_times.append(float('inf'))
        else:
            est_completion_time = env.unwrapped.qsp_env.now + waiting_time + execution_time
            completion_times.append(est_completion_time)
    if all(ct == float('inf') for ct in completion_times):
        return random_policy(env)
    return np.argmin(completion_times)

def shortest_job_first(env):
    qtask = env.unwrapped.current_qtask
    qnodes = env.unwrapped.qnodes
    broker = env.unwrapped.broker
    execution_times = []
    for node in qnodes:
        processed_task, _, execution_time = broker.preprocess_qtask(qtask, node)
        if processed_task.status == TaskStatus.ERROR:
            execution_times.append(float('inf'))
        else:
            execution_times.append(execution_time)
    if all(et == float('inf') for et in execution_times):
        return random_policy(env)
    return np.argmin(execution_times)

def lowest_utilization_first(env):
    qnodes = env.unwrapped.qnodes
    busy_times = [getattr(node, 'total_busy_time', 0.0) for node in qnodes]
    
    valid_nodes = []
    for i, node in enumerate(qnodes):
        if env.unwrapped.current_qtask.qubit_number <= node.qubit_number:
            valid_nodes.append(i)
    
    if not valid_nodes:
        return random_policy(env)

    min_busy_time = float('inf')
    action = -1
    for i in valid_nodes:
        if busy_times[i] < min_busy_time:
            min_busy_time = busy_times[i]
            action = i
    return action

def weighted_round_robin(env, wrr_list, wrr_index):
    if not wrr_list:
        return random_policy(env)
    return wrr_list[wrr_index % len(wrr_list)]

def random_best_n(env, n=3):
    qnodes = env.unwrapped.qnodes
    num_qnodes = len(qnodes)
    node_indices = list(range(num_qnodes))
    n = min(n, num_qnodes)
    sampled_indices = random.sample(node_indices, n)
    
    qtask = env.unwrapped.current_qtask
    broker = env.unwrapped.broker
    
    best_completion_time = float('inf')
    action = -1
    
    for index in sampled_indices:
        node = qnodes[index]
        processed_task, waiting_time, execution_time = broker.preprocess_qtask(qtask, node)
        
        if processed_task.status != TaskStatus.ERROR:
            est_completion_time = env.unwrapped.qsp_env.now + waiting_time + execution_time
            if est_completion_time < best_completion_time:
                best_completion_time = est_completion_time
                action = index
    
    return action if action != -1 else random_policy(env)