import torch
import torch.nn as nn
import torch.nn.functional as F
from ray.rllib.core.rl_module.torch import TorchRLModule
from ray.rllib.core.rl_module.rl_module import RLModuleSpec

# Pure PyTorch GNN (no torch-geometric)
class SimpleGNN(nn.Module):
    def __init__(self, node_dim, hidden):
        super().__init__()
        self.fc1 = nn.Linear(node_dim, hidden)
        self.fc2 = nn.Linear(hidden, hidden)

    def forward(self, x):
        # x: [B, N, node_dim]
        h = F.relu(self.fc1(x))
        h = F.relu(self.fc2(h))
        return h.mean(dim=1)  # global mean pooling


class GNNPPORLModule(TorchRLModule):
    def setup(self):
        self.n_qnodes = 5
        self.task_dim = 4
        self.node_dim = 3
        hidden = 64

        self.gnn = SimpleGNN(self.node_dim, hidden)
        self.task_fc = nn.Linear(self.task_dim, hidden)

        self.policy_head = nn.Linear(hidden * 2, self.n_qnodes)
        self.value_head = nn.Linear(hidden * 2, 1)

    def _encode(self, obs):
        task = obs[:, :self.task_dim]
        nodes = obs[:, self.task_dim:].view(-1, self.n_qnodes, self.node_dim)

        g = self.gnn(nodes)
        t = F.relu(self.task_fc(task))
        return torch.cat([g, t], dim=1)

    def forward_inference(self, batch, **kwargs): 
        z = self._encode(batch["obs"])
        return {"action_dist_inputs": self.policy_head(z)}

    def forward_train(self, batch, **kwargs): 
        z = self._encode(batch["obs"])
        return {
            "action_dist_inputs": self.policy_head(z),
            "value": self.value_head(z).squeeze(-1),
        }

    def forward_exploration(self, batch, **kwargs): 
        return self.forward_inference(batch, **kwargs)